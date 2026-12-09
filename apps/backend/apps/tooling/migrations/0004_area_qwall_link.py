from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tooling", "0003_naming_configuration")]
    operations = [
        migrations.AddField(model_name="toolingarea", name="qwall_bu_id",
            field=models.PositiveBigIntegerField(null=True, blank=True, unique=True, editable=False)),
    ]
