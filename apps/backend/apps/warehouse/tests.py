from contextlib import ExitStack
from datetime import date
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps
from django.db import connection
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase

from apps.identity.models import User
from apps.permissions.models import Role, RolePermission, UserRole
from apps.permissions.services import PermissionService
from apps.warehouse.models import DeliveryAction, StorageLayout, StorageLocation, StorageRack
from apps.warehouse.services.warehouse_service import WarehouseService
from apps.warehouse.views.storage_utilization import serialize_rack


class MixedPalletCalculationTests(TestCase):
    def setUp(self):
        self.rack = StorageRack.objects.create(number=1)
        for level in range(1, 5):
            StorageLocation.objects.create(rack=self.rack, level=level)

    def test_mixed_pallets_represent_83_percent(self):
        location = self.rack.locations.get(level=1)
        location.standard_pallets = 1
        location.euro_pallets = 1
        location.save()
        rack = StorageRack.objects.prefetch_related("locations").get(pk=self.rack.pk)
        self.assertEqual(serialize_rack(rack)["levels"][0]["utilization"], 83.33)

    def test_two_standard_pallets_are_full(self):
        location = self.rack.locations.get(level=2)
        location.standard_pallets = 2
        location.save()
        rack = StorageRack.objects.prefetch_related("locations").get(pk=self.rack.pk)
        self.assertEqual(serialize_rack(rack)["levels"][1]["utilization"], 100)


