import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def initialize(apps, schema_editor):
    alias = schema_editor.connection.alias
    apps.get_model("tooling", "ToolingSettings").objects.using(alias).get_or_create(pk=1)
    apps.get_model("tooling", "ToolingSequence").objects.using(alias).get_or_create(pk=1)


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="ToolingSettings",
            fields=[
                ("id", models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False, serialize=False)),
                ("code_template", models.CharField(max_length=200, default="fix_SSI_{sequence:03d}")),
                ("revision_template", models.CharField(max_length=100, default="rev.{revision}")),
                ("design_root", models.CharField(max_length=500, blank=True)),
                ("image_root", models.CharField(max_length=500, blank=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="ToolingSequence",
            fields=[
                ("id", models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False, serialize=False)),
                ("last_value", models.PositiveBigIntegerField(default=0)),
            ],
        ),
        migrations.CreateModel(
            name="Fixture",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=200, unique=True, editable=False)),
                ("sequence", models.PositiveBigIntegerField(unique=True, editable=False)),
                ("name", models.CharField(max_length=255)),
                ("description", models.TextField()),
                ("revision_template", models.CharField(max_length=100, editable=False)),
                ("is_active", models.BooleanField(default=True, db_index=True)),
                ("created_by", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, related_name="tooling_fixtures", to=settings.AUTH_USER_MODEL)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="FixtureApplication",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fixture", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, related_name="applications", to="tooling.fixture")),
                ("customer_key", models.CharField(max_length=100, blank=True)),
                ("customer_name", models.CharField(max_length=255, blank=True)),
                ("all_clients", models.BooleanField(default=False)),
                ("part_numbers", models.JSONField(default=list, blank=True)),
                ("station", models.CharField(max_length=255, blank=True)),
                ("equipment_code", models.CharField(max_length=255, blank=True)),
            ],
        ),
        migrations.CreateModel(
            name="FixtureRevision",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fixture", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, related_name="revisions", to="tooling.fixture")),
                ("number", models.PositiveIntegerField()),
                ("label", models.CharField(max_length=100)),
                ("reason", models.TextField()),
                ("storage_root", models.CharField(max_length=500)),
                ("relative_directory", models.CharField(max_length=500)),
                ("created_by", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, related_name="tooling_revisions", to=settings.AUTH_USER_MODEL)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-number"], "constraints": [models.UniqueConstraint(fields=["fixture", "number"], name="tooling_unique_revision_number")]},
        ),
        migrations.CreateModel(
            name="RevisionFile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("revision", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, related_name="files", to="tooling.fixturerevision")),
                ("relative_path", models.CharField(max_length=500)),
                ("path_key", models.CharField(max_length=500, editable=False)),
                ("size_bytes", models.PositiveBigIntegerField()),
                ("sha256", models.CharField(max_length=64)),
            ],
            options={"constraints": [models.UniqueConstraint(fields=["revision", "path_key"], name="tooling_unique_revision_path")]},
        ),
        migrations.CreateModel(
            name="ReferenceImage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fixture", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, related_name="images", to="tooling.fixture")),
                ("storage_root", models.CharField(max_length=500)),
                ("relative_path", models.CharField(max_length=500)),
                ("original_name", models.CharField(max_length=255)),
                ("sha256", models.CharField(max_length=64)),
                ("size_bytes", models.PositiveBigIntegerField()),
                ("is_active", models.BooleanField(default=True)),
                ("uploaded_by", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="ToolingAuditLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fixture", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, null=True, blank=True, related_name="activity", to="tooling.fixture")),
                ("actor", models.ForeignKey( on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ("action", models.CharField(max_length=50)),
                ("details", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
            options={"ordering": ["-created_at", "-pk"]},
        ),
        migrations.RunPython(initialize, migrations.RunPython.noop),
    ]
