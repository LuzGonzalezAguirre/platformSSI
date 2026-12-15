"""Hierarchy primitives and non-reserving child previews."""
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


def child_preview(parent, digits):
    if type(digits) is not int or not 1 <= digits <= 9:
        raise ValidationError("Invalid component sequence width.")
    if not effectively_active(parent):
        raise ValidationError("Parent hierarchy is inactive.")
    number = parent.last_child_sequence + 1
    while True:
        code = safe_component(f"{parent.code}-{number:0{digits}d}")
        safe_component(f"{code}_{revision_label(parent.revision_template, 1)}")
        if not Fixture.objects.filter(code__iexact=code).exists():
            return number, code, parent.revision_template
        number += 1


def lock_lineage(fixture_id):
    """Lock ancestors root-first. All hierarchy mutations share this order."""
    fixture = Fixture.objects.get(pk=fixture_id)
    ids = [node.pk for node in ancestry(fixture)]
    locked = {}
    for pk in reversed(ids):
        locked[pk] = Fixture.objects.select_for_update().get(pk=pk)
        node = locked[pk]
        if node.parent_id is not None:
            node.parent = locked[node.parent_id]
    return locked[fixture_id]


def allocate_child_identity(parent_id, *, digits=None):
    """Allocate under a parent row lock; caller must create the child atomically."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Child allocation requires an atomic transaction.")
    if digits is None:
        digits = ToolingSettings.objects.get(pk=1).child_digits
    parent = lock_lineage(parent_id)
    number, code, template = child_preview(parent, digits)
    parent.last_child_sequence = number
    parent.save(update_fields=["last_child_sequence"])
    return number, code, template
