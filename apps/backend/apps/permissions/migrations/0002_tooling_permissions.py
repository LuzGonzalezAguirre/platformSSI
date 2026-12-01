from django.db import migrations, models


def grant_tooling(apps, schema_editor):
    alias = schema_editor.connection.alias
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")
    roles = Role.objects.using(alias).filter(slug__in=[
        "quality_engineer", "process_engineer", "maintenance_engineer", "inventory_engineer", "admin",
    ])
    for action, description in (
        ("view", "Consultar fixturas"),
        ("create", "Registrar fixturas"),
        ("edit", "Gestionar fixturas y revisiones"),
    ):
        permission, _ = Permission.objects.using(alias).get_or_create(
            key=f"tooling.{action}",
            defaults={"module": "tooling", "action": action, "description": description},
        )
        for role in roles:
            RolePermission.objects.using(alias).get_or_create(role=role, permission=permission)


def reverse_tooling(apps, schema_editor):
    apps.get_model("permissions", "Permission").objects.using(
        schema_editor.connection.alias
    ).filter(module="tooling").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0001_initial")]
    operations = [
        migrations.AlterField(
            model_name="permission", name="module",
            field=models.CharField(max_length=50, choices=[
                ("production", "Producción"), ("quality", "Calidad"),
                ("maintenance", "Mantenimiento"), ("warehouse", "Almacén"),
                ("tooling", "Tooling Manager"), ("administration", "Administración"),
            ]),
        ),
        migrations.RunPython(grant_tooling, reverse_tooling),
    ]
