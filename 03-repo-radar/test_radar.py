"""Ağa çıkmadan test: GitHub cevabı sahte bir fetch fonksiyonuyla verilir."""
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

import radar

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def repo(name, stars, created="2026-11-25T12:00:00Z", lang="Python"):
    return {"full_name": name, "html_url": f"https://github.com/{name}", "description": f"{name} açıklaması",
            "language": lang, "created_at": created, "stargazers_count": stars}


def fake(*responses):
    """Sırayla verilen (durum, başlık, items) cevaplarını döndüren sahte fetch; çağrılan adresleri kaydeder."""
    calls = []
    def fetch(url, token=None):
        calls.append(url)
        status, headers, items = responses[min(len(calls), len(responses)) - 1]
        return status, headers, json.dumps({"items": items}).encode()
    fetch.calls = calls
    return fetch


class RadarTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dbpath = Path(self.tmp.name) / "r.sqlite3"
        self.db = radar.connect(self.dbpath)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    # 1-2: yıldız hızı
    def test_01_velocity_stars_per_day(self):
        self.assertEqual(radar.velocity(700, "2026-11-25T12:00:00Z", NOW), 100.0)

    def test_02_young_repo_counts_as_one_day(self):
        self.assertEqual(radar.velocity(300, "2026-12-02T06:00:00Z", NOW), 300.0)

    # 3-6: GitHub arama ve hız sınırı
    def test_03_query_has_date_and_min_stars(self):
        f = fake((200, {}, []))
        radar.search(7, 50, f, today=date(2026, 12, 2))
        self.assertIn("created%3A%3E%3D2026-11-25", f.calls[0])
        self.assertIn("stars%3A%3E%3D50", f.calls[0])

    def test_04_rate_limit_403_uses_reset_time(self):
        h = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1000"}
        self.assertEqual(radar.wait_seconds(h, now=958), 44)   # 42 + 2 sn pay
        with self.assertRaises(radar.RateLimited):
            radar.search(7, 50, fake((403, h, [])))

    def test_05_rate_limit_429_uses_retry_after(self):
        with self.assertRaises(radar.RateLimited) as cm:
            radar.search(7, 50, fake((429, {"Retry-After": "30"}, [])))
        self.assertEqual(cm.exception.wait, 30)

    def test_06_server_error_is_not_silent(self):
        with self.assertRaises(RuntimeError):
            radar.search(7, 50, fake((500, {}, [])))

    # 7-9: kayıt, tekrar önleme, özet
    def test_07_empty_result(self):
        self.assertEqual(radar.save(self.db, [], NOW), (0, 0))
        rows = radar.digest(self.db, 10, "2026-12-02")
        self.assertIn("yeni bir şey yok", radar.format_digest(rows, "2026-12-02"))

    def test_08_same_repo_saved_once_and_updated(self):
        self.assertEqual(radar.save(self.db, [repo("a/x", 100)], NOW), (1, 0))
        self.assertEqual(radar.save(self.db, [repo("a/x", 350)], NOW), (0, 1))
        rows = self.db.execute("SELECT stars FROM repos").fetchall()
        self.assertEqual([r[0] for r in rows], [350])

    def test_09_digest_never_repeats(self):
        radar.save(self.db, [repo("a/yavas", 70), repo("b/hizli", 700), repo("c/orta", 350)], NOW)
        first = [r["full_name"] for r in radar.digest(self.db, 2, "2026-12-02")]
        self.assertEqual(first, ["b/hizli", "c/orta"])
        second = [r["full_name"] for r in radar.digest(self.db, 2, "2026-12-03")]
        self.assertEqual(second, ["a/yavas"])

    # 10-12: komut satırı
    def test_10_scan_waits_once_then_succeeds(self):
        slept = []
        f = fake((429, {"Retry-After": "5"}, []), (200, {}, [repo("a/x", 100)]))
        code = radar.main(["scan", "--db", str(self.dbpath)], fetch=f, sleep=slept.append)
        self.assertEqual((code, slept, len(f.calls)), (0, [5], 2))

    def test_11_scan_gives_up_on_long_wait(self):
        f = fake((403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "9999999999"}, []))
        code = radar.main(["scan", "--db", str(self.dbpath)], fetch=f, sleep=lambda s: None)
        self.assertEqual(code, 2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM repos").fetchone()[0], 0)

    def test_12_digest_text(self):
        radar.save(self.db, [repo("b/hizli", 700)], NOW)
        text = radar.format_digest(radar.digest(self.db, 5, "2026-12-02"), "2026-12-02")
        self.assertIn("1. b/hizli  ·  100.0 yıldız/gün", text)
        self.assertIn("https://github.com/b/hizli", text)

    # 13: içerik filtresi
    def test_13_blocked_repos_never_reach_digest(self):
        items = [repo("a/iyi-arac", 500), dict(repo("b/x", 900), description="Uncensored NSFW tools 18+"),
                 dict(repo("c/y", 800), topics=["casino"])]
        kept, dropped = radar.keep_allowed(items)
        self.assertEqual(([i["full_name"] for i in kept], dropped), (["a/iyi-arac"], 2))


if __name__ == "__main__":
    unittest.main()
