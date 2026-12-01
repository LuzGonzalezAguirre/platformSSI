"""Exercise the HTTP boundary using temporary directories only."""
import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

class GatewaySecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.design = Path(self.temp.name) / "design"
        self.images = Path(self.temp.name) / "images"
        self.design.mkdir()
        self.images.mkdir()
        self.token = "a" * 64
        self.env = patch.dict(os.environ, {"TOOLING_PROXY_TOKEN":self.token,"TOOLING_DESIGN_ROOT":str(self.design),"TOOLING_IMAGE_ROOT":str(self.images)})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.module = importlib.reload(sys.modules["main"]) if "main" in sys.modules else importlib.import_module("main")
        self.client = TestClient(self.module.app)
        self.addCleanup(self.client.close)
        self.headers = {"Authorization":"Bearer " + self.token}
        self.operation = {"root":str(self.design),"relative":"fixture/rev1","operation":"b"*32}

    def test_all_operations_require_token(self):
        for method, route in (("GET","/health"),("GET","/storage/diagnostics"),("GET","/storage/network-diagnostics"),("GET","/storage/file"),("PUT","/storage/file"),("POST","/storage/revisions/begin"),("POST","/storage/revisions/finish"),("POST","/storage/revisions/abort")):
            for headers in ({}, {"Authorization":"Bearer wrong"}):
                with self.subTest(route=route,method=method,headers=headers):
                    self.assertEqual(self.client.request(method,route,headers=headers).status_code,401)

    def test_root_and_traversal_rejected(self):
        for root, relative in ((str(self.images),"fixture/rev1/file.STL"),(str(self.design),"../images/test.txt")):
            params={"root":root,"relative":relative,"kind":"design"}
            self.assertEqual(self.client.get("/storage/file",params=params,headers=self.headers).status_code,400)

    def test_finished_revision_cannot_be_modified_or_aborted(self):
        self.assertEqual(self.client.post("/storage/revisions/begin",json=self.operation,headers=self.headers).status_code,200)
        params={"root":str(self.design),"kind":"design","relative":"fixture/rev1/file.STL","operation":self.operation["operation"]}
        self.assertEqual(self.client.put("/storage/file",params=params,content=b"original",headers=self.headers).status_code,200)
        self.assertEqual(self.client.post("/storage/revisions/finish",json=self.operation,headers=self.headers).status_code,200)
        self.assertNotEqual(self.client.put("/storage/file",params=params,content=b"new",headers=self.headers).status_code,200)
        self.assertNotEqual(self.client.post("/storage/revisions/abort",json=self.operation,headers=self.headers).status_code,200)
        response=self.client.get("/storage/file",params=params,headers=self.headers)
        self.assertEqual(response.content,b"original")

if __name__ == "__main__":
    unittest.main()
