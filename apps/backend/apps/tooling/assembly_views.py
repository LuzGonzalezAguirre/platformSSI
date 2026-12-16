from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError
from .models import Fixture
from .views import ToolingView
from .file_views import private_response, storage_error
from .assembly_export import export_assembly


class AssemblyDownloadView(ToolingView):
    def get(self, request, fixture_id):
        get_object_or_404(Fixture, pk=fixture_id)
        try:
            stream, filename = export_assembly(fixture_id, request.user)
        except DjangoValidationError as exc:
            if getattr(exc, "code", None) == "fixture_inactive":
                raise PermissionDenied("Assembly is inactive or blocked.") from exc
            raise ValidationError(exc.messages) from exc
        except OSError:
            raise storage_error() from None
        return private_response(stream, filename, "application/zip")
