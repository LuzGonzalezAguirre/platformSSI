from rest_framework import serializers
from .models import Fixture, FixtureApplication, FixtureRevision, RevisionFile, ReferenceImage, ToolingAuditLog, ToolingSettings


class ApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = FixtureApplication
        fields = ("id", "customer_key", "customer_name", "all_clients", "part_numbers", "station", "equipment_code")
        read_only_fields = fields


class FileSerializer(serializers.ModelSerializer):
    class Meta:
        model = RevisionFile
        fields = ("id", "relative_path", "size_bytes", "sha256")
        read_only_fields = fields


class RevisionSerializer(serializers.ModelSerializer):
    files = FileSerializer(many=True, read_only=True)
    created_by_name = serializers.StringRelatedField(source="created_by")

    class Meta:
        model = FixtureRevision
        fields = ("id", "number", "label", "reason", "created_by", "created_by_name", "created_at", "files")
        read_only_fields = fields


class ImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReferenceImage
        fields = ("id", "original_name", "uploaded_at", "uploaded_by")
        read_only_fields = fields


class FixtureSerializer(serializers.ModelSerializer):
    applications = ApplicationSerializer(many=True, read_only=True)
    images = ImageSerializer(many=True, read_only=True)
    current_revision = serializers.SerializerMethodField()
    created_by_name = serializers.StringRelatedField(source="created_by")

    def get_current_revision(self, obj):
        number = getattr(obj, "current_revision_number", None)
        label = getattr(obj, "current_revision_label", None)
        return {"id": getattr(obj, "current_revision_id", None), "number": number, "label": label} if number is not None else None

    class Meta:
        model = Fixture
        fields = ("id", "code", "name", "description", "is_active", "created_at", "updated_at",
                  "created_by", "created_by_name", "applications", "current_revision", "images")
        read_only_fields = fields


class FixtureDetailSerializer(FixtureSerializer):
    revisions = RevisionSerializer(many=True, read_only=True)

    class Meta(FixtureSerializer.Meta):
        fields = FixtureSerializer.Meta.fields + ("revisions",)
        read_only_fields = fields


class ActivitySerializer(serializers.ModelSerializer):
    actor_name = serializers.StringRelatedField(source="actor")

    class Meta:
        model = ToolingAuditLog
        fields = ("id", "action", "actor", "actor_name", "details", "created_at")
        read_only_fields = fields


class SettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ToolingSettings
        fields = ("code_template", "revision_template", "design_root", "image_root", "updated_at")
        read_only_fields = ("updated_at",)


class ActivationSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()
