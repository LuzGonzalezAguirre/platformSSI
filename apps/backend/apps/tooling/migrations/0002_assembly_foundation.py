from django.db import migrations, models
from django.db.models.functions import Lower
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("tooling", "0001_initial")]
    operations = [
        migrations.CreateModel(
            name="ToolingArea",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=255)),
                ("prefix", models.CharField(max_length=40)),
                ("is_active", models.BooleanField(default=True)),
                ("last_value", models.PositiveBigIntegerField(default=0, editable=False)),
            ],
            options={"constraints": [models.UniqueConstraint(Lower("prefix"), name="tooling_area_prefix_ci")]},
        ),
        migrations.AddField(model_name="fixture", name="parent", field=models.ForeignKey("tooling.fixture", null=True, blank=True, on_delete=django.db.models.deletion.PROTECT, related_name="children", editable=False)),
        migrations.AddField(model_name="fixture", name="area", field=models.ForeignKey("tooling.toolingarea", null=True, blank=True, on_delete=django.db.models.deletion.PROTECT, related_name="fixtures", editable=False)),
        migrations.AddField(model_name="fixture", name="uses_area_sequence", field=models.BooleanField(default=False, editable=False)),
        migrations.AddField(model_name="fixture", name="quantity", field=models.PositiveIntegerField(default=1)),
        migrations.AddField(model_name="fixture", name="last_child_sequence", field=models.PositiveBigIntegerField(default=0, editable=False)),
        migrations.AlterField(model_name="fixture", name="sequence", field=models.PositiveBigIntegerField(editable=False)),
        migrations.AddConstraint(model_name="fixture", constraint=models.UniqueConstraint(Lower("code"), name="tooling_fixture_code_ci")),
        migrations.AddConstraint(model_name="fixture", constraint=models.UniqueConstraint(fields=["sequence"], condition=models.Q(parent__isnull=True, uses_area_sequence=False), name="tooling_global_sequence_unique")),
        migrations.AddConstraint(model_name="fixture", constraint=models.UniqueConstraint(fields=["area", "sequence"], condition=models.Q(parent__isnull=True, uses_area_sequence=True), name="tooling_area_sequence_unique")),
        migrations.AddConstraint(model_name="fixture", constraint=models.UniqueConstraint(fields=["parent", "sequence"], condition=models.Q(parent__isnull=False), name="tooling_child_sequence_unique")),
        migrations.AddConstraint(model_name="fixture", constraint=models.CheckConstraint(condition=models.Q(quantity__gte=1), name="tooling_quantity_positive")),
        migrations.AddConstraint(model_name="fixture", constraint=models.CheckConstraint(condition=models.Q(parent__isnull=False) | models.Q(quantity=1), name="tooling_root_quantity_one")),
        migrations.AddConstraint(model_name="fixture", constraint=models.CheckConstraint(condition=~models.Q(parent=models.F("pk")), name="tooling_parent_not_self")),
        migrations.AddConstraint(model_name="fixture", constraint=models.CheckConstraint(condition=models.Q(uses_area_sequence=False) | models.Q(parent__isnull=True, area__isnull=False), name="tooling_area_sequence_scope")),
        migrations.AddConstraint(model_name="fixture", constraint=models.CheckConstraint(condition=models.Q(parent__isnull=True) | models.Q(area__isnull=True), name="tooling_child_area_inherited")),
        migrations.AddConstraint(model_name="fixture", constraint=models.CheckConstraint(condition=models.Q(sequence__gte=1), name="tooling_sequence_positive")),
    ]
