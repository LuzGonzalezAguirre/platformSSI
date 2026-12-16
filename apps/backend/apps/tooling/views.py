import os
import tempfile

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import OuterRef, Subquery, Prefetch, Q, Count
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.permissions.drf import HasMappedModulePermission
from apps.permissions.services import PermissionService
from . import catalog
from .models import Fixture, FixtureRevision, ReferenceImage, ToolingSettings, ToolingSequence, ToolingAuditLog
from .naming import fixture_code, revision_label, safe_component
from .area_naming import root_identity
from .hierarchy import child_preview
from .serializers import (FixtureSerializer, FixtureDetailSerializer, ActivitySerializer,
                          SettingsSerializer, ActivationSerializer)
from .services import set_fixture_active, record_activity
from .storage import allowed_root
from .storage_adapter import is_network, configured_root, root_key
from .proxy_client import network_diagnostics, StorageProxyUnavailable


class ToolingView(APIView):
    permission_classes = [HasMappedModulePermission]
    permission_module = "tooling"
    permission_action_map = {"GET": "view", "HEAD": "view", "OPTIONS": "view"}


def fixture_queryset():
    latest = FixtureRevision.objects.filter(fixture_id=OuterRef("pk")).order_by("-number")
    return Fixture.objects.select_related("created_by", "parent").prefetch_related("applications", Prefetch("images", queryset=ReferenceImage.objects.filter(is_active=True).order_by("pk"))).annotate(
        current_revision_id=Subquery(latest.values("pk")[:1]),
        current_revision_number=Subquery(latest.values("number")[:1]),
        current_revision_label=Subquery(latest.values("label")[:1]),
        current_revision_file_count=Subquery(latest.annotate(file_count=Count("files")).values("file_count")[:1]),
    ).order_by("-created_at", "-pk")


class FixtureListView(generics.ListAPIView):
    permission_classes = [HasMappedModulePermission]
    permission_module = "tooling"
    permission_action_map = ToolingView.permission_action_map
    serializer_class = FixtureSerializer

    def get_queryset(self):
        qs = fixture_queryset().filter(parent__isnull=True)
        search = self.request.query_params.get("search", "").strip()
        if search:
            # Resolve matching descendants to their root without relying on code prefixes.
            parents = dict(Fixture.objects.values_list("pk", "parent_id"))
            matches = Fixture.objects.filter(Q(code__icontains=search) | Q(name__icontains=search) |
                           Q(description__icontains=search) | Q(applications__equipment_code__icontains=search) |
                           Q(applications__station__icontains=search) |
                           Q(applications__part_numbers__icontains=search)).values_list("pk", flat=True).distinct()
            roots = set()
            for pk in matches:
                seen = set()
                while pk in parents and pk not in seen:
                    seen.add(pk)
                    parent_id = parents[pk]
                    if parent_id is None:
                        roots.add(pk)
                        break
                    pk = parent_id
            qs = qs.filter(pk__in=roots)
        active = self.request.query_params.get("status")
        if active in ("active", "inactive"):
            qs = qs.filter(is_active=active == "active")
        bu = self.request.query_params.get("bu_id")
        if bu == "all":
            qs = qs.filter(applications__all_clients=True).distinct()
        elif bu:
            qs = qs.filter(Q(applications__customer_key=bu) | Q(applications__all_clients=True)).distinct()
        return qs


class FixtureDetailView(ToolingView):
    def get(self, request, fixture_id):
        obj = get_object_or_404(fixture_queryset().prefetch_related(
            "revisions__files", "revisions__created_by",
        ), pk=fixture_id)
        return Response(FixtureDetailSerializer(obj).data)


