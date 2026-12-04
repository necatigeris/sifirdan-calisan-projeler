"""Gerçek sunucuyu rastgele bir portta açıp HTTP ile test eder."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from app import make_server


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = make_server(Path(self.tmp.name) / "t.sqlite3", port=0)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def req(self, method, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        h = {"Content-Type": "application/json"} if data is not None else {}
        h.update(headers or {})
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(r) as resp:
                text = resp.read().decode()
                return resp.status, (json.loads(text) if text else None)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode())

    def add(self, title):
        return self.req("POST", "/api/tasks", {"title": title})

    # 1-2: temel akış
    def test_01_health(self):
        self.assertEqual(self.req("GET", "/api/health"), (200, {"healthy": True, "version": "1.0.0"}))

    def test_02_create_returns_201(self):
        status, task = self.add("Süt al")
        self.assertEqual(status, 201)
        self.assertEqual((task["id"], task["title"], task["done"]), (1, "Süt al", False))

    def test_03_list_and_get(self):
        self.add("A"); self.add("B")
        status, tasks = self.req("GET", "/api/tasks")
        self.assertEqual((status, [t["title"] for t in tasks]), (200, ["A", "B"]))
        self.assertEqual(self.req("GET", "/api/tasks/2")[1]["title"], "B")

    def test_04_patch_done(self):
        self.add("A")
        status, task = self.req("PATCH", "/api/tasks/1", {"done": True})
        self.assertEqual((status, task["done"]), (200, True))

    def test_05_delete_then_404(self):
        self.add("A")
        self.assertEqual(self.req("DELETE", "/api/tasks/1")[0], 204)
        self.assertEqual(self.req("GET", "/api/tasks/1"), (404, {"error": "task not found"}))

    # 6-9: 400 ile 404 farkı
    def test_06_empty_title_400(self):
        self.assertEqual(self.add("   "), (400, {"error": "title must be a non-empty string"}))

    def test_07_invalid_json_400(self):
        self.assertEqual(self.req("POST", "/api/tasks", raw=b"{bozuk"), (400, {"error": "invalid JSON"}))

    def test_08_wrong_type_400(self):
        self.add("A")
        self.assertEqual(self.req("PATCH", "/api/tasks/1", {"done": "evet"}),
                         (400, {"error": "done must be true or false"}))

    def test_09_unknown_id_404(self):
        self.assertEqual(self.req("PATCH", "/api/tasks/42", {"done": True})[0], 404)
        self.assertEqual(self.req("DELETE", "/api/tasks/42")[0], 404)

    # 10-11: güvenlik
    def test_10_sql_injection_is_just_text(self):
        self.add("Süt al"); self.add("Fatura öde")
        q = urllib.parse.quote("' OR 1=1 --")
        status, tasks = self.req("GET", "/api/tasks?q=" + q)
        self.assertEqual((status, tasks), (200, []))          # hiçbir görev sızmaz
        status, task = self.add("'); DROP TABLE tasks; --")
        self.assertEqual(status, 201)                          # metin olarak kaydedilir
        self.assertEqual(len(self.req("GET", "/api/tasks")[1]), 3)  # tablo yerinde

    def test_11_body_too_large_413(self):
        self.assertEqual(self.req("POST", "/api/tasks", raw=b"{" + b" " * 20_000 + b"}")[0], 413)

    # 12: aynı istek iki kez
    def test_12_same_request_twice(self):
        key = {"Idempotency-Key": "abc-123"}
        s1, t1 = self.req("POST", "/api/tasks", {"title": "Kira öde"}, key)
        s2, t2 = self.req("POST", "/api/tasks", {"title": "Kira öde"}, key)
        self.assertEqual((s1, s2), (201, 200))
        self.assertEqual(t1["id"], t2["id"])
        self.assertEqual(len(self.req("GET", "/api/tasks")[1]), 1)

    def test_13_search(self):
        self.add("Süt al"); self.add("Fatura öde"); self.add("Süt fiyatına bak")
        titles = [t["title"] for t in self.req("GET", "/api/tasks?q=S%C3%BCt")[1]]
        self.assertEqual(titles, ["Süt al", "Süt fiyatına bak"])


if __name__ == "__main__":
    unittest.main()
