"""Görev listesi REST API'si: sadece Python standart kütüphanesi + SQLite.

Çalıştırma:  python3 app.py            -> http://127.0.0.1:8080/
Testler:     python3 -m unittest -v
"""
import json
import re
import sqlite3
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

MAX_BODY = 10_000          # 10 KB üstü istek reddedilir
MAX_TITLE = 200            # başlık en fazla 200 karakter
TASK_PATH = re.compile(r"^/api/tasks/(\d+)$")


class Store:
    """Veritabanı katmanı: her sorgu parametreli, string birleştirme yok."""

    def __init__(self, db_path):
        self.db_path = str(db_path)
        self.lock = threading.Lock()
        with self._conn() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tasks(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                request_id TEXT UNIQUE)""")

    def _conn(self):
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _row(r):
        return {"id": r["id"], "title": r["title"],
                "done": bool(r["done"]), "created_at": r["created_at"]}

    def list(self, q=None):
        with self._conn() as db:
            if q:
                rows = db.execute(
                    "SELECT * FROM tasks WHERE title LIKE ? ORDER BY id",
                    (f"%{q}%",)).fetchall()
            else:
                rows = db.execute("SELECT * FROM tasks ORDER BY id").fetchall()
        return [self._row(r) for r in rows]

    def get(self, task_id):
        with self._conn() as db:
            r = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return self._row(r) if r else None

    def create(self, title, request_id=None):
        """(görev, yeni_mi) döner. Aynı request_id ikinci kez gelirse yeni kayıt açılmaz."""
        with self.lock, self._conn() as db:
            if request_id:
                r = db.execute("SELECT * FROM tasks WHERE request_id=?",
                               (request_id,)).fetchone()
                if r:
                    return self._row(r), False
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            cur = db.execute(
                "INSERT INTO tasks(title, done, created_at, request_id) VALUES(?,?,?,?)",
                (title, 0, now, request_id))
            r = db.execute("SELECT * FROM tasks WHERE id=?", (cur.lastrowid,)).fetchone()
        return self._row(r), True

    def update(self, task_id, fields):
        sets, vals = [], []
        if "title" in fields:
            sets.append("title=?"); vals.append(fields["title"])
        if "done" in fields:
            sets.append("done=?"); vals.append(1 if fields["done"] else 0)
        with self.lock, self._conn() as db:
            cur = db.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id=?",
                             (*vals, task_id))
            if cur.rowcount == 0:
                return None
        return self.get(task_id)

    def delete(self, task_id):
        with self.lock, self._conn() as db:
            return db.execute("DELETE FROM tasks WHERE id=?", (task_id,)).rowcount > 0


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def check_title(value):
    if not isinstance(value, str) or not value.strip():
        raise ApiError(400, "title must be a non-empty string")
    if len(value) > MAX_TITLE:
        raise ApiError(400, f"title must be at most {MAX_TITLE} characters")
    return value.strip()


def validate_create(data):
    return check_title(data.get("title"))


def validate_update(data):
    fields = {}
    if "title" in data:
        fields["title"] = check_title(data["title"])
    if "done" in data:
        if not isinstance(data["done"], bool):
            raise ApiError(400, "done must be true or false")
        fields["done"] = data["done"]
    if not fields:
        raise ApiError(400, "nothing to update: send title or done")
    return fields


PAGE = Path(__file__).with_name("panel.html")


class Handler(BaseHTTPRequestHandler):
    server_version = "GorevAPI/1.0"

    def log_message(self, fmt, *args):  # testlerde terminal temiz kalsın
        if getattr(self.server, "verbose", False):
            sys.stderr.write("%s %s\n" % (self.command, self.path))

    # ---- yardımcılar -------------------------------------------------
    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        if "application/json" not in self.headers.get("Content-Type", ""):
            raise ApiError(415, "Content-Type must be application/json")
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise ApiError(413, "body too large")
        try:
            data = json.loads(self.rfile.read(length) or b"null")
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ApiError(400, "invalid JSON")
        if not isinstance(data, dict):
            raise ApiError(400, "JSON object expected")
        return data

    def route(self):
        path, _, query = self.path.partition("?")
        m = TASK_PATH.match(path)
        return path, query, (int(m.group(1)) if m else None)

    def handle_api(self, method):
        try:
            getattr(self, "api_" + method)()
        except ApiError as e:
            self.send_json(e.status, {"error": e.message})
        except Exception as e:  # beklenmeyen hata: ayrıntı sızdırma
            sys.stderr.write(f"HATA: {e!r}\n")
            self.send_json(500, {"error": "internal error"})

    # ---- uç noktalar -------------------------------------------------
    def api_get(self):
        store = self.server.store
        path, query, task_id = self.route()
        if path == "/":
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/health":
            self.send_json(200, {"healthy": True, "version": "1.0.0"})
        elif path == "/api/tasks":
            q = parse_qs(query).get("q", [None])[0]
            self.send_json(200, store.list(q))
        elif task_id is not None:
            task = store.get(task_id)
            if not task:
                raise ApiError(404, "task not found")
            self.send_json(200, task)
        else:
            raise ApiError(404, "not found")

    def api_post(self):
        path, _, _ = self.route()
        if path != "/api/tasks":
            raise ApiError(404, "not found")
        title = validate_create(self.read_json())
        request_id = self.headers.get("Idempotency-Key")
        task, created = self.server.store.create(title, request_id)
        self.send_json(201 if created else 200, task)

    def api_patch(self):
        _, _, task_id = self.route()
        if task_id is None:
            raise ApiError(404, "not found")
        fields = validate_update(self.read_json())
        task = self.server.store.update(task_id, fields)
        if not task:
            raise ApiError(404, "task not found")
        self.send_json(200, task)

    def api_delete(self):
        _, _, task_id = self.route()
        if task_id is None or not self.server.store.delete(task_id):
            raise ApiError(404, "task not found")
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):    self.handle_api("get")
    def do_POST(self):   self.handle_api("post")
    def do_PATCH(self):  self.handle_api("patch")
    def do_DELETE(self): self.handle_api("delete")


def make_server(db_path, port=8080, verbose=False):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.store = Store(db_path)
    server.verbose = verbose
    return server


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    srv = make_server(Path(__file__).with_name("tasks.sqlite3"), port, verbose=True)
    print(f"API hazır: http://127.0.0.1:{srv.server_port}/", flush=True)
    srv.serve_forever()
