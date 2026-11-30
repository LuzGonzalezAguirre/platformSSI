"""Authenticated private downloads and fixture-level reference images."""
import logging
import tempfile
import uuid
import zipfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework.response import Response

from .models import Fixture, FixtureRevision, RevisionFile, ReferenceImage, ToolingSettings
from .services import record_activity
from .storage import allowed_root, private_path, copy_and_hash, relative_file_path
from .serializers import ImageSerializer
from .views import ToolingView

logger = logging.getLogger(__name__)
IMAGE_TYPES = {"JPEG": (".jpg", "image/jpeg"), "PNG": (".png", "image/png"),
               "WEBP": (".webp", "image/webp"), "GIF": (".gif", "image/gif")}
IMAGE_CONTENT_TYPES = {extension: mime for extension, mime in IMAGE_TYPES.values()}


def ensure_active(fixture):
    if not fixture.is_active:
        raise PermissionDenied("Fixture is inactive.")


def checked_image(upload):
    try:
        with Image.open(upload) as image:
            if image.format not in IMAGE_TYPES or image.width * image.height > 40_000_000:
                raise ValidationError("Unsupported reference image.")
            extension, _ = IMAGE_TYPES[image.format]
            image.verify()
        upload.seek(0)
        return extension
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise ValidationError("Invalid reference image.") from None


# Standalone export formats only; native CAD and unknown formats retain original names.
PREFIXED_EXPORTS = {".stl", ".3mf", ".step", ".stp", ".iges", ".igs"}


def individual_download_name(fixture_code, revision_label, relative_path):
    original = Path(relative_path).name
    if Path(original).suffix.lower() in PREFIXED_EXPORTS:
        return f"{fixture_code}_{revision_label}_{original}"
    return original


def private_response(stream, filename, content_type, attachment=True):
    response = FileResponse(stream, as_attachment=attachment, filename=filename, content_type=content_type)
    if attachment:
        response["Access-Control-Expose-Headers"] = "Content-Disposition"
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def storage_error():
    logger.exception("Tooling private file operation failed")
    return APIException("Private storage operation failed.")


def revision_file_path(revision, file):
    root = allowed_root(revision.storage_root, "TOOLING_DESIGN_MOUNT")
    return private_path(root, f"{revision.relative_directory}/{file.relative_path}")


class RevisionFileDownloadView(ToolingView):
    permission_action_map = {"GET": "view", "OPTIONS": "view"}

    @transaction.atomic
    def get(self, request, fixture_id, revision_id, file_id):
        fixture = get_object_or_404(Fixture.objects.select_for_update(), pk=fixture_id)
        ensure_active(fixture)
        revision = get_object_or_404(FixtureRevision, pk=revision_id, fixture=fixture)
        file = get_object_or_404(RevisionFile, pk=file_id, revision=revision)
        stream = None
        try:
            stream = revision_file_path(revision, file).open("rb")
            filename = individual_download_name(fixture.code, revision.label, file.relative_path)
            record_activity(actor=request.user, fixture=fixture, action="FILE_DOWNLOADED",
                            details={"revision": revision.label, "file": file.relative_path, "download_name": filename})
            return private_response(stream, filename, "application/octet-stream")
        except (OSError, DjangoValidationError):
            if stream:
                stream.close()
            raise storage_error() from None
        except Exception:
            if stream:
                stream.close()
            raise


class RevisionZipDownloadView(ToolingView):
    permission_action_map = {"GET": "view", "OPTIONS": "view"}

    @transaction.atomic
    def get(self, request, fixture_id, revision_id):
        fixture = get_object_or_404(Fixture.objects.select_for_update(), pk=fixture_id)
        ensure_active(fixture)
        revision = get_object_or_404(FixtureRevision, pk=revision_id, fixture=fixture)
        stream = tempfile.TemporaryFile()
        try:
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
                for file in revision.files.order_by("pk"):
                    relative = str(relative_file_path(file.relative_path))
                    archive.write(revision_file_path(revision, file), arcname=relative)
            stream.seek(0)
            record_activity(actor=request.user, fixture=fixture, action="REVISION_DOWNLOADED",
                            details={"revision": revision.label, "format": "zip"})
            return private_response(stream, f"{fixture.code}_{revision.label}.zip", "application/zip")
        except (OSError, DjangoValidationError):
            stream.close()
            raise storage_error() from None
        except Exception:
            stream.close()
            raise


class ReferenceImagesView(ToolingView):
    permission_action_map = {"POST": "edit", "OPTIONS": "view"}
    parser_classes = [MultiPartParser]

    def post(self, request, fixture_id):
        uploads = request.FILES.getlist("images")
        if not uploads:
            raise ValidationError("At least one image is required.")
        validated = [(upload, checked_image(upload)) for upload in uploads]
        created_paths = []
        images = []
        try:
            with transaction.atomic(durable=True):
                fixture = get_object_or_404(Fixture.objects.select_for_update(), pk=fixture_id)
                ensure_active(fixture)
                settings = ToolingSettings.objects.get(pk=1)
                root = allowed_root(settings.image_root, "TOOLING_IMAGE_MOUNT")
                for upload, extension in validated:
                    relative = f"{fixture.code}/{uuid.uuid4().hex}{extension}"
                    target = private_path(root, relative)
                    size, digest = copy_and_hash(upload, target)
                    created_paths.append(target)
                    images.append(ReferenceImage.objects.create(
                        fixture=fixture, storage_root=str(root), relative_path=relative,
                        original_name=upload.name, sha256=digest, size_bytes=size, uploaded_by=request.user,
                    ))
                record_activity(actor=request.user, fixture=fixture, action="IMAGES_ADDED",
                                details={"images": [{"id": image.pk, "name": image.original_name} for image in images]})
                fixture.save(update_fields=["updated_at"])
        except Exception as exc:
            for target in created_paths:
                try:
                    target.unlink(missing_ok=True)
                except OSError:
                    logger.exception("Could not clean incomplete reference image")
            if isinstance(exc, (OSError, DjangoValidationError)):
                raise storage_error() from None
            raise
        return Response(ImageSerializer(images, many=True).data, status=201)


class ReferenceImageContentView(ToolingView):
    permission_action_map = {"GET": "view", "OPTIONS": "view"}

    def get(self, request, fixture_id, image_id):
        image = get_object_or_404(ReferenceImage, fixture_id=fixture_id, pk=image_id, is_active=True)
        try:
            root = allowed_root(image.storage_root, "TOOLING_IMAGE_MOUNT")
            path = private_path(root, image.relative_path)
            mime = IMAGE_CONTENT_TYPES.get(path.suffix.lower())
            if not mime:
                raise ValidationError("Unsupported reference image.")
            return private_response(path.open("rb"), path.name, mime, attachment=False)
        except (OSError, DjangoValidationError):
            raise storage_error() from None


class ReferenceImageRemoveView(ToolingView):
    permission_action_map = {"POST": "edit", "OPTIONS": "view"}
    parser_classes = [JSONParser]

    @transaction.atomic
    def post(self, request, fixture_id, image_id):
        fixture = get_object_or_404(Fixture.objects.select_for_update(), pk=fixture_id)
        ensure_active(fixture)
        image = get_object_or_404(ReferenceImage, fixture=fixture, pk=image_id)
        if image.is_active:
            image.is_active = False
            image.save(update_fields=["is_active"])
            fixture.save(update_fields=["updated_at"])
            record_activity(actor=request.user, fixture=fixture, action="IMAGE_REMOVED",
                            details={"id": image.pk, "name": image.original_name})
        return Response({"id": image.pk, "is_active": False})
