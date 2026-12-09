"""Phase 1 hierarchy primitives. No component write endpoints are exposed yet."""
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Fixture, ToolingSettings
from .naming import safe_component, revision_label


def ancestry(fixture):
    """Yield the selected node and its ancestors; fail closed on corrupt cycles."""
    seen = set()
    node = fixture
    while node is not None:
        if node.pk in seen:
            raise ValidationError("Invalid fixture hierarchy.")
        seen.add(node.pk)
        yield node
        node = node.parent


def root_fixture(fixture):
    return list(ancestry(fixture))[-1]


def effectively_active(fixture):
    return all(node.is_active for node in ancestry(fixture))


def allocate_child_identity(parent_id, *, digits=None):
    """Allocate under a parent row lock; caller must create the child atomically."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Child allocation requires an atomic transaction.")
    if digits is None:
        digits = ToolingSettings.objects.get(pk=1).child_digits
    if type(digits) is not int or not 1 <= digits <= 9:
        raise ValidationError("Invalid component sequence width.")
    parent = Fixture.objects.select_for_update().get(pk=parent_id)
    if not effectively_active(parent):
        raise ValidationError("Parent hierarchy is inactive.")
    number = parent.last_child_sequence + 1
    code = safe_component(f"{parent.code}-{number:0{digits}d}")
    safe_component(f"{code}_{revision_label(parent.revision_template, 1)}")
    if Fixture.objects.filter(code__iexact=code).exists():
        raise ValidationError("Generated component code already exists.")
    parent.last_child_sequence = number
    parent.save(update_fields=["last_child_sequence"])
    return number, code, parent.revision_template
