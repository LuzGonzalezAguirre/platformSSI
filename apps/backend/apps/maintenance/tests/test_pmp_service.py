"""Regression tests for PMP cancellation handling and shared Eaton classification."""

from datetime import date
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from apps.maintenance.services.pmp_service import PmpService, normalize_status


class PmpCalendarTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @patch(
        "apps.maintenance.services.pmp_service.timezone.localdate",
        return_value=date(2026, 7, 5),
    )
    @patch(
        "apps.maintenance.services.pmp_service.date_chunks",
        return_value=[(date(2026, 1, 1), date(2026, 12, 31))],
    )
    @patch("apps.maintenance.services.pmp_service.requests.post")
    def test_cancelled_wr_are_absent_from_calendar_and_all_counts(
        self, post, _chunks, _today
    ):
        post.return_value.json.return_value = {
            "data": [
                {
                    "work_request_no": "E-C",
                    "due_date": "2026-07-02",
                    "status": "Cancelled",
                    "workcenter_group": "Speed",
                    "workcenter": "Speed - Final Test 3",
                    "equipment_id": "THM2-375",
                },
                {
                    "work_request_no": "E-1",
                    "due_date": "2026-07-02",
                    "status": "Complete",
                    "workcenter_group": "Speed",
                    "workcenter": "Speed - Final Test 3",
                    "equipment_id": "THM2-375",
                },
                {
                    "work_request_no": "E-2",
                    "due_date": "2026-07-03",
                    "status": "Hold",
                    "workcenter_group": "Speed",
                    "workcenter": "Arburg Rotary # 5",
                    "equipment_id": None,
                },
                {
                    "work_request_no": "J-1",
                    "due_date": "2026-07-02",
                    "status": "Open",
                    "workcenter_group": "Speed",
                    "workcenter": "Speed - Final Test 3",
                    "equipment_id": "THM2-325",
                },
                {
                    "work_request_no": "V-C",
                    "due_date": "2026-07-03",
                    "status": "Canceled",
                    "workcenter_group": "Heater Module",
                    "workcenter": "HM Ensamble Final 2",
                },
                {
                    "work_request_no": "V-1",
                    "due_date": "2026-08-01",
                    "status": "Complete",
                    "workcenter_group": "Heater Module",
                    "workcenter": "HM Ensamble Final 2",
                },
            ]
        }

        july = PmpService.get_calendar(2026, 7)
        self.assertEqual(
            {row["work_request_no"] for row in july["events"]},
            {"E-1", "E-2", "J-1"},
        )
        self.assertEqual(july["kpis"]["total_year"], 4)
        self.assertEqual(july["kpis"]["total_month"], 3)
        self.assertEqual(july["kpis"]["completed_month"], 1)
        self.assertEqual(july["kpis"]["pending_month"], 2)
        self.assertEqual(
            [(day["date"], day["count"]) for day in july["days"]],
            [("2026-07-02", 2), ("2026-07-03", 1)],
        )
        self.assertEqual(
            {item["bu"]: item["count"] for item in july["kpis"]["by_bu_month"]},
            {"EATON": 2, "JOHN_DEERE": 1},
        )
        self.assertEqual(
            {item["bu"]: item["count"] for item in july["kpis"]["by_bu_year"]},
            {"EATON": 2, "JOHN_DEERE": 1, "VOLVO": 1},
        )

        stats = july["kpis"]["year_stats"]
        self.assertEqual(stats["all"]["total"], 4)
        self.assertEqual(stats["all"]["active"], 4)
        self.assertEqual(stats["all"]["cancelled"], 0)
        self.assertEqual(stats["all"]["complete"], 2)
        self.assertEqual(stats["eaton"]["total"], 2)
        self.assertEqual(stats["john_deere"]["total"], 1)
        self.assertEqual(july["kpis"]["by_month"][6]["count"], 3)
        self.assertEqual(july["kpis"]["by_month"][7]["count"], 1)

        august = PmpService.get_calendar(2026, 8)
        self.assertEqual(
            [row["work_request_no"] for row in august["events"]], ["V-1"]
        )
        post.assert_called_once()

    def test_cancelled_status_spellings(self):
        for value in ("Cancelled", "CANCELLED", "Canceled", "Cancelado"):
            with self.subTest(value=value):
                self.assertEqual(normalize_status(value), "cancelled")
