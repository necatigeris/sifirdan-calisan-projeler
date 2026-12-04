"""Repo Radarı: GitHub'da son günlerde hızla yıldız toplayan yeni depoları bulur.

Kullanım:
    python3 radar.py scan              # GitHub'dan çek, veritabanına kaydet
    python3 radar.py digest            # henüz raporlanmamış en hızlı depoların özeti
    python3 radar.py scan --days 7 --min-stars 50
Sadece standart kütüphane. GITHUB_TOKEN ortam değişkeni varsa kullanılır (hız sınırı yükselir).
"""
import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.github.com/search/repositories"
DB = Path(__file__).with_name("radar.sqlite3")
# Özetimize girmesini istemediğimiz depolar (ad, açıklama veya konu etiketinde geçerse)
BLOCK_WORDS = ("nsfw", "18+", "porn", "hentai", "uncensored", "casino", "keygen", "crack")


class RateLimited(Exception):
    """GitHub 'yavaşla' dedi. wait = kaç saniye beklememiz gerektiği."""
    def __init__(self, wait):
        super().__init__(f"rate limited, retry in {wait}s")
        self.wait = wait


# ---------------------------------------------------------------- GitHub
def fetch_page(url, token=None):
    """Tek bir HTTP isteği: (durum, başlıklar, gövde) döner. Testlerde sahtesiyle değiştirilir."""
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "repo-radar-tutorial"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def wait_seconds(headers, now=None):
    """Hız sınırında ne kadar beklenmeli? Önce Retry-After, sonra X-RateLimit-Reset."""
    h = {k.lower(): v for k, v in headers.items()}
    if h.get("retry-after", "").isdigit():
        return int(h["retry-after"])
    if h.get("x-ratelimit-remaining") == "0" and h.get("x-ratelimit-reset", "").isdigit():
        now = now if now is not None else time.time()
        # +2 sn pay: bizim saatimiz GitHub'ınkinden biraz geride olabilir
        return max(1, int(h["x-ratelimit-reset"]) - int(now)) + 2
    return 60


def search(days, min_stars, fetch=fetch_page, token=None, today=None):
    """Son `days` günde açılmış ve en az `min_stars` yıldızlı depoları döner (en fazla 100)."""
    today = today or datetime.now(timezone.utc).date()
    since = (today - timedelta(days=days)).isoformat()
    q = f"created:>={since} stars:>={min_stars}"
    url = f"{API}?{urllib.parse.urlencode({'q': q, 'sort': 'stars', 'order': 'desc', 'per_page': 100})}"
    status, headers, body = fetch(url, token)
    if status in (403, 429):
        raise RateLimited(wait_seconds(headers))
    if status != 200:
        raise RuntimeError(f"GitHub HTTP {status}")
    return json.loads(body).get("items", [])


def is_blocked(item):
    text = " ".join([item.get("full_name") or "", item.get("description") or "",
                     " ".join(item.get("topics") or [])]).lower()
    return any(w in text for w in BLOCK_WORDS)


def keep_allowed(items):
    """(kalanlar, elenen_sayısı) döner."""
    kept = [it for it in items if not is_blocked(it)]
    return kept, len(items) - len(kept)


# ---------------------------------------------------------------- puan
def velocity(stars, created_at, now):
    """Yıldız hızı: günde kaç yıldız. Bir günden genç depo bir gün sayılır."""
    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    age_days = max(1.0, (now - created).total_seconds() / 86400)
    return round(stars / age_days, 1)


# ---------------------------------------------------------------- veritabanı
def connect(path=DB):
    db = sqlite3.connect(str(path))
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS repos(
        full_name TEXT PRIMARY KEY,
        url TEXT NOT NULL,
        description TEXT,
        language TEXT,
        created_at TEXT NOT NULL,
        stars INTEGER NOT NULL,
        velocity REAL NOT NULL,
        first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL,
        reported_on TEXT)""")
    return db


def save(db, items, now):
    """Yeni depoyu ekler, bilineni günceller. (yeni, güncellenen) sayısını döner."""
    new = updated = 0
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    with db:
        for it in items:
            v = velocity(it["stargazers_count"], it["created_at"], now)
            known = db.execute("SELECT 1 FROM repos WHERE full_name=?", (it["full_name"],)).fetchone()
            if known:
                db.execute("UPDATE repos SET stars=?, velocity=?, last_seen=? WHERE full_name=?",
                           (it["stargazers_count"], v, stamp, it["full_name"]))
                updated += 1
            else:
                db.execute("""INSERT INTO repos(full_name, url, description, language, created_at,
                                                stars, velocity, first_seen, last_seen)
                              VALUES(?,?,?,?,?,?,?,?,?)""",
                           (it["full_name"], it["html_url"], it.get("description"), it.get("language"),
                            it["created_at"], it["stargazers_count"], v, stamp, stamp))
                new += 1
    return new, updated


def digest(db, limit, today):
    """Henüz raporlanmamış en hızlı depolar; raporlananlar işaretlenir, bir daha gelmez."""
    rows = db.execute("""SELECT * FROM repos WHERE reported_on IS NULL
                         ORDER BY velocity DESC, stars DESC LIMIT ?""", (limit,)).fetchall()
    with db:
        db.executemany("UPDATE repos SET reported_on=? WHERE full_name=?",
                       [(today, r["full_name"]) for r in rows])
    return [dict(r) for r in rows]


def format_digest(rows, today):
    if not rows:
        return f"Repo Radarı · {today}\nBugün yeni bir şey yok."
    out = [f"Repo Radarı · {today} · en hızlı {len(rows)} yeni depo", ""]
    for i, r in enumerate(rows, 1):
        desc = (r["description"] or "").strip()
        out.append(f"{i}. {r['full_name']}  ·  {r['velocity']} yıldız/gün  ·  {r['stars']} yıldız"
                   f"  ·  {r['language'] or '-'}")
        if desc:
            out.append(f"   {desc[:110]}")
        out.append(f"   {r['url']}")
    return "\n".join(out)


# ---------------------------------------------------------------- komut satırı
def main(argv=None, fetch=fetch_page, sleep=time.sleep):
    ap = argparse.ArgumentParser(description="GitHub Repo Radarı")
    ap.add_argument("command", choices=["scan", "digest"])
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--min-stars", type=int, default=50)
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--db", default=str(DB))
    a = ap.parse_args(argv)
    db = connect(a.db)
    now = datetime.now(timezone.utc)
    if a.command == "scan":
        token = os.environ.get("GITHUB_TOKEN")
        for attempt in (1, 2, 3):
            try:
                items = search(a.days, a.min_stars, fetch, token)
                break
            except RateLimited as e:
                if attempt == 3 or e.wait > 120:
                    print(f"Hız sınırı: {e.wait} sn sonra tekrar dene. Hiçbir şey kaydedilmedi.")
                    return 2
                print(f"Hız sınırı: {e.wait} sn bekleniyor...")
                sleep(e.wait)
        items, dropped = keep_allowed(items)
        new, updated = save(db, items, now)
        print(f"bulunan: {len(items) + dropped} | elenen: {dropped} | yeni: {new} | güncellenen: {updated}")
        return 0
    print(format_digest(digest(db, a.limit, now.date().isoformat()), now.date().isoformat()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
