"""Guard Pack & Ship report SQL without requiring CCS, ODBC or FastAPI runtime."""
import ast
from datetime import date, timedelta
from pathlib import Path
import unittest


class FakeHTTPException(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class PackShipBuReportingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (Path(__file__).parents[1] / "main.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        names = {
            "_pas_dates", "_pas_bu_filter", "pas_pallets", "pas_pieces",
            "pas_incidents", "pas_kpis", "pas_closed_pallets",
            "pas_trends", "pas_pallet_pieces", "pas_find_piece", "pas_blocked",
        }
        functions = []
        constants = []
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in names:
                node.decorator_list = []
                functions.append(node)
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "_PAS_CONTAINER_BU_APPLY"
                for target in node.targets
            ):
                constants.append(node)
        cls.calls = []

        def fake_fetch(sql, params):
            cls.calls.append((sql, params))
            return {"data": []}

        cls.api = {
            "Query": lambda default, **kwargs: default,
            "HTTPException": FakeHTTPException,
            "_pas_date": date, "_pas_timedelta": timedelta,
            "_pas_fetch": fake_fetch,
        }
        exec(
            compile(ast.Module(body=constants + functions, type_ignores=[]), "pas-endpoints", "exec"),
            cls.api,
        )

    def setUp(self):
        self.calls.clear()

    def query(self, name, *args):
        self.api[name](*args)
        self.assertEqual(len(self.calls), 1)
        sql, params = self.calls[0]
        self.assertEqual(sql.count("?"), len(params), name)
        return sql, params

    def test_multiclient_filters_reach_all_report_cohorts(self):
        start, end = date(2026, 12, 1), date(2026, 12, 17)
        for name in ("pas_pallets", "pas_pieces", "pas_incidents", "pas_closed_pallets"):
            with self.subTest(endpoint=name):
                sql, params = self.query(name, start, end, 50, "3,10")
                self.assertIn(" IN (?, ?)", sql)
                self.assertEqual(params[-4:], (3, 10, 0, 50))
                self.calls.clear()
        for name in ("pas_kpis", "pas_trends"):
            with self.subTest(endpoint=name):
                sql, params = self.query(name, start, end, "3,10")
                self.assertIn(" IN (?, ?)", sql)
                self.assertTrue(params[-2:] == (3, 10))
                self.calls.clear()

    def test_no_filter_preserves_all_client_aggregation(self):
        start, end = date(2026, 12, 1), date(2026, 12, 17)
        sql, params = self.query("pas_kpis", start, end)
        self.assertNotIn(" IN (?, ?)", sql)
        self.assertEqual(len(params), 8)

    def test_uses_verified_qwall_bu_for_scanned_pieces(self):
        start, end = date(2026, 12, 1), date(2026, 12, 17)
        sql, _ = self.query("pas_pieces", start, end, 25, "3")
        self.assertIn("COALESCE(i.bu_id, pn.bu_id)", sql)
        self.calls.clear()
        sql, _ = self.query("pas_pallet_pieces", 123, 25)
        self.assertIn("COALESCE(i.bu_id, pn.bu_id) AS bu_id", sql)

    def test_pallet_client_falls_back_to_configuration_for_empty_pallets(self):
        start, end = date(2026, 12, 1), date(2026, 12, 17)
        sql, _ = self.query("pas_pallets", start, end, 25, "10")
        self.assertIn("OUTER APPLY", sql)
        self.assertIn("COALESCE(scanned_bu.bu_id, pn.bu_id)", sql)

    def test_current_blocks_and_global_serial_search_remain_client_scoped(self):
        sql, params = self.query("pas_blocked", 200, "3,10")
        self.assertIn("r.status='BLOCKED'", sql)
        self.assertEqual(params[-4:], (3, 10, 0, 200))
        self.calls.clear()
        sql, params = self.query("pas_find_piece", "SERIAL1", "3,10")
        self.assertIn("(q.frameSN = ? OR q.fpcaSN = ?)", sql)
        self.assertEqual(params, ("SERIAL1", "SERIAL1", 3, 10, 0, 100))

    def test_export_pages_have_stable_order_and_offset(self):
        start, end = date(2026, 12, 1), date(2026, 12, 17)
        sql, params = self.query("pas_pieces", start, end, 2000, "3", 2000)
        self.assertIn("ORDER BY p.scanned_at DESC, p.container_piece_id DESC", sql)
        self.assertIn("OFFSET ? ROWS FETCH NEXT ? ROWS ONLY", sql)
        self.assertEqual(params[-3:], (3, 2000, 2000))

    def test_rejects_invalid_business_units(self):
        for raw in ("-1", "abc", "3,0", "3; DROP TABLE x", ",".join(["3"] * 31)):
            with self.subTest(raw=raw), self.assertRaises(FakeHTTPException):
                self.api["_pas_bu_filter"](raw, "pn.bu_id")


if __name__ == "__main__":
    unittest.main()
