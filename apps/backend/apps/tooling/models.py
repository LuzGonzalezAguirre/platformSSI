from django.conf import settings
from django.db import models


class ToolingSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    code_template = models.CharField(max_length=200, default="fix_SSI_{sequence:03d}")
    revision_template = models.CharField(max_length=100, default="rev.{revision}")
    design_root = models.CharField(max_length=500, blank=True)
    image_root = models.CharField(max_length=500, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class ToolingSequence(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    last_value = models.PositiveBigIntegerField(default=0)


class Fixture(models.Model):
    code = models.CharField(max_length=200, unique=True, editable=False)
    sequence = models.PositiveBigIntegerField(unique=True, editable=False)
    name = models.CharField(max_length=255)
    description = models.TextField()
    revision_template = models.CharField(max_length=100, editable=False)
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tooling_fixtures")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class FixtureApplication(models.Model):
    fixture = models.ForeignKey(Fixture, on_delete=models.PROTECT, related_name="applications")
    customer_key = models.CharField(max_length=100, blank=True)
    customer_name = models.CharField(max_length=255, blank=True)
    all_clients = models.BooleanField(default=False)
    part_numbers = models.JSONField(default=list, blank=True)
    station = models.CharField(max_length=255, blank=True)
    equipment_code = models.CharField(max_length=255, blank=True)


class FixtureRevision(models.Model):
    fixture = models.ForeignKey(Fixture, on_delete=models.PROTECT, related_name="revisions")
    number = models.PositiveIntegerField()
    label = models.CharField(max_length=100)
    reason = models.TextField()
    storage_root = models.CharField(max_length=500)
    relative_directory = models.CharField(max_length=500)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tooling_revisions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["fixture", "number"], name="tooling_unique_revision_number")]


class RevisionFile(models.Model):
    revision = models.ForeignKey(FixtureRevision, on_delete=models.PROTECT, related_name="files")
    relative_path = models.CharField(max_length=500)
    path_key = models.CharField(max_length=500, editable=False)
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["revision", "path_key"], name="tooling_unique_revision_path")]


class ReferenceImage(models.Model):
    fixture = models.ForeignKey(Fixture, on_delete=models.PROTECT, related_name="images")
    storage_root = models.CharField(max_length=500)
    relative_path = models.CharField(max_length=500)
    original_name = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64)
    size_bytes = models.PositiveBigIntegerField()
    is_active = models.BooleanField(default=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(auto_now_add=True)


class ToolingAuditLog(models.Model):
    fixture = models.ForeignKey(Fixture, on_delete=models.PROTECT, null=True, blank=True, related_name="activity")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=50)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