class WarehouseAuthorizationPolicyTests(APITestCase):
    ROOT = "/api/v1/warehouse/"
    ACTIONS = ROOT + "delivery-performance/actions/"
    STORAGE = ROOT + "storage-utilization/"
    READ_PATHS = (
        "parts/12345.1/revisions/",
        "parts/12345.1/bom/1/",
        "parts/12345.1/ctb/1/",
        "demand/",
        "revenue-forecast/?start_date=2026-10-01&end_date=2026-10-31",
        "shipping-revenue-daily/?start_date=2026-10-01&end_date=2026-10-31",
        "shipping-revenue-summary/?start_date=2026-10-01&end_date=2026-10-31",
        "delivery-performance/?year=2026",
        "delivery-performance/actions/",
        "shelf-life/?as_of=2026-10-01",
        "storage-utilization/",
    )
    ACTION_DATA = {
        "chart": "weeklyTrend",
        "period_key": "2026-10-05",
        "customer": "",
        "reason": "Reason",
        "task": "Task",
        "responsible": "Owner",
        "start_date": "2026-10-05",
        "due_date": "2026-10-06",
        "status": "Pending",
    }

    @classmethod
    def setUpTestData(cls):
        PermissionService.seed_all()
        for slug in ("maintenance_engineer", "operator", "inventory_engineer", "supervisor", "admin"):
            user = User.objects.create_user(employee_id=f"wh-{slug[:16]}")
            UserRole.objects.create(user=user, role=Role.objects.get(slug=slug))
            setattr(cls, slug, user)
        cls.custom = User.objects.create_user(employee_id="wh-custom")
        cls.superuser = User.objects.create_superuser(employee_id="wh-superuser")
        cls.rack = StorageRack.objects.create(number=1, name="Test Rack")
        StorageLayout.objects.update_or_create(pk=1, defaults={"initial_racks_seeded": True})
        StorageLocation.objects.bulk_create(
            [StorageLocation(rack=cls.rack, level=level) for level in range(1, 5)]
        )
        cls.action = DeliveryAction.objects.create(
            **{**cls.ACTION_DATA, "start_date": date(2026, 10, 5), "due_date": date(2026, 10, 6)}
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def grant(self, *actions):
        for action in actions:
            PermissionService.set_user_override(self.custom, f"warehouse.{action}", "grant")

    def assert_read_access(self, user, expected_status):
        self.authenticate(user)
        with ExitStack() as stack:
            stack.enter_context(patch.object(WarehouseService, "__init__", return_value=None))
            mocked_services = [
                stack.enter_context(patch.object(WarehouseService, method, return_value=[]))
                for method in (
                    "get_part_revisions", "get_bom_hierarchy", "get_bom_ctb", "get_demand",
                    "get_revenue_forecast", "get_shipping_revenue_daily", "get_shipping_revenue_summary",
                )
            ]
            mocked_services.append(stack.enter_context(patch(
                "apps.warehouse.views.shelf_life.shelf_life_report", return_value={}
            )))
            mocked_services.append(stack.enter_context(patch(
                "apps.warehouse.views.delivery_performance.report", return_value={}
            )))
            for path in self.READ_PATHS:
                with self.subTest(path=path):
                    response = self.client.get(self.ROOT + path)
                    self.assertEqual(response.status_code, expected_status, response.data)
            for mocked_service in mocked_services:
                if expected_status == status.HTTP_200_OK:
                    mocked_service.assert_called_once()
                else:
                    mocked_service.assert_not_called()

    def write_requests(self):
        action_detail = f"{self.ACTIONS}{self.action.pk}/"
        return (
            ("post", self.ACTIONS, self.ACTION_DATA),
            ("patch", action_detail, {"task": "Modified"}),
            ("delete", action_detail, {}),
            ("post", self.STORAGE, {"name": "Another rack", "level_count": 2}),
            ("patch", self.STORAGE, {"number": self.rack.number, "name": "Modified Rack"}),
            ("delete", f"{self.STORAGE}?number={self.rack.number}", {}),
        )

    def test_all_read_endpoints_deny_authenticated_user_without_warehouse_view(self):
        self.assert_read_access(self.maintenance_engineer, status.HTTP_403_FORBIDDEN)

    def test_all_read_endpoints_allow_warehouse_view(self):
        self.assert_read_access(self.operator, status.HTTP_200_OK)

    def test_head_and_options_require_view(self):
        for user, expected in ((self.operator, 200), (self.maintenance_engineer, 403)):
            self.authenticate(user)
            for method in ("head", "options"):
                with self.subTest(user=user.employee_id, method=method):
                    self.assertEqual(getattr(self.client, method)(self.ACTIONS).status_code, expected)

    def test_unauthenticated_requests_are_denied(self):
        self.client.force_authenticate(user=None)
        for path in self.READ_PATHS:
            with self.subTest(path=path):
                response = self.client.get(self.ROOT + path)
                self.assertIn(response.status_code, (401, 403))
        for method, url, data in self.write_requests():
            with self.subTest(method=method, url=url):
                self.assertIn(getattr(self.client, method)(url, data, format="json").status_code, (401, 403))

    def test_user_without_warehouse_permissions_cannot_write(self):
        self.authenticate(self.maintenance_engineer)
        for method, url, data in self.write_requests():
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(DeliveryAction.objects.count(), 1)
        self.assertEqual(StorageRack.objects.count(), 1)

    def test_read_only_user_cannot_create_edit_or_delete(self):
        self.authenticate(self.operator)
        for method, url, data in self.write_requests():
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.action.refresh_from_db()
        self.rack.refresh_from_db()
        self.assertEqual(self.action.task, self.ACTION_DATA["task"])
        self.assertEqual(self.rack.name, "Test Rack")
        self.assertEqual(DeliveryAction.objects.count(), 1)
        self.assertEqual(StorageRack.objects.count(), 1)

    def test_create_permission_is_independent_from_edit_and_delete(self):
        self.grant("view", "create")
        self.authenticate(self.custom)
        for method, url, data in self.write_requests():
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                expected = (201 if url == self.ACTIONS else 200) if method == "post" else 403
                self.assertEqual(response.status_code, expected, response.data)
        self.assertEqual(DeliveryAction.objects.count(), 2)
        self.assertEqual(StorageRack.objects.count(), 2)

    def test_edit_permission_is_independent_from_create_and_delete(self):
        self.grant("view", "edit")
        self.authenticate(self.custom)
        for method, url, data in self.write_requests():
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, 200 if method == "patch" else 403, response.data)
        self.action.refresh_from_db()
        self.rack.refresh_from_db()
        self.assertEqual(self.action.task, "Modified")
        self.assertEqual(self.rack.name, "Modified Rack")

    def test_delete_permission_is_independent_from_create_and_edit(self):
        self.grant("view", "delete")
        self.authenticate(self.custom)
        requests = self.write_requests()
        for method, url, data in sorted(requests, key=lambda entry: entry[0] == "delete"):
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, data, format="json")
                expected = (204 if url.startswith(self.ACTIONS) else 200) if method == "delete" else 403
                self.assertEqual(response.status_code, expected, response.data)
        self.assertFalse(DeliveryAction.objects.filter(pk=self.action.pk).exists())
        self.assertFalse(StorageRack.objects.filter(pk=self.rack.pk).exists())

    def test_nested_level_changes_require_create_or_delete_in_addition_to_edit(self):
        self.grant("view", "edit")
        self.authenticate(self.custom)
        for count in (3, 5):
            with self.subTest(count=count):
                response = self.client.patch(self.STORAGE, {"number": self.rack.number, "level_count": count}, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(self.rack.locations.count(), 4)

        self.grant("create")
        response = self.client.patch(self.STORAGE, {"number": self.rack.number, "level_count": 5}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.rack.locations.count(), 5)
        response = self.client.patch(self.STORAGE, {"number": self.rack.number, "level_count": 4}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.rack.locations.count(), 5)

        self.grant("delete")
        response = self.client.patch(self.STORAGE, {"number": self.rack.number, "level_count": 4}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.rack.locations.count(), 4)

    def test_supervisor_and_inventory_engineer_keep_explicit_delete_permission(self):
        for user in (self.supervisor, self.inventory_engineer, self.admin, self.superuser):
            with self.subTest(user=user.employee_id):
                self.authenticate(user)
                action = self.client.post(self.ACTIONS, self.ACTION_DATA, format="json")
                self.assertEqual(action.status_code, status.HTTP_201_CREATED)
                detail = f"{self.ACTIONS}{action.data['id']}/"
                self.assertEqual(self.client.patch(detail, {"task": "Updated"}, format="json").status_code, 200)
                self.assertEqual(self.client.delete(detail).status_code, 204)
                created = self.client.post(self.STORAGE, {"name": "New Rack", "level_count": 2}, format="json")
                self.assertEqual(created.status_code, 200)
                new_number = StorageRack.objects.get(name="New Rack").number
                self.assertEqual(self.client.delete(f"{self.STORAGE}?number={new_number}").status_code, 200)

    def test_individual_grant_allows_read_and_revoke_denies(self):
        self.grant("view")
        self.assert_read_access(self.custom, status.HTTP_200_OK)
        PermissionService.set_user_override(self.custom, "warehouse.view", "revoke")
        self.assert_read_access(self.custom, status.HTTP_403_FORBIDDEN)

    def test_individual_delete_revoke_overrides_system_role(self):
        PermissionService.set_user_override(self.inventory_engineer, "warehouse.delete", "revoke")
        self.authenticate(self.inventory_engineer)
        self.assertEqual(self.client.delete(f"{self.ACTIONS}{self.action.pk}/").status_code, 403)
        self.assertEqual(self.client.delete(f"{self.STORAGE}?number={self.rack.number}").status_code, 403)
        self.assertEqual(self.client.patch(self.STORAGE, {"number": self.rack.number, "level_count": 3}, format="json").status_code, 403)

    def test_superuser_can_read_all_without_an_assigned_role(self):
        self.assertFalse(self.superuser.roles.exists())
        self.assert_read_access(self.superuser, status.HTTP_200_OK)

    def test_migration_grants_only_approved_roles_and_is_idempotent(self):
        roles = Role.objects.filter(slug__in=["supervisor", "inventory_engineer"])
        RolePermission.objects.filter(role__in=roles, permission__key="warehouse.delete").delete()
        migration = import_module("apps.permissions.migrations.0004_warehouse_delete_permissions")
        for _ in range(2):
            migration.grant_warehouse_delete(apps, SimpleNamespace(connection=connection))
        self.assertEqual(RolePermission.objects.filter(role__in=roles, permission__key="warehouse.delete").count(), 2)
        self.assertFalse(PermissionService.has_permission(self.operator, "warehouse", "delete"))
        self.assertFalse(PermissionService.has_permission(self.maintenance_engineer, "warehouse", "delete"))
