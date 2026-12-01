from django.db import migrations


def grant_manufacturing(apps, schema_editor):
    alias = schema_editor.connection.alias
    Role = apps.get_model("permissions", "Role")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")
    role = Role.objects.using(alias).filter(slug="manufacturing-engineering").first()
    if role:
        for permission in Permission.objects.using(alias).filter(
            key__in=["tooling.view", "tooling.create", "tooling.edit"]
        ):
            RolePermission.objects.using(alias).get_or_create(role=role, permission=permission)


class Migration(migrations.Migration):
    dependencies = [("permissions", "0002_tooling_permissions")]
    operations = [migrations.RunPython(grant_manufacturing, migrations.RunPython.noop)]
