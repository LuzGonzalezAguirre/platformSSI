from django.db import migrations


def grant_warehouse_delete(apps, schema_editor):
    """Preserve existing deletion capabilities of the two approved system roles."""
    alias = schema_editor.connection.alias
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")
    permission, _ = Permission.objects.using(alias).get_or_create(
        key="warehouse.delete",
        defaults={
            "module": "warehouse",
            "action": "delete",
            "description": "Eliminar registros en Almacén",
        },
    )
    roles = Role.objects.using(alias).filter(
        slug__in=["supervisor", "inventory_engineer"],
        is_system=True,
    )
    for role in roles:
        RolePermission.objects.using(alias).get_or_create(role=role, permission=permission)


class Migration(migrations.Migration):
    dependencies = [("permissions", "0003_tooling_manufacturing")]
    # Do not revoke permissions that might have been granted independently.
    operations = [migrations.RunPython(grant_warehouse_delete, migrations.RunPython.noop)]
