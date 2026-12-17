"""Validate the public Pack & Ship BU filter without loading Django or CCS."""
import ast
from pathlib import Path
import unittest


class QueryParams:
    def __init__(self, values):
        self.values = values

    def getlist(self, name):
        return self.values if name == "bu_id" else []


class PackShipBuFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).parent / "views" / "ccs_views.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                  and node.name == "_pack_ship_bu_ids")
        ns = {}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), ns)
        cls.parse = staticmethod(ns["_pack_ship_bu_ids"])

    def test_all_clients_when_unselected(self):
        self.assertIsNone(self.parse(QueryParams([])))

    def test_multiple_ids_deduplicated_and_sorted(self):
        self.assertEqual(self.parse(QueryParams(["10", "3", "10"])), "3,10")

    def test_rejects_invalid_ids(self):
        for values in (["not-an-id"], ["-1"], ["0"], ["3", "x"], ["1"] * 31):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.parse(QueryParams(values))


if __name__ == "__main__":
    unittest.main()