class ComponentListView(ToolingView):
    def get(self, request, fixture_id):
        get_object_or_404(Fixture, pk=fixture_id)
        qs = fixture_queryset().filter(parent_id=fixture_id).order_by("sequence")
        if request.query_params.get("tree") != "1":
            return Response(FixtureSerializer(qs, many=True).data)
        # Breadth-first retrieval; flat response avoids recursion limits on the API.
        from .serializers import AssemblyNodeSerializer
        from .hierarchy import effectively_active, blocking_ancestor
        parent = Fixture.objects.get(pk=fixture_id)
        active = {fixture_id: effectively_active(parent)}
        ancestor = blocking_ancestor(parent)
        blockers = {fixture_id: {"id": ancestor.pk, "code": ancestor.code} if ancestor else None}
        own = {fixture_id: (parent.is_active, parent.code)}
        frontier = [fixture_id]
        result = []
        seen = {fixture_id}
        while frontier:
            nodes = list(fixture_queryset().filter(parent_id__in=frontier).order_by("parent_id", "sequence"))
            frontier = []
            for node in nodes:
                if node.pk in seen:
                    raise ValidationError("Invalid fixture hierarchy.")
                seen.add(node.pk)
                active[node.pk] = active[node.parent_id] and node.is_active
                node.tree_active = active[node.pk]
                parent_active, parent_code = own[node.parent_id]
                blockers[node.pk] = blockers[node.parent_id] if parent_active else {"id": node.parent_id, "code": parent_code}
                node.tree_blocked_by = blockers[node.pk]
                own[node.pk] = (node.is_active, node.code)
                result.append(node)
                frontier.append(node.pk)
        return Response(AssemblyNodeSerializer(result, many=True).data)


class ComponentPreviewView(ToolingView):
    def get(self, request, fixture_id):
        parent = get_object_or_404(Fixture, pk=fixture_id)
        try:
            _, code, template = child_preview(parent, ToolingSettings.objects.get(pk=1).child_digits)
            label = revision_label(template, 1)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response({"code": code, "revision": label, "full_name": f"{code}_{label}"})


class FixtureActivityView(generics.ListAPIView):
    permission_classes = [HasMappedModulePermission]
    permission_module = "tooling"
    permission_action_map = ToolingView.permission_action_map
    serializer_class = ActivitySerializer

    def get_queryset(self):
        fixture = get_object_or_404(Fixture, pk=self.kwargs["fixture_id"])
        return ToolingAuditLog.objects.filter(fixture=fixture).select_related("actor")


class FixtureActivationView(ToolingView):
    permission_action_map = {"POST": "edit", "OPTIONS": "view"}

    def post(self, request, fixture_id):
        get_object_or_404(Fixture, pk=fixture_id)
        data = ActivationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            obj = set_fixture_active(fixture_id=fixture_id, active=data.validated_data["is_active"], actor=request.user)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return Response({"id": obj.pk, "is_active": obj.is_active})


class SummaryView(ToolingView):
    def get(self, request):
        return Response(Fixture.objects.filter(parent__isnull=True).aggregate(
            total=Count("pk"), active=Count("pk", filter=Q(is_active=True)),
            inactive=Count("pk", filter=Q(is_active=False)),
        ))


class BusinessUnitsView(ToolingView):
    def get(self, request):
        return Response({"data": catalog.business_units()})


class PartNumbersView(ToolingView):
    def get(self, request):
        try:
            bu_id = int(request.query_params.get("bu_id", ""))
            if bu_id <= 0:
                raise ValueError
        except ValueError:
            raise ValidationError({"bu_id": "A valid BU is required."})
        return Response({"data": catalog.part_numbers(bu_id)})


class NamingPreviewView(ToolingView):
    def get(self, request):
        obj = ToolingSettings.objects.get(pk=1)
        area_id = serializers.IntegerField(min_value=1, allow_null=True).run_validation(request.query_params.get("area_id"))
        try:
            number, code, template, _, _ = root_identity(obj, area_id)
            label = revision_label(template, 1)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response({"code": code, "revision": label, "full_name": f"{code}_{label}",
                         "is_reserved": False})


