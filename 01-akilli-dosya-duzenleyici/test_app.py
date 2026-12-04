#!/usr/bin/env python3
"""Automated tests for the user-owned local demo workspace. No external folders touched."""
import contextlib, hashlib, json, os, shutil, sqlite3, tempfile, threading
import unittest, urllib.request, urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from app import Organizer, Handler, digest, category
class OrganizerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="mgai_file_")
        self.dir=Path(self.tmp.name);self.a=Organizer(self.dir)
    def tearDown(self):self.tmp.cleanup()
    def test_01_seed_creates_7_real_files(self):
        report=self.a.seed();self.assertEqual(report["created"],7)
        self.assertEqual(self.a.preview()["count"],7)
        self.assertEqual(self.a.seed()["created"],0)
    def test_02_dry_run_has_zero_side_effects(self):
        self.a.seed();before={x.name:digest(x) for x in self.a.inbox.iterdir()}
        for _ in range(3):
            state=self.a.preview()
            self.assertEqual(state["mode"],"dry_run")
            self.assertEqual(state["count"],len(before))
        self.assertEqual(before,{x.name:digest(x) for x in self.a.inbox.iterdir()})
        self.assertEqual(len(self.a.journal()),0)
    def test_03_requires_explicit_confirmation(self):
        self.a.seed()
        with self.assertRaises(ValueError):self.a.apply()
        self.assertEqual(self.a.preview()["count"],7)
    def test_04_apply_preserves_hashes(self):
        self.a.seed();before=self.a.preview()["files"]
        r=self.a.apply(confirmed=True)
        self.assertEqual(r["moved"],7);self.assertEqual(self.a.preview()["count"],0)
        self.assertEqual(self.a.state()["organized"],7)
        for f in before:
            target=self.a.outbox/f["category"]/f["filename"]
            self.assertTrue(target.exists());self.assertEqual(digest(target),f["sha256"])
    def test_05_undo_restores_original_files_and_hash(self):
        self.a.seed();before={x["filename"]:x["sha256"] for x in self.a.preview()["files"]}
        run=self.a.apply(confirmed=True)
        result=self.a.undo(run["run_id"])
        self.assertEqual(result["restored"],7);self.assertEqual(self.a.preview()["count"],7)
        after={x["filename"]:x["sha256"] for x in self.a.preview()["files"]}
        self.assertEqual(before,after)
    def test_06_no_overwrite_on_name_collision(self):
        (self.a.outbox/"Kodlar").mkdir()
        existing=self.a.outbox/"Kodlar"/"app.py";existing.write_text("old file")
        p=self.a.inbox/"app.py";p.write_text("new file")
        r=self.a.apply(confirmed=True)
        self.assertEqual(r["moved"],1)
        self.assertEqual(existing.read_text(),"old file")
        self.assertEqual((self.a.outbox/"Kodlar"/"app-2.py").read_text(),"new file")
    def test_07_symlink_skipped(self):
        other=self.dir/"private.txt";other.write_text("SECRET")
        try:
            (self.a.inbox/"linked.txt").symlink_to(other)
        except OSError as exc:
            if os.name=="nt" and getattr(exc,"winerror",None)==1314:
                self.skipTest("Windows symlink privilege is not enabled")
            raise
        self.assertEqual(self.a.preview()["count"],0)
        self.assertEqual(self.a.apply(True)["moved"],0)
        self.assertEqual(other.read_text(),"SECRET")
    def test_08_no_op_when_empty(self):
        self.assertEqual(self.a.apply(True)["status"],"no_changes")
        self.assertEqual(self.a.undo()["status"],"nothing_to_undo")
        self.assertEqual(len(self.a.journal()),0)
    def test_09_hidden_file_is_not_moved(self):
        (self.a.inbox/".env").write_text("DEMO=TEST")
        self.assertEqual(self.a.preview()["count"],0)
        self.assertEqual(self.a.apply(True)["moved"],0)
        self.assertTrue((self.a.inbox/".env").exists())
    def test_10_modified_destination_blocks_undo(self):
        (self.a.inbox/"hello.csv").write_text("initial")
        run=self.a.apply(True)
        (self.a.outbox/"Veriler"/"hello.csv").write_text("tampered")
        result=self.a.undo(run["run_id"])
        self.assertEqual(result["restored"],0)
        self.assertEqual(result["blocked"],["hello.csv"])
        self.assertEqual(result["status"],"partial")
        self.assertFalse((self.a.inbox/"hello.csv").exists())
    def test_11_second_apply_is_no_op(self):
        self.a.seed();a=self.a.apply(True);b=self.a.apply(True)
        self.assertEqual(a["moved"],7);self.assertEqual(b["status"],"no_changes")
        self.assertEqual(len(self.a.journal()),1)
    def test_12_real_http_api_loopback(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        server.organizer=self.a
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f"http://127.0.0.1:{server.server_port}"
        def call(path,payload=None):
            data=json.dumps(payload).encode() if payload is not None else None
            req=urllib.request.Request(url+path,data=data,headers={"Content-Type":"application/json"} if data else {})
            with urllib.request.urlopen(req,timeout=6) as r:return json.loads(r.read())
        try:
            with urllib.request.urlopen(url+"/",timeout=6) as r:
                self.assertIn(b"Dosyalar",r.read())
            self.assertTrue(call("/health")["healthy"])
            self.assertEqual(call("/api/seed",{})["created"],7)
            self.assertEqual(call("/api/preview")["count"],7)
            self.assertEqual(call("/api/apply",{"confirm":True})["moved"],7)
            self.assertEqual(call("/api/state")["organized"],7)
            self.assertEqual(call("/api/undo",{})["restored"],7)
        finally:
            server.shutdown();server.server_close()
    def test_13_categories(self):
        self.assertEqual(category("a.PNG"),"Görseller")
        self.assertEqual(category("db.sqlite"),"Veriler")
        self.assertEqual(category("main.py"),"Kodlar")
        self.assertEqual(category("report.pdf"),"Belgeler")
        self.assertEqual(category("film.mp4"),"Videolar")
        self.assertEqual(category("weird.blob"),"Diğer")
if __name__=="__main__":
    unittest.main(verbosity=2)
