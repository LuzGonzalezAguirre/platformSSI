"""Database-side tooling primitives; callers own the complete transaction."""
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Fixture, ToolingSequence, ToolingSettings, ToolingAuditLog
from .naming import fixture_code, revision_label
from .hierarchy import effectively_active, lock_lineage, blocking_ancestor, descendant_states


def allocate_fixture_identity():
    """Reserve a global sequence under a row lock in the caller's transaction.

    Call only when saving a complete new fixture and its first revision.
    Do not use for previews.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Fixture allocation requires an atomic transaction.")
    settings = ToolingSettings.objects.select_for_update().get(pk=1)
    sequence = ToolingSequence.objects.select_for_update().get(pk=1)
    value = sequence.last_value + 1
    code = fixture_code(settings.code_template, value)
    revision_label(settings.revision_template, 1)
    if Fixture.objects.filter(code__iexact=code).exists():
        raise ValidationError("Generated fixture code already exists.", code="duplicate_code")
    sequence.last_value = value
    sequence.save(update_fields=["last_value"])
    return value, code, settings.revision_template


def require_active(fixture):
    if not effectively_active(fixture):
        raise ValidationError("Fixture is inactive.", code="fixture_inactive")


def record_activity(*, actor, action, fixture=None, details=None):
    return ToolingAuditLog.objects.create(
        fixture=fixture, actor=actor, action=action, details=details or {},
    )


@transaction.atomic
def set_fixture_active(*, fixture_id, active, actor):
    fixture = lock_lineage(fixture_id)
    if blocking_ancestor(fixture) is not None:
        raise ValidationError("Reactivate the inactive ancestor first.", code="ancestor_inactive")
    if fixture.is_active != active:
        before = descendant_states(fixture)
        fixture.is_active = active
        fixture.save(update_fields=["is_active", "updated_at"])
        after = descendant_states(fixture)
        changed = [pk for pk in before if before[pk]["effective_active"] != after[pk]["effective_active"]]
        record_activity(actor=actor, fixture=fixture,
                        action="REACTIVATED" if active else "DEACTIVATED",
                        details={"before": not active, "after": active, "affected_descendants": len(changed)})
        ToolingAuditLog.objects.bulk_create([
            ToolingAuditLog(actor=actor, fixture_id=pk,
                action="ANCESTOR_UNBLOCKED" if after[pk]["effective_active"] else "ANCESTOR_BLOCKED",
                details={"ancestor": fixture.code, "before": before[pk]["effective_active"], "after": after[pk]["effective_active"]})
            for pk in changed
        ])
    return fixture
