"""Validated area templates and root identities. Preview never reserves a number."""
import re
from string import Formatter
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from .models import Fixture, ToolingArea, ToolingSequence, ToolingSettings
from .naming import SAFE_FORMAT, fixture_code, revision_label, safe_component


def area_prefix(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}", value):
        raise ValidationError("Invalid area prefix.")
    return value.upper()


def area_code(template, prefix, number):
    try:
        fields = [(key, spec, conv) for _, key, spec, conv in Formatter().parse(template) if key is not None]
        if len(fields) != 2 or {f[0] for f in fields} != {"area", "sequence"}:
            raise ValueError
        for key, spec, conv in fields:
            if conv is not None or (spec != "" if key == "area" else not SAFE_FORMAT.fullmatch(spec)):
                raise ValueError
        return safe_component(template.format(area=area_prefix(prefix), sequence=number))
    except (ValueError, KeyError, IndexError, AttributeError):
        raise ValidationError("Invalid area naming template.")


def validate_config(values, code_template, revision_template):
    label = revision_label(revision_template, 1)
    safe_component(f"{fixture_code(code_template, 1)}_{label}")
    for field in ("area_template", "combined_template"):
        safe_component(f"{area_code(values[field], 'JD', 1)}_{label}")
    if values["naming_mode"] not in ("global", "area", "combined") or not 1 <= values["child_digits"] <= 9:
        raise ValidationError("Invalid naming configuration.")


def root_identity(settings, area_id=None, *, reserve=False):
    if reserve and not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Identity allocation requires an atomic transaction.")
    area = None
    if area_id is not None:
        qs = ToolingArea.objects.select_for_update() if reserve else ToolingArea.objects
        area = qs.filter(pk=area_id, is_active=True).first()
        if area is None:
            raise ValidationError("Select an active area.")
    scoped = settings.naming_mode != "global"
    if scoped and area is None:
        raise ValidationError("Select an active area.")
    counter = area if scoped else (ToolingSequence.objects.select_for_update() if reserve else ToolingSequence.objects).get(pk=1)
    existing = Fixture.objects.filter(parent__isnull=True, uses_area_sequence=scoped)
    if scoped:
        existing = existing.filter(area=area)
    highest = existing.aggregate(value=Max("sequence"))["value"] or 0
    number = max(counter.last_value, highest) + 1
    label = revision_label(settings.revision_template, 1)
    # A changed template or prefix may collide with a historical code in another scope.
    # Skip occupied identities without ever changing the previous record.
    while True:
        if scoped:
            template = settings.area_template if settings.naming_mode == "area" else settings.combined_template
            code = area_code(template, area.prefix, number)
        else:
            code = fixture_code(settings.code_template, number)
        safe_component(f"{code}_{label}")
        if not Fixture.objects.filter(code__iexact=code).exists():
            break
        number += 1
    if reserve:
        counter.last_value = number
        counter.save(update_fields=["last_value"])
    return number, code, settings.revision_template, area, scoped
