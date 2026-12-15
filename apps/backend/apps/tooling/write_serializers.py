from rest_framework import serializers
from . import catalog


class ApplicationInput(serializers.Serializer):
    bu_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    all_clients = serializers.BooleanField(default=False)
    pn_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, default=list)
    station = serializers.CharField(max_length=255, allow_blank=True, default="")
    equipment_code = serializers.CharField(max_length=255, allow_blank=True, default="")

    def validate(self, data):
        bu_id = data.get("bu_id")
        if data["all_clients"]:
            if bu_id is not None or data["pn_ids"]:
                raise serializers.ValidationError("All Clients cannot include a specific BU or PN.")
        elif bu_id is None:
            raise serializers.ValidationError("Select a BU or All Clients.")
        return data


class FixtureInput(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    description = serializers.CharField()
    applications = ApplicationInput(many=True, allow_empty=False)


class FixtureCreateInput(FixtureInput):
    grouping = serializers.BooleanField(default=False)
    area_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class ComponentInput(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    description = serializers.CharField()
    quantity = serializers.IntegerField(min_value=1, max_value=2147483647)


class ComponentCreateInput(ComponentInput):
    grouping = serializers.BooleanField(default=False)


class RevisionInput(serializers.Serializer):
    reason = serializers.CharField()
    base_revision = serializers.IntegerField(min_value=1)
    exclude_paths = serializers.ListField(child=serializers.CharField(max_length=500), required=False, default=list)


def resolve_applications(applications):
    units = None
    parts = {}
    resolved = []
    for data in applications:
        if data["all_clients"]:
            customer_key, customer_name, selected = "", "All Clients", []
        else:
            if units is None:
                units = {int(row["bu_id"]): row["bu_name"] for row in catalog.business_units()}
            bu_id = data["bu_id"]
            if bu_id not in units:
                raise serializers.ValidationError({"applications": "Unknown BU."})
            customer_key, customer_name = str(bu_id), units[bu_id]
            selected = []
            if data["pn_ids"]:
                if bu_id not in parts:
                    parts[bu_id] = {int(row["pn_id"]): row for row in catalog.part_numbers(bu_id)}
                for pn_id in dict.fromkeys(data["pn_ids"]):
                    if pn_id not in parts[bu_id]:
                        raise serializers.ValidationError({"applications": "PN does not belong to the selected BU."})
                    row = parts[bu_id][pn_id]
                    selected.append({"pn_id": pn_id, "ssiPN": row["ssiPN"]})
        resolved.append(dict(customer_key=customer_key, customer_name=customer_name,
                             all_clients=data["all_clients"], part_numbers=selected,
                             station=data["station"], equipment_code=data["equipment_code"]))
    return resolved
