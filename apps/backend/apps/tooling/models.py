from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.core.exceptions import ValidationError


class ToolingSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    code_template = models.CharField(max_length=200, default="fix_SSI_{sequence:03d}")
    naming_mode = models.CharField(max_length=12, choices=[("global", "Global"), ("area", "Area"), ("combined", "Combined")], default="global")
    area_template = models.CharField(max_length=200, default="{area}-{sequence:03d}")
    combined_template = models.CharField(max_length=200, default="fix_{area}_{sequence:03d}")
    child_digits = models.PositiveSmallIntegerField(default=2)
    revision_template = models.CharField(max_length=100, default="rev.{revision}")
    design_root = models.CharField(max_length=500, blank=True)
    image_root = models.CharField(max_length=500, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class ToolingSequence(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    last_value = models.PositiveBigIntegerField(default=0)


class ToolingArea(models.Model):
    qwall_bu_id = models.PositiveBigIntegerField(null=True, blank=True, unique=True, editable=False)
    name = models.CharField(max_length=255)
    prefix = models.CharField(max_length=40)
    is_active = models.BooleanField(default=True)
    last_value = models.PositiveBigIntegerField(default=0, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("prefix"), name="tooling_area_prefix_ci"),
        ]


    def save(self, *args, **kwargs):
        # Metadata edits must not overwrite a counter allocated by another instance.
        # Only the allocator explicitly writes last_value under a row lock.
        if not self._state.adding and kwargs.get("update_fields") is None:
            kwargs["update_fields"] = ["name", "prefix", "is_active"]
        super().save(*args, **kwargs)


class Fixture(models.Model):
    code = models.CharField(max_length=200, unique=True, editable=False)
    sequence = models.PositiveBigIntegerField(editable=False)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children", editable=False)
    area = models.ForeignKey(ToolingArea, null=True, blank=True, on_delete=models.PROTECT, related_name="fixtures", editable=False)
    uses_area_sequence = models.BooleanField(default=False, editable=False)
    quantity = models.PositiveIntegerField(default=1)
    last_child_sequence = models.PositiveBigIntegerField(default=0, editable=False)
    name = models.CharField(max_length=255)
    description = models.TextField()
    revision_template = models.CharField(max_length=100, editable=False)
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tooling_fixtures")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("code"), name="tooling_fixture_code_ci"),
            models.UniqueConstraint(fields=["sequence"], condition=models.Q(parent__isnull=True, uses_area_sequence=False), name="tooling_global_sequence_unique"),
            models.UniqueConstraint(fields=["area", "sequence"], condition=models.Q(parent__isnull=True, uses_area_sequence=True), name="tooling_area_sequence_unique"),
            models.UniqueConstraint(fields=["parent", "sequence"], condition=models.Q(parent__isnull=False), name="tooling_child_sequence_unique"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name="tooling_quantity_positive"),
            models.CheckConstraint(condition=models.Q(parent__isnull=False) | models.Q(quantity=1), name="tooling_root_quantity_one"),
            models.CheckConstraint(condition=~models.Q(parent=models.F("pk")), name="tooling_parent_not_self"),
            models.CheckConstraint(condition=models.Q(uses_area_sequence=False) | models.Q(parent__isnull=True, area__isnull=False), name="tooling_area_sequence_scope"),
            models.CheckConstraint(condition=models.Q(parent__isnull=True) | models.Q(area__isnull=True), name="tooling_child_area_inherited"),
            models.CheckConstraint(condition=models.Q(sequence__gte=1), name="tooling_sequence_positive"),
        ]

    def save(self, *args, **kwargs):
        # Identities and ownership are fixed after registration.
        if self.pk is not None and not self._state.adding:
            fields = ("code", "sequence", "parent_id", "area_id", "uses_area_sequence", "revision_template")
            previous = type(self).objects.using(self._state.db).filter(pk=self.pk).values(*fields).first()
            if previous and any(previous[field] != getattr(self, field) for field in fields):
                raise ValidationError("Fixture identity and ownership cannot be changed.")
            # Normal metadata saves cannot overwrite a counter from a stale instance.
            if kwargs.get("update_fields") is None:
                kwargs["update_fields"] = ["name", "description", "quantity", "is_active", "updated_at"]
            elif "last_child_sequence" in kwargs["update_fields"]:
                current = type(self).objects.using(self._state.db).filter(pk=self.pk).values_list("last_child_sequence", flat=True).first()
                if current is not None and self.last_child_sequence < current:
                    raise ValidationError("Component counter cannot move backwards.")
        super().save(*args, **kwargs)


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
