from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from .models import ToolingArea, ToolingSettings
from . import catalog
from .area_naming import area_prefix, root_identity, validate_config
from .naming import revision_label, safe_component
from .services import record_activity
from .views import ToolingView

FIELDS = ("naming_mode", "area_template", "combined_template", "child_digits", "code_template", "revision_template")


class AreaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ToolingArea
        fields = ("id", "qwall_bu_id", "name", "prefix", "is_active", "last_value")
        read_only_fields = ("id", "qwall_bu_id", "last_value")

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if validated_data:
            instance.save(update_fields=list(validated_data))
        return instance

    def validate_prefix(self, value):
        try:
            value = area_prefix(value)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        qs = ToolingArea.objects.filter(prefix__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Area prefix already exists.")
        return value


def source_units():
    return {int(row["bu_id"]): row["bu_name"] for row in catalog.business_units()}


class AreaSourceView(ToolingView):
    permission_module = "administration"
    permission_action_map = {"GET": "edit", "OPTIONS": "edit"}

    def get(self, request):
        return Response({"data": catalog.business_units()})


class AreaMappingInput(serializers.Serializer):
    qwall_bu_id = serializers.IntegerField(min_value=1)
    prefix = serializers.CharField(max_length=40)
    is_active = serializers.BooleanField(default=True)


class NamingConfigSerializer(serializers.ModelSerializer):
    child_digits = serializers.IntegerField(min_value=1, max_value=9)

    class Meta:
        model = ToolingSettings
        fields = FIELDS


class AreaCatalogView(ToolingView):
    def get(self, request):
        settings = ToolingSettings.objects.get(pk=1)
        return Response({"naming_mode": settings.naming_mode, "areas": AreaSerializer(ToolingArea.objects.filter(is_active=True).order_by("name"), many=True).data})


class AdminAreasView(ToolingView):
    permission_module = "administration"
    permission_action_map = {"GET": "edit", "POST": "edit", "OPTIONS": "edit"}

    def get(self, request):
        return Response(AreaSerializer(ToolingArea.objects.order_by("name"), many=True).data)

    @transaction.atomic
    def post(self, request):
        incoming = AreaMappingInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        units = source_units()
        bu_id = data["qwall_bu_id"]
        if bu_id not in units:
            raise ValidationError({"qwall_bu_id": "Unknown Q-Wall area."})
        ToolingSettings.objects.select_for_update().get(pk=1)
        if ToolingArea.objects.filter(qwall_bu_id=bu_id).exists():
            raise ValidationError({"qwall_bu_id": "Area already configured."})
        serializer = AreaSerializer(data={"name": units[bu_id], "prefix": data["prefix"], "is_active": data["is_active"]})
        serializer.is_valid(raise_exception=True)
        area = serializer.save(qwall_bu_id=bu_id)
        record_activity(actor=request.user, action="AREA_CREATED", details=dict(AreaSerializer(area).data))
        return Response(AreaSerializer(area).data, status=201)


class AdminAreaDetailView(ToolingView):
    permission_module = "administration"
    permission_action_map = {"PATCH": "edit", "OPTIONS": "edit"}

    @transaction.atomic
    def patch(self, request, area_id):
        ToolingSettings.objects.select_for_update().get(pk=1)
        area = get_object_or_404(ToolingArea.objects.select_for_update(), pk=area_id)
        before = dict(AreaSerializer(area).data)
        payload = {key: request.data[key] for key in ("prefix", "is_active") if key in request.data}
        if area.qwall_bu_id is None:
            bu_id = serializers.IntegerField(min_value=1).run_validation(request.data.get("qwall_bu_id"))
            units = source_units()
            if bu_id not in units:
                raise ValidationError({"qwall_bu_id": "Unknown Q-Wall area."})
            if ToolingArea.objects.filter(qwall_bu_id=bu_id).exclude(pk=area.pk).exists():
                raise ValidationError({"qwall_bu_id": "Area already configured."})
            payload["name"] = units[bu_id]
        else:
            bu_id = area.qwall_bu_id
            if "qwall_bu_id" in request.data and request.data["qwall_bu_id"] != bu_id:
                raise ValidationError({"qwall_bu_id": "Area source cannot be changed."})
        serializer = AreaSerializer(area, data=payload, partial=True)
        serializer.is_valid(raise_exception=True)
        area = serializer.save(qwall_bu_id=bu_id)
        after = dict(AreaSerializer(area).data)
        if before != after:
            record_activity(actor=request.user, action="AREA_UPDATED", details={"before": before, "after": after})
        return Response(after)


class NamingConfigView(ToolingView):
    permission_module = "administration"
    permission_action_map = {"GET": "edit", "PATCH": "edit", "OPTIONS": "edit"}

    def get(self, request):
        return Response(NamingConfigSerializer(ToolingSettings.objects.get(pk=1)).data)

    @transaction.atomic
    def patch(self, request):
        obj = ToolingSettings.objects.select_for_update().get(pk=1)
        before = dict(NamingConfigSerializer(obj).data)
        serializer = NamingConfigSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        values = {**before, **serializer.validated_data}
        try:
            validate_config(values, values["code_template"], values["revision_template"])
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        if values != before:
            serializer.save()
            record_activity(actor=request.user, action="NAMING_UPDATED", details={"before": before, "after": values})
        return Response(NamingConfigSerializer(obj).data)


class NamingConfigPreviewView(ToolingView):
    permission_module = "administration"
    permission_action_map = {"POST": "edit", "OPTIONS": "edit"}

    def post(self, request):
        obj = ToolingSettings.objects.get(pk=1)
        serializer = NamingConfigSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        values = {**dict(NamingConfigSerializer(obj).data), **serializer.validated_data}
        try:
            validate_config(values, values["code_template"], values["revision_template"])
            for field, value in values.items():
                setattr(obj, field, value)
            area_id = serializers.IntegerField(min_value=1, allow_null=True).run_validation(request.data.get("area_id"))
            number, code, template, _, _ = root_identity(obj, area_id)
            child = safe_component(f"{code}-{1:0{obj.child_digits}d}")
            nested = safe_component(f"{child}-{1:0{obj.child_digits}d}")
            label = revision_label(template, 1)
            safe_component(f"{child}_{label}")
            safe_component(f"{nested}_{label}")
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response({"code": code, "child": child, "nested": nested, "full_name": f"{code}_{label}", "next_sequence": str(number)})
