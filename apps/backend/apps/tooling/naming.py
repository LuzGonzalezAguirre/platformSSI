"""Restricted, deterministic naming templates; no arbitrary Python expressions."""
import re
from string import Formatter

from django.core.exceptions import ValidationError

SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}\Z")
SAFE_FORMAT = re.compile(r"(?:0[1-9][0-9]?d|d)?\Z")
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_component(value):
    if not SAFE_NAME.fullmatch(value) or value.endswith(".") or value.split(".")[0].upper() in WINDOWS_RESERVED:
        raise ValidationError("Invalid generated storage name.", code="invalid_storage_name")
    return value


def render_template(template, field, number):
    try:
        parts = list(Formatter().parse(template))
        fields = [(key, spec, conv) for _, key, spec, conv in parts if key is not None]
        if len(fields) != 1 or fields[0][0] != field or fields[0][2] is not None or not SAFE_FORMAT.fullmatch(fields[0][1]):
            raise ValueError("Invalid template")
        return safe_component(template.format(**{field: number}))
    except (ValueError, KeyError, IndexError, AttributeError):
        raise ValidationError("Invalid naming template.", code="invalid_template")


def fixture_code(template, sequence):
    return render_template(template, "sequence", sequence)


def revision_label(template, revision):
    label = render_template(template, "revision", revision)
    if len(label) > 100:
        raise ValidationError("Revision label too long.", code="invalid_template")
    return label
