from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock


class TestKbHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        path = Path(__file__).resolve().parents[1] / "kb/site/server.py"
        spec = importlib.util.spec_from_file_location("kb_http_test_server", path)
        cls.server = importlib.util.module_from_spec(spec)
        retriever = mock.MagicMock()
        retriever.Retriever.return_value = None
        with mock.patch.dict(sys.modules, {"retriever": retriever}):
            spec.loader.exec_module(cls.server)
        cls.client = cls.server.app.test_client()

    def test_public_static_assets_remain_available(self) -> None:
        for path in ("/", "/index.html", "/app.js", "/tokens.css", "/data/mas_snapshot.json"):
            with self.subTest(path=path):
                response = self.client.get(path)
                try:
                    self.assertEqual(response.status_code, 200)
                    self.assertTrue(response.data)
                finally:
                    response.close()

    def test_source_configuration_and_traversal_are_not_served(self) -> None:
        for path in (
            "/server.py", "/requirements.txt", "/deploy_status.json", "/.env",
            "/deploy/docker-compose.yml", "/deploy/entrypoint.sh", "/data/secret.txt",
            "/../_rag/chunks.jsonl", "/data/../server.py", "/%2e%2e/_rag/chunks.jsonl",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                try:
                    self.assertEqual(response.status_code, 404)
                finally:
                    response.close()

    def test_health_reports_unavailable_retriever_honestly(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertIs(response.get_json()["retriever"], False)


if __name__ == "__main__":
    unittest.main()
