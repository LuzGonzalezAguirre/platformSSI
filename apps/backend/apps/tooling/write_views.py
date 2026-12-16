import json
import logging
from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError, APIException
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.permissions.drf import HasMappedModulePermission
from .models import Fixture
from .serializers import RevisionSerializer
from .write_serializers import FixtureInput, FixtureCreateInput, RevisionInput, ComponentInput, ComponentCreateInput, resolve_applications
from .revision_service import create_fixture, create_revision, update_fixture, create_component, update_component

logger = logging.getLogger(__name__)


def multipart_data(request):
    try:
        metadata = json.loads(request.data.get("metadata", ""))
        if not isinstance(metadata, dict):
            raise ValueError
    except (ValueError, TypeError):
        raise ValidationError({"metadata": "A JSON object is required."})
    files = request.FILES.getlist("files")
    paths = request.data.getlist("paths")
    if len(files) != len(paths):
        raise ValidationError("Each uploaded file needs its original relative path.")
    return metadata, list(zip(paths, files))


def run_service(service, **kwargs):
    try:
        return service(**kwargs)
    except DjangoValidationError as exc:
        raise ValidationError(exc.messages) from exc
    except OSError:
        logger.exception("Tooling private storage operation failed")
        raise APIException("Private storage operation failed.") from None


class WriteView(APIView):
    permission_classes = [HasMappedModulePermission]
    permission_module = "tooling"
    permission_action_map = {"POST": "create", "OPTIONS": "view"}
    parser_classes = [MultiPartParser]


class CreateFixtureView(WriteView):
    def post(self, request):
        metadata, uploads = multipart_data(request)
        if any(key in metadata for key in ("parent", "parent_id", "code", "sequence", "uses_area_sequence")):
            raise ValidationError("Fixture identity is allocated by the system.")
        serializer = FixtureCreateInput(data=metadata)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data["applications"] = resolve_applications(data["applications"])
        fixture = run_service(create_fixture, actor=request.user, uploads=uploads, **data)
        return Response({"id": fixture.pk, "code": fixture.code}, status=201)


class CreateComponentView(WriteView):
    def post(self, request, fixture_id):
        get_object_or_404(Fixture, pk=fixture_id)
        metadata, uploads = multipart_data(request)
        if any(key in metadata for key in ("parent", "parent_id", "code", "sequence", "area", "area_id", "applications")):
            raise ValidationError("Component identity and applications are inherited or allocated by the system.")
        serializer = ComponentCreateInput(data=metadata)
        serializer.is_valid(raise_exception=True)
        fixture = run_service(create_component, parent_id=fixture_id, actor=request.user, uploads=uploads, **serializer.validated_data)
        return Response({"id": fixture.pk, "code": fixture.code}, status=201)


class CreateRevisionView(WriteView):
    permission_action_map = {"POST": "edit", "OPTIONS": "view"}

    def post(self, request, fixture_id):
        get_object_or_404(Fixture, pk=fixture_id)
        metadata, uploads = multipart_data(request)
        serializer = RevisionInput(data=metadata)
        serializer.is_valid(raise_exception=True)
        revision = run_service(create_revision, fixture_id=fixture_id, actor=request.user,
                               uploads=uploads, **serializer.validated_data)
        return Response(RevisionSerializer(revision).data, status=201)


class UpdateFixtureView(WriteView):
    permission_action_map = {"PUT": "edit", "OPTIONS": "view"}
    parser_classes = [JSONParser]

    def put(self, request, fixture_id):
        existing = get_object_or_404(Fixture, pk=fixture_id)
        if any(key in request.data for key in ("parent", "parent_id", "code", "sequence", "area", "area_id", "uses_area_sequence", "revision_template", "last_child_sequence")):
            raise ValidationError("Fixture identity and ownership cannot be changed.")
        if existing.parent_id:
            if "applications" in request.data:
                raise ValidationError("Component applications are inherited from the root.")
            serializer = ComponentInput(data=request.data)
            serializer.is_valid(raise_exception=True)
            fixture = run_service(update_component, fixture_id=fixture_id, actor=request.user, **serializer.validated_data)
            return Response({"id": fixture.pk, "code": fixture.code})
        serializer = FixtureInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data["applications"] = resolve_applications(data["applications"])
        fixture = run_service(update_fixture, fixture_id=fixture_id, actor=request.user, **data)
        return Response({"id": fixture.pk, "code": fixture.code})