class SettingsView(ToolingView):
    permission_module = "administration"
    permission_action_map = {"GET": "edit", "HEAD": "edit", "OPTIONS": "edit", "PATCH": "edit"}

    def get(self, request):
        data = dict(SettingsSerializer(ToolingSettings.objects.get(pk=1)).data)
        data["next_sequence"] = str(ToolingSequence.objects.get(pk=1).last_value + 1)
        return Response(data)

    @transaction.atomic
    def patch(self, request):
        obj = ToolingSettings.objects.select_for_update().get(pk=1)
        before = {key: getattr(obj, key) for key in ("code_template", "revision_template", "design_root", "image_root")}
        serializer = SettingsSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        values = {**before, **serializer.validated_data}
        number = ToolingSequence.objects.get(pk=1).last_value + 1
        try:
            code = fixture_code(values["code_template"], number)
            label = revision_label(values["revision_template"], 1)
            safe_component(f"{code}_{label}")
            for field, env in (("design_root", "TOOLING_DESIGN_MOUNT"), ("image_root", "TOOLING_IMAGE_MOUNT")):
                if values[field] and (field in serializer.validated_data or not before[field]):
                    values[field] = configured_root(values[field], "design" if field == "design_root" else "images")
        except (DjangoValidationError, OSError) as exc:
            raise ValidationError({"detail": "Invalid naming or inaccessible permitted storage root."}) from exc
        changes = {key: {"before": before[key], "after": value} for key, value in values.items() if value != before[key]}
        if changes:
            serializer.save(**values)
            # Keep private storage paths out of fixture-level history.
            record_activity(actor=request.user, action="SETTINGS_UPDATED", details=changes)
        data = dict(SettingsSerializer(obj).data)
        data["next_sequence"] = str(number)
        return Response(data)


class SettingsPreviewView(SettingsView):
    permission_action_map = {"POST": "edit", "OPTIONS": "edit"}
    http_method_names = ["post", "options"]

    def post(self, request):
        serializer = SettingsSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = ToolingSettings.objects.get(pk=1)
        number = ToolingSequence.objects.get(pk=1).last_value + 1
        try:
            code = fixture_code(serializer.validated_data.get("code_template", obj.code_template), number)
            label = revision_label(serializer.validated_data.get("revision_template", obj.revision_template), 1)
            if Fixture.objects.filter(code__iexact=code).exists():
                raise DjangoValidationError("Generated code already exists.")
            safe_component(f"{code}_{label}")
        except DjangoValidationError as exc:
            raise ValidationError({"detail": exc.messages}) from exc
        return Response({"code": code, "revision": label, "full_name": f"{code}_{label}",
                         "next_sequence": str(number), "is_reserved": False})


def probe_storage(value, env, network_result=None):
    result = {"configured": bool(value), "readable": False, "writable": False, "status": "unconfigured"}
    if not value:
        return result
    if is_network(value):
        try:
            entry = (network_result if network_result is not None else network_diagnostics())["design" if env == "TOOLING_DESIGN_MOUNT" else "images"]
            if root_key(entry["path"]) == root_key(value):
                return {k: entry[k] for k in result}
        except (StorageProxyUnavailable, KeyError):
            pass
        result["status"] = "inaccessible"
        return result
    try:
        root = allowed_root(value, env)
        with os.scandir(root) as entries:
            next(entries, None)
        result["readable"] = True
        result["status"] = "write_failed"
        # TemporaryFile removes its own test artifact when closed.
        with tempfile.TemporaryFile(dir=root) as stream:
            stream.write(b"tooling-storage-check")
            stream.flush()
            stream.seek(0)
            if stream.read() != b"tooling-storage-check":
                raise OSError("Readback failed.")
        result["writable"] = True
        result["status"] = "ok"
    except (DjangoValidationError, OSError, ValueError, RuntimeError):
        if not result["readable"]:
            result["status"] = "inaccessible"
    return result


class SettingsStorageTestView(SettingsView):
    permission_action_map = {"POST": "edit", "OPTIONS": "edit"}
    http_method_names = ["post", "options"]

    def post(self, request):
        serializer = SettingsSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = ToolingSettings.objects.get(pk=1)
        design = serializer.validated_data.get("design_root", obj.design_root)
        images = serializer.validated_data.get("image_root", obj.image_root)
        network = None
        if is_network(design) or is_network(images):
            try:
                network = network_diagnostics()
            except StorageProxyUnavailable:
                network = {}
        return Response({
            "design": probe_storage(design, "TOOLING_DESIGN_MOUNT", network),
            "images": probe_storage(images, "TOOLING_IMAGE_MOUNT", network),
        })


class SettingsNetworkTestView(SettingsView):
    permission_action_map = {"POST": "edit", "OPTIONS": "edit"}
    http_method_names = ["post", "options"]

    def post(self, request):
        from .proxy_client import network_diagnostics
        return Response(network_diagnostics())
