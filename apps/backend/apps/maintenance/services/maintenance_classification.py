
"""Clasificacion compartida para todas las vistas de Maintenance."""

from apps.quality.cogp.models.customer_part_mapping import BusinessUnit
from apps.ssi_common.bu_classification import (
    CUSTOMER_JOHN_DEERE,
    resolve_bu_from_workcenter,
    resolve_customer_from_workcenter,
)

UNCLASSIFIED = "UNCLASSIFIED"


# Workcenters Eaton: nombre y codigo registrados en Plex.
EATON_WORKCENTERS = frozenset({
    "Speed - 12 Level Winder",
    "Velocidad - Bobinadora de 12 Niveles",
    "Arburg Rotary # 5",
    "Velocidad - Moldeadora - Arburg R5",
    "Speed - Final Test",
    "Velocidad - Prueba Final",
})


# Clasificacion manual de equipos Eaton por workcenter.
EATON_EQUIPMENT_TO_WORKCENTER = {
    # Bobinadora de 12 niveles
    "THM2-339": "Speed - 12 Level Winder",
    "THM2-354": "Speed - 12 Level Winder",
    "THM2-355": "Speed - 12 Level Winder",
    "THM2-356": "Speed - 12 Level Winder",
    "THM2-367": "Speed - 12 Level Winder",
    "THM2-370": "Speed - 12 Level Winder",
    "THM2-374": "Speed - 12 Level Winder",

    # Moldeadora Arburg R5
    "THM2-341": "Arburg Rotary # 5",
    "THM2-342": "Arburg Rotary # 5",
    "THM2-373": "Arburg Rotary # 5",
    "THM2-375": "Arburg Rotary # 5",

    # Prueba final
    "THM2-348": "Speed - Final Test",
    "THM2-349": "Speed - Final Test",
    "THM2-350": "Speed - Final Test",
    "THM2-351": "Speed - Final Test",
    "THM2-352": "Speed - Final Test",
    "THM2-357": "Speed - Final Test",
}


EATON_EQUIPMENT_IDS = frozenset(EATON_EQUIPMENT_TO_WORKCENTER)

_EATON_WORKCENTERS_NORMALIZED = frozenset(
    name.casefold() for name in EATON_WORKCENTERS
)


def resolve_maintenance_bu(
    workcenter_group: str | None,
    workcenter: str | None,
    equipment_id: str | None = None,
) -> str:
    """Clasifica workcenters y equipos para Maintenance."""

    group = (workcenter_group or "").strip()
    name = (workcenter or "").strip()
    equipment = (equipment_id or "").strip().upper()

    # 1. Clasificacion manual por Equipment ID.
    if equipment in EATON_EQUIPMENT_IDS:
        return BusinessUnit.EATON

    # 2. Workcenters confirmados de Eaton.
    if name.casefold() in _EATON_WORKCENTERS_NORMALIZED:
        return BusinessUnit.EATON

    # 3. Conservar clasificacion de Volvo, Cummins y TULC.
    bu = resolve_bu_from_workcenter(group, name)
    if bu:
        return str(bu)

    # 4. Resto del grupo Speed pertenece a John Deere.
    if group.casefold() == "speed":
        return BusinessUnit.JOHN_DEERE

    customer = resolve_customer_from_workcenter(group, name)
    if customer == CUSTOMER_JOHN_DEERE:
        return BusinessUnit.JOHN_DEERE

    # 5. Conservar otras variantes de Speed.
    if group.casefold().startswith("speed"):
        return BusinessUnit.SPEED

    return UNCLASSIFIED


def resolve_maintenance_row_bu(row: dict) -> str:
    """Clasifica una fila proveniente de Plex."""

    return resolve_maintenance_bu(
        row.get("workcenter_group") or row.get("Workcenter_Group"),
        row.get("workcenter") or row.get("Workcenter"),
        row.get("equipment_id") or row.get("Equipment_ID"),
    )


# Canonical names used by Maintenance logs; the catalog may carry Plex codes.
_EATON_WC_ALIASES = {
    "velocidad - bobinadora de 12 niveles": "speed - 12 level winder",
    "velocidad - moldeadora - arburg r5": "arburg rotary # 5",
    "velocidad - prueba final": "speed - final test",
}


def maintenance_workcenter_key(value: str | None) -> str:
    key = (value or "").strip().casefold()
    return _EATON_WC_ALIASES.get(key, key)


def matches_maintenance_workcenter(row: dict, selected: tuple[str, ...]) -> bool:
    if not selected:
        return True
    equipment = (row.get("equipment_id") or row.get("Equipment_ID") or "").strip().upper()
    name = EATON_EQUIPMENT_TO_WORKCENTER.get(equipment) or row.get("workcenter") or row.get("Workcenter")
    return maintenance_workcenter_key(name) in {maintenance_workcenter_key(wc) for wc in selected}
