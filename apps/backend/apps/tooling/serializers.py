from rest_framework import serializers
from .hierarchy import ancestry, effectively_active, root_fixture, blocking_ancestor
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
    applications = serializers.SerializerMethodField()
    effective_active = serializers.SerializerMethodField()
    parent_code = serializers.CharField(source="parent.code", read_only=True, default=None)
    blocked_by = serializers.SerializerMethodField()

    def get_blocked_by(self, obj):
        ancestor = blocking_ancestor(obj)
        return {"id": ancestor.pk, "code": ancestor.code} if ancestor else None

    def get_applications(self, obj):
        return ApplicationSerializer(root_fixture(obj).applications.all(), many=True).data

    def get_effective_active(self, obj):
        return effectively_active(obj)
    images = ImageSerializer(many=True, read_only=True)
    current_revision = serializers.SerializerMethodField()
    created_by_name = serializers.StringRelatedField(source="created_by")

    def get_current_revision(self, obj):
        number = getattr(obj, "current_revision_number", None)
        label = getattr(obj, "current_revision_label", None)
        return {"id": getattr(obj, "current_revision_id", None), "number": number, "label": label} if number is not None else None

    class Meta:
        model = Fixture
        fields = ("id", "code", "name", "description", "is_active", "effective_active", "blocked_by", "parent", "parent_code", "quantity", "created_at", "updated_at",
                  "created_by", "created_by_name", "applications", "current_revision", "images")
        read_only_fields = fields


class AssemblyNodeSerializer(serializers.ModelSerializer):
    current_revision = serializers.SerializerMethodField()
    has_design_files = serializers.SerializerMethodField()

    def get_has_design_files(self, obj):
        return bool(obj.current_revision_file_count)
    effective_active = serializers.BooleanField(source="tree_active", read_only=True)
    blocked_by = serializers.DictField(source="tree_blocked_by", read_only=True, allow_null=True)

    def get_current_revision(self, obj):
        return {"id": obj.current_revision_id, "number": obj.current_revision_number, "label": obj.current_revision_label} if obj.current_revision_id else None

    class Meta:
        model = Fixture
        fields = ("id", "parent", "code", "name", "description", "quantity", "is_active", "effective_active", "blocked_by", "current_revision", "has_design_files")
        read_only_fields = fields


class FixtureDetailSerializer(FixtureSerializer):
    revisions = RevisionSerializer(many=True, read_only=True)
    accumulated_quantity = serializers.SerializerMethodField()
    breadcrumbs = serializers.SerializerMethodField()

    def get_breadcrumbs(self, obj):
        return [{"id": node.pk, "code": node.code, "name": node.name} for node in reversed(list(ancestry(obj)))]

    def get_accumulated_quantity(self, obj):
        from math import prod
        return str(prod(node.quantity for node in ancestry(obj)))

    class Meta(FixtureSerializer.Meta):
        fields = FixtureSerializer.Meta.fields + ("revisions", "accumulated_quantity", "breadcrumbs")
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
