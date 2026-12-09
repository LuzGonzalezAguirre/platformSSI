from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tooling", "0002_assembly_foundation")]
    operations = [
        migrations.AddField(model_name="toolingsettings", name="naming_mode", field=models.CharField(max_length=12, choices=[("global", "Global"), ("area", "Area"), ("combined", "Combined")], default="global")),
        migrations.AddField(model_name="toolingsettings", name="area_template", field=models.CharField(max_length=200, default="{area}-{sequence:03d}")),
        migrations.AddField(model_name="toolingsettings", name="combined_template", field=models.CharField(max_length=200, default="fix_{area}_{sequence:03d}")),
        migrations.AddField(model_name="toolingsettings", name="child_digits", field=models.PositiveSmallIntegerField(default=2)),
    ]
