from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from apps.identity.models import User
from apps.maintenance.services.maintenance_service import MaintenanceService
from apps.ssi_common.filters.base import FilterContext


class MaintenanceBUScopeViewTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            employee_id="mbu-test",
            password="Password123!",
        )

    def setUp(self):
        self.client.force_authenticate(user=self.user)

    @patch(
        "apps.maintenance.views.overview_views.get_allowed_bu_for_user",
        return_value=("VOLVO",),
    )
    @patch(
        "apps.maintenance.views.overview_views."
        "MaintenanceService.get_downtime_reasons_scoped",
        return_value={"data": []},
    )
    def test_reasons_uses_effective_bu_scope(self, service, allowed):
        response = self.client.get(
            "/api/v1/maintenance/overview/reasons/"
            "?start_date=2026-10-01&end_date=2026-10-02"
        )

        self.assertEqual(response.status_code, 200)
        ctx = service.call_args.args[0]
        self.assertEqual(ctx.bu, ("VOLVO",))

    @patch(
        "apps.maintenance.views.overview_views.get_allowed_bu_for_user",
        return_value=("VOLVO",),
    )
    @patch(
        "apps.maintenance.views.overview_views."
        "MaintenanceService.get_downtime_detail_scoped",
        return_value={"data": []},
    )
    def test_detail_intersects_requested_bu_with_allowed_bu(self, service, allowed):
        response = self.client.get(
            "/api/v1/maintenance/overview/detail/"
            "?start_date=2026-10-01&end_date=2026-10-02"
            "&bu=VOLVO&bu=CUMMINS&reason=Equipment"
        )

        self.assertEqual(response.status_code, 200)
        ctx = service.call_args.args[0]
        self.assertEqual(ctx.bu, ("VOLVO",))
        self.assertEqual(service.call_args.args[1], "Equipment")

    @patch(
        "apps.maintenance.views.overview_views.get_allowed_bu_for_user",
        return_value=("VOLVO",),
    )
    @patch(
        "apps.maintenance.views.overview_views."
        "MaintenanceService.get_oee_trend_live_scoped",
        return_value=[],
    )
    def test_oee_trend_uses_same_bu_scope(self, service, allowed):
        response = self.client.get(
            "/api/v1/maintenance/overview/oee-trend/"
            "?start_date=2026-10-01&end_date=2026-10-02"
        )

        self.assertEqual(response.status_code, 200)
        ctx = service.call_args.args[0]
        self.assertEqual(ctx.bu, ("VOLVO",))


    @patch(
        "apps.maintenance.views.overview_views.get_allowed_bu_for_user",
        return_value=("VOLVO", "TULC"),
    )
    @patch(
        "apps.maintenance.views.overview_views.MaintenanceService.get_kpis",
        return_value={"data": {}},
    )
    def test_kpi_explicit_bu_uses_selected_scope(self, service, allowed):
        response = self.client.get(
            "/api/v1/maintenance/overview/kpis/"
            "?start_date=2026-10-01&end_date=2026-10-02&bu=VOLVO"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.call_args.args[0].bu, ("VOLVO",))
        self.assertFalse(service.call_args.kwargs["global_mtbf"])

    @patch(
        "apps.maintenance.views.overview_views.get_allowed_bu_for_user",
        return_value=("VOLVO", "TULC"),
    )
    @patch(
        "apps.maintenance.views.overview_views.MaintenanceService.get_kpis",
        return_value={"data": {}},
    )
    def test_kpi_without_bu_uses_plant_scope(self, service, allowed):
        response = self.client.get(
            "/api/v1/maintenance/overview/kpis/"
            "?start_date=2026-10-01&end_date=2026-10-02"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(service.call_args.kwargs["global_mtbf"])

class MaintenanceBUScopeServiceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.ctx = FilterContext(
            start_date=__import__("datetime").date(2026, 10, 1),
            end_date=__import__("datetime").date(2026, 10, 2),
            bu=("VOLVO",),
        )

    @patch("apps.maintenance.services.maintenance_service._post")
    def test_reasons_excludes_rows_outside_allowed_bu(self, post):
        post.return_value = {
            "data": [
                {
                    "reason": "Equipment",
                    "workcenter": "HM Ensamble Final 2",
                    "workcenter_group": "Heater Module",
                    "total_events": 2,
                    "total_hours": 3.0,
                },
                {
                    "reason": "Equipment",
                    "workcenter": "HM Weld",
                    "workcenter_group": "Heater Module",
                    "total_events": 5,
                    "total_hours": 8.0,
                },
            ]
        }

        result = MaintenanceService.get_downtime_reasons_scoped(self.ctx)

        self.assertEqual(result["grand_total_hours"], 3.0)
        self.assertEqual(result["data"][0]["total_events"], 2)

    @patch("apps.maintenance.services.maintenance_service._post")
    def test_oee_recalculates_total_after_bu_filter(self, post):
        post.return_value = {
            "data": {
                "details": [
                    {
                        "workcenter": "HM Ensamble Final 2",
                        "workcenter_group": "Heater Module",
                        "good_qty": 90,
                        "scrap_qty": 10,
                        "total_qty": 100,
                        "operating_hours": 8,
                        "plan_hours": 10,
                        "ideal_hours_total": 6,
                    },
                    {
                        "workcenter": "HM Weld",
                        "workcenter_group": "Heater Module",
                        "good_qty": 1000,
                        "scrap_qty": 0,
                        "total_qty": 1000,
                        "operating_hours": 20,
                        "plan_hours": 20,
                        "ideal_hours_total": 20,
                    },
                ]
            }
        }

        result = MaintenanceService.get_oee_live_scoped(self.ctx)

        self.assertEqual(result["good_qty"], 90)
        self.assertEqual(result["total_qty"], 100)
        self.assertEqual(result["availability_pct"], 80.0)
        self.assertEqual(result["performance_pct"], 75.0)
        self.assertEqual(result["quality_pct"], 90.0)
        self.assertEqual(result["oee_pct"], 54.0)
        self.assertEqual(len(result["by_bu"]), 1)
        self.assertEqual(result["by_bu"][0]["bu"], "VOLVO")
        self.assertEqual(result["by_bu"][0]["oee_pct"], 54.0)
        self.assertEqual(result["by_bu"][0]["ideal_hours_total"], 6)
        post.assert_called_once()

    @patch("apps.maintenance.services.maintenance_service._post")
    def test_kpi_aggregation_uses_only_allowed_bu(self, post):
        post.return_value = {
            "data": {"operating_hours": 28, "unplanned_failures": 7},
            "unplanned_by_workcenter": [
                {"workcenter": "HM Ensamble Final 2", "workcenter_group": "Heater Module", "equipment_id": None, "unplanned_failures": 2},
                {"workcenter": "HM Weld", "workcenter_group": "Heater Module", "equipment_id": None, "unplanned_failures": 4},
                {"workcenter": None, "workcenter_group": None, "equipment_id": None, "unplanned_failures": 1},
            ],
            "by_workcenter": [
                {
                    "workcenter": "HM Ensamble Final 2",
                    "workcenter_group": "Heater Module",
                    "operating_hours": 8,
                    "downtime_hours": 2,
                    "down_hours": 2,
                    "setup_hours": 0,
                    "idle_hours": 0,
                    "total_failures": 1,
                },
                {
                    "workcenter": "HM Weld",
                    "workcenter_group": "Heater Module",
                    "operating_hours": 20,
                    "downtime_hours": 5,
                    "down_hours": 5,
                    "setup_hours": 0,
                    "idle_hours": 0,
                    "total_failures": 2,
                },
            ]
        }

        result = MaintenanceService.get_kpis(self.ctx)["data"]

        self.assertEqual(result["operating_hours"], 8.0)
        self.assertEqual(result["downtime_hours"], 2.0)
        self.assertEqual(result["total_failures"], 2)
        self.assertEqual(result["down_events"], 1)
        self.assertEqual(result["mttr_hours"], 2.0)
        self.assertEqual(result["mtbf_operating_hours"], 8.0)
        self.assertEqual(result["mtbf_hours"], 4.0)
        self.assertEqual(result["mtbf_scope"], "selected_bu")
        self.assertEqual(result["mtbf_by_bu"], [{"bu": "VOLVO", "operating_hours": 8.0, "total_failures": 2, "mtbf_hours": 4.0}])
        row = result["metrics_by_bu"][0]
        self.assertEqual(row["bu"], "VOLVO")
        self.assertEqual(row["planned_hours"], 10)
        self.assertEqual(row["failure_hours"], 2)
        self.assertEqual(row["down_events"], 1)
        self.assertEqual(row["total_failures"], 2)
        self.assertEqual(row["mttr_hours"], 2)
        self.assertEqual(row["mtbf_hours"], 4)
        post.assert_called_once()
        self.assertEqual(result["availability_pct"], 80.0)

    @patch("apps.maintenance.services.maintenance_service._post")
    def test_kpis_global_retains_unassigned_requests(self, post):
        post.return_value = {
            "data": {"operating_hours": 28, "unplanned_failures": 7},
            "by_workcenter": [
                {"workcenter": "HM Ensamble Final 2", "workcenter_group": "Heater Module",
                 "operating_hours": 8, "downtime_hours": 2, "down_hours": 2,
                 "setup_hours": 0, "idle_hours": 0, "total_failures": 1},
            ],
            "unplanned_by_workcenter": [
                {"workcenter": "HM Ensamble Final 2", "workcenter_group": "Heater Module", "equipment_id": None, "unplanned_failures": 2},
                {"workcenter": None, "workcenter_group": None, "equipment_id": None, "unplanned_failures": 5},
            ],
        }
        result = MaintenanceService.get_kpis(self.ctx, global_mtbf=True)["data"]
        self.assertEqual(result["total_failures"], 7)
        self.assertEqual(result["mtbf_operating_hours"], 28.0)
        self.assertEqual(result["mtbf_hours"], 4.0)
        self.assertEqual(result["mtbf_scope"], "plant")

    @patch("apps.maintenance.services.maintenance_service._post")
    def test_kpis_zero_unplanned_requests_returns_no_mtbf(self, post):
        post.return_value = {
            "data": {"operating_hours": 100, "unplanned_failures": 0},
            "by_workcenter": [],
            "unplanned_by_workcenter": [],
        }

        result = MaintenanceService.get_kpis(self.ctx)["data"]

        self.assertEqual(result["total_failures"], 0)
        self.assertIsNone(result["mtbf_hours"])

    @patch("apps.maintenance.services.maintenance_service._post")
    def test_kpis_requires_updated_proxy(self, post):
        post.return_value = {"data": {"operating_hours": 100}, "by_workcenter": []}

        with self.assertRaisesRegex(RuntimeError, "plex-proxyO"):
            MaintenanceService.get_kpis(self.ctx)


class EatonClassificationTests(SimpleTestCase):
    def test_manual_equipment_ids_override_missing_or_wrong_workcenter(self):
        from apps.maintenance.services.maintenance_classification import resolve_maintenance_bu
        ids = (339, 341, 342, 348, 349, 350, 351, 352, 354, 355, 356,
               357, 367, 370, 373, 374, 375)
        for number in ids:
            with self.subTest(number=number):
                equipment = f"THM2-{number}"
                self.assertEqual(resolve_maintenance_bu(None, None, equipment), "EATON")
                self.assertEqual(resolve_maintenance_bu("Speed", "Speed - Final Test 3", equipment), "EATON")

    def test_workcenter_aliases_and_other_speed(self):
        from apps.maintenance.services.maintenance_classification import resolve_maintenance_bu
        for wc in ("Speed - 12 Level Winder", "Arburg Rotary # 5", "Speed - Final Test",
                   "Velocidad - Bobinadora de 12 Niveles", "Velocidad - Moldeadora - Arburg R5",
                   "Velocidad - Prueba Final"):
            with self.subTest(wc=wc):
                self.assertEqual(resolve_maintenance_bu("Speed", wc), "EATON")
        self.assertEqual(resolve_maintenance_bu("Speed", "Speed - Final Test 3", "THM2-325"), "JOHN_DEERE")
        self.assertEqual(resolve_maintenance_bu("Speed - WSS/JET/BA", "Speed - TH Final"), "SPEED")

    def test_work_requests_are_exclusive(self):
        from apps.maintenance.services.work_requests_service import _matches_bu
        row = {"workcenter_group": "Speed", "workcenter": "Speed - Final Test 3", "equipment_id": "THM2-375"}
        self.assertTrue(_matches_bu(row, "EATON"))
        self.assertFalse(_matches_bu(row, "JOHN_DEERE"))


class EatonMTBFTests(SimpleTestCase):
    @patch("apps.maintenance.services.maintenance_service._post")
    def test_equipment_priority_preserves_plant_totals(self, post):
        from datetime import date
        cache.clear()
        ctx = FilterContext(start_date=date(2026, 10, 1), end_date=date(2026, 10, 2),
                            bu=("EATON", "JOHN_DEERE"))
        post.return_value = {
            "data": {"operating_hours": 100, "unplanned_failures": 5},
            "by_workcenter": [
                {"workcenter": "Speed - Final Test", "workcenter_group": "Speed", "operating_hours": 40},
                {"workcenter": "Speed - Final Test 3", "workcenter_group": "Speed", "operating_hours": 60},
            ],
            "unplanned_by_workcenter": [
                {"workcenter": "Speed - Final Test 3", "workcenter_group": "Speed",
                 "equipment_id": "THM2-375", "unplanned_failures": 2},
                {"workcenter": None, "workcenter_group": None,
                 "equipment_id": "THM2-339", "unplanned_failures": 1},
                {"workcenter": "Speed - Final Test 3", "workcenter_group": "Speed",
                 "equipment_id": "THM2-325", "unplanned_failures": 1},
                {"workcenter": None, "workcenter_group": None,
                 "equipment_id": None, "unplanned_failures": 1},
            ],
        }
        data = MaintenanceService.get_kpis(ctx, global_mtbf=True)["data"]
        self.assertEqual(data["total_failures"], 5)
        self.assertEqual(data["mtbf_hours"], 20)
        by_bu = {row["bu"]: row for row in data["mtbf_by_bu"]}
        self.assertEqual(by_bu["EATON"]["total_failures"], 3)
        self.assertEqual(by_bu["EATON"]["operating_hours"], 40)
        self.assertEqual(by_bu["EATON"]["mtbf_hours"], 13.33)
        self.assertEqual(by_bu["JOHN_DEERE"]["total_failures"], 1)
        self.assertEqual(by_bu["JOHN_DEERE"]["operating_hours"], 60)

    @patch("apps.maintenance.services.maintenance_service._post")
    def test_old_proxy_breakdown_is_rejected(self, post):
        from datetime import date
        cache.clear()
        ctx = FilterContext(start_date=date(2026, 10, 1), end_date=date(2026, 10, 2), bu=("EATON",))
        post.return_value = {
            "data": {"operating_hours": 40, "unplanned_failures": 1},
            "by_workcenter": [],
            "unplanned_by_workcenter": [{"workcenter": "Speed - Final Test", "unplanned_failures": 1}],
        }
        with self.assertRaisesRegex(RuntimeError, "plex-proxyO"):
            MaintenanceService.get_kpis(ctx)


class MaintenanceWorkcenterScopeTests(SimpleTestCase):
    def test_eaton_alias_and_manual_equipment_assignment(self):
        from apps.maintenance.services.maintenance_classification import matches_maintenance_workcenter
        selected = ("Velocidad - Moldeadora - Arburg R5",)
        self.assertTrue(matches_maintenance_workcenter({"workcenter": "Arburg Rotary # 5"}, selected))
        self.assertTrue(matches_maintenance_workcenter({"equipment_id": "THM2-375", "workcenter": "Speed - Final Test 3"}, selected))
        self.assertFalse(matches_maintenance_workcenter({"equipment_id": "THM2-325", "workcenter": "Speed - Final Test 3"}, selected))

    @patch("apps.maintenance.services.maintenance_service._post")
    def test_kpis_workcenter_selection_does_not_use_plant_total(self, post):
        from datetime import date
        cache.clear()
        ctx = FilterContext(start_date=date(2026, 10, 1), end_date=date(2026, 10, 2),
                            bu=("EATON", "JOHN_DEERE"), workcenter=("Velocidad - Prueba Final",))
        post.return_value = {
            "data": {"operating_hours": 100, "unplanned_failures": 2},
            "by_workcenter": [
                {"workcenter": "Speed - Final Test", "workcenter_group": "Speed", "operating_hours": 40},
                {"workcenter": "Speed - Final Test 3", "workcenter_group": "Speed", "operating_hours": 60},
            ],
            "unplanned_by_workcenter": [
                {"workcenter": "Speed - Final Test", "workcenter_group": "Speed", "equipment_id": "THM2-348", "unplanned_failures": 1},
                {"workcenter": "Speed - Final Test 3", "workcenter_group": "Speed", "equipment_id": "THM2-325", "unplanned_failures": 1},
            ],
        }
        result = MaintenanceService.get_kpis(ctx, global_mtbf=True)["data"]
        self.assertEqual(result["operating_hours"], 40)
        self.assertEqual(result["total_failures"], 1)
        self.assertEqual(result["mtbf_hours"], 40)
        self.assertEqual(result["mtbf_scope"], "selected_bu")
