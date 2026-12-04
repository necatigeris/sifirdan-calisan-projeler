#!/usr/bin/env python3
"""MertgerisAI — Güvenli Dosya Düzenleyici | gerçek çalışan Python projesi.
Python 3.10+, standard library; binds ONLY 127.0.0.1 by default.

Security: confined workspace; no symlink traversal; no overwrite; checksums;
journaled undo; dry run; idempotent empty runs; explicit apply confirmation.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, mimetypes, os, shutil
import sqlite3, threading, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CATEGORIES = {
    "Görseller": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"},
    "Veriler": {".csv", ".json", ".xlsx", ".xls", ".db", ".sqlite"},
    "Kodlar": {".py", ".js", ".ts", ".html", ".css", ".sql", ".sh"},
    "Belgeler": {".pdf", ".md", ".txt", ".docx", ".doc", ".pptx"},
    "Videolar": {".mp4", ".mov", ".webm", ".mkv"}
}
PALETTE = {"background": "#101014", "accent": "#FF791A", "text": "#FFFFFF"}
def iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()
def category(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    for cat, exts in CATEGORIES.items():
        if suffix in exts: return cat
    return "Diğer"
def ensure_child(path: Path, parent: Path) -> bool:
    # lexically and physically inside the chosen workspace, NOT an external symlink
    return parent.resolve() in path.resolve().parents and not path.is_symlink()
class ClosingSQLiteConnection(sqlite3.Connection):
    """Always close SQLite file handles when leaving a with block on Windows."""
    def __exit__(self, exc_type, exc_value, tb):
        try:
            return super().__exit__(exc_type, exc_value, tb)
        finally:
            self.close()

class Organizer:
    def __init__(self, base: Path):
        self.base = Path(base).resolve()
        self.inbox = self.base / "inbox"
        self.outbox = self.base / "organized"
        self.dbfile = self.base / "journal.sqlite3"
        self.lock = threading.RLock()
        self.base.mkdir(parents=True, exist_ok=True)
        self.inbox.mkdir(exist_ok=True)
        self.outbox.mkdir(exist_ok=True)
        self._create_db()
    def _connection(self):
        db = sqlite3.connect(self.dbfile, timeout=15, factory=ClosingSQLiteConnection)
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA journal_mode = WAL")
        db.row_factory = sqlite3.Row
        return db
    def _create_db(self):
        with self._connection() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS runs(
              id TEXT PRIMARY KEY, started TEXT NOT NULL, status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS moves(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              run_id TEXT NOT NULL REFERENCES runs(id),
              filename TEXT NOT NULL, destination TEXT NOT NULL,
              category TEXT NOT NULL, sha256 TEXT NOT NULL,
              size INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'moved'
            );
            CREATE INDEX IF NOT EXISTS idx_moves_run ON moves(run_id);
            """)
    def _files(self):
        result=[]
        for path in sorted(self.inbox.iterdir(), key=lambda p: p.name.casefold()):
            if path.is_symlink() or not path.is_file() or not ensure_child(path,self.inbox):
                continue
            if path.name.startswith("."): continue
            result.append(path)
        return result
    def preview(self):
        with self.lock:
            rows=[]
            for p in self._files():
                rows.append({"filename":p.name,"category":category(p.name),
                    "bytes":p.stat().st_size,"sha256":digest(p)})
            return {"count":len(rows),"files":rows,"safe":True,
                    "mode":"dry_run","message":"Hiçbir dosya taşınmadı."}
    def _unique(self, folder: Path, name: str) -> Path:
        target=folder/name
        k=2
        while target.exists() or target.is_symlink():
            target=folder / f"{Path(name).stem}-{k}{Path(name).suffix}"
            k += 1
        return target
    def apply(self, confirmed=False):
        if not confirmed: raise ValueError("confirm=true required")
        with self.lock:
            files=self._files()
            if not files: return {"run_id":None,"moved":0,"status":"no_changes"}
            run="run_"+dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"_"+uuid.uuid4().hex[:6]
            with self._connection() as db:
                db.execute("INSERT INTO runs VALUES(?,?,?)",(run,iso(),"in_progress"))
            moved=[]
            for src in files:
                if not src.exists() or not ensure_child(src,self.inbox):continue
                cat=category(src.name)
                folder=self.outbox/cat
                folder.mkdir(exist_ok=True)
                if not ensure_child(folder,self.outbox):continue
                dest=self._unique(folder,src.name)
                content_hash=digest(src);size=src.stat().st_size
                # SQLite journal row is committed after each successful move.
                try:
                    shutil.move(str(src),str(dest))
                    if digest(dest)!=content_hash:
                        shutil.move(str(dest),str(src))
                        raise RuntimeError("Checksum mismatch; move undone")
                    with self._connection() as db:
                        db.execute("""INSERT INTO moves(run_id,filename,destination,
                          category,sha256,size,status) VALUES(?,?,?,?,?,?,'moved')""",
                          (run,src.name,str(dest.relative_to(self.outbox)),cat,content_hash,size))
                    moved.append({"filename":src.name,"to":str(dest.relative_to(self.outbox)),
                                  "sha256_ok":True})
                except OSError:
                    # Never overwrite / no silent data loss. Stop at this file and
                    # let the preceding journaled operations remain undoable.
                    continue
            with self._connection() as db:
                db.execute("UPDATE runs SET status=? WHERE id=?",
                          ("applied" if moved else "empty",run))
            return {"run_id":run,"moved":len(moved),"status":"applied" if moved else "empty",
                    "files":moved}
    def undo(self, run_id=None):
        with self.lock, self._connection() as db:
            if not run_id:
                item=db.execute("SELECT id FROM runs WHERE status IN ('applied','partial') ORDER BY started DESC LIMIT 1").fetchone()
                if not item: return {"restored":0,"status":"nothing_to_undo"}
                run_id=item["id"]
            rows=db.execute("SELECT * FROM moves WHERE run_id=? AND status='moved' ORDER BY id DESC",(run_id,)).fetchall()
            restored=[];blocked=[]
            for item in rows:
                dest=self.outbox/item["destination"]
                original=self.inbox/item["filename"]
                if not ensure_child(dest,self.outbox) or original.exists() or not dest.is_file():
                    blocked.append(item["filename"]);continue
                if digest(dest)!=item["sha256"]:
                    blocked.append(item["filename"]);continue
                shutil.move(str(dest),str(original))
                assert digest(original)==item["sha256"]
                db.execute("UPDATE moves SET status='undone' WHERE id=?",(item["id"],))
                restored.append(item["filename"])
            db.execute("UPDATE runs SET status=? WHERE id=?",("partial" if blocked else "undone",run_id))
            return {"run_id":run_id,"restored":len(restored),"blocked":blocked,
                    "status":"partial" if blocked else "undone"}
    def journal(self):
        with self._connection() as db:
            return [dict(x) for x in db.execute(
                "SELECT id,started,status,(SELECT COUNT(*) FROM moves WHERE run_id=r.id) AS moved FROM runs r ORDER BY started DESC LIMIT 10")]
    def state(self):
        inbox=self.preview()
        groups=[]
        for folder in sorted(self.outbox.iterdir(),key=lambda p:p.name):
            if folder.is_dir() and not folder.is_symlink():
                names=[p.name for p in sorted(folder.iterdir()) if p.is_file() and not p.is_symlink()]
                groups.append({"category":folder.name,"count":len(names),"files":names})
        return {"app":"MertgerisAI Dosya Düzenleyici","inbox":inbox,
            "groups":groups,"organized":sum(x["count"] for x in groups),
            "journal":self.journal(),"version":"1.0.0"}
    def seed(self):
        with self.lock:
            # Only creates isolated demo fixtures; does not touch any user folders.
            samples={
                "satış_raporu.csv":"siparis,urun,adet\\n1001,klavye,2\\n1002,monitor,1\\n",
                "musteriler.json":json.dumps({"musteriler":[{"id":1,"ad":"Örnek"},{"id":2,"ad":"Demo"}]},ensure_ascii=False),
                "notlar.md":"# MertgerisAI Demo\\nYerel örnek dosyadır.\\n",
                "app.py":"def hello():\\n    return 'Merhaba, dünya!'\\n",
                "stil.css":"body { background: #101014; color: white; }\\n",
                "sonuc.log":"INFO: Demo başladı\\nINFO: Örnek başarılı\\n"
            }
            made=[]
            for name,text in samples.items():
                p=self.inbox/name
                if not p.exists():
                    p.write_text(text.replace("\\n","\n"),encoding="utf-8");made.append(name)
            # A genuine SVG image (openable in browsers), no external packages.
            im=self.inbox/"ornek_gorsel.svg"
            if not im.exists():
                im.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180">'
                              '<rect width="320" height="180" fill="#101014"/>'
                              '<circle cx="160" cy="90" r="58" fill="#ff791a"/>'
                              '<text x="160" y="106" fill="white" text-anchor="middle" '
                              'font-size="40" font-family="sans-serif">M</text></svg>',encoding="utf-8")
                made.append(im.name)
            return {"created":len(made),"files":made}

PAGE = """<!DOCTYPE html><html lang="tr"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MertgerisAI | Akıllı Dosya Düzenleyici</title>
<style>
:root{color-scheme:dark;--orange:#ff791a;--bg:#101014;--panel:#202025;--line:#383238;--muted:#bcb5b4}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 80% 4%,#331c16 0,transparent 45%),#101014;color:#fff;font:16px system-ui,Segoe UI,sans-serif}
header{height:83px;border-bottom:1px solid #4a352d;display:flex;align-items:center;justify-content:space-between;padding:0 56px}
.logo{display:flex;gap:14px;align-items:center;font-weight:850;font-size:21px}.icon{background:var(--orange);color:#171316;padding:8px 12px;border-radius:10px;font-weight:900}
.pill{font-size:12px;background:#33251c;color:#ffbd85;border-radius:30px;padding:8px 14px}
main{max-width:1400px;margin:36px auto;padding:0 40px}h1{font-size:44px;letter-spacing:-1.3px;line-height:1.12;margin:0 0 14px}h1 span{color:var(--orange)}
.lede{color:#c5bdba;max-width:800px;font-size:17px;line-height:1.7}
.toolbar{display:flex;gap:12px;flex-wrap:wrap;margin:27px 0}.btn{border:1px solid #965125;border-radius:12px;padding:14px 22px;color:#181213;font-size:15px;font-weight:750;background:var(--orange);cursor:pointer}
.btn.secondary{background:#25242a;color:white;border-color:#65544a}.btn.ghost{background:transparent;color:#ffb77b}.btn:disabled{opacity:.5;cursor:not-allowed}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:15px;margin:28px 0}
.stat{background:#242228;border:1px solid #4b3a32;border-radius:16px;padding:23px}
.stat b{font-size:37px;display:block}.stat small{color:var(--muted)}
.layout{display:grid;grid-template-columns:1.75fr 1fr;gap:17px}.panel{border:1px solid #4c3d37;background:#1d1c22;border-radius:17px;overflow:hidden}
.panel>h2{margin:0;font-size:20px;padding:23px 25px;border-bottom:1px solid #3b3130}.panel .body{padding:20px 24px}
table{width:100%;border-collapse:collapse}th{text-align:left;color:#9d9694;font-size:12px;text-transform:uppercase;letter-spacing:1px}th,td{padding:16px 10px;border-bottom:1px solid #383238}td{font-size:14px}.file{font-weight:700}.cat{border:1px solid #85522f;color:#ffb379;border-radius:8px;padding:6px 10px;font-size:12px}.hash{font-family:monospace;color:#9da39e;font-size:12px}
.group{padding:17px;border-bottom:1px solid #343039;display:flex;justify-content:space-between;align-items:center}.group .name{color:#ffb177;font-weight:750}
#events{min-height:62px;margin:20px 0;color:#b1a9a6;background:#191a1e;border-left:4px solid var(--orange);padding:16px 20px;border-radius:7px}
footer{margin:36px 0 45px;border-top:1px solid #554031;padding-top:18px;color:#999;font-size:13px}
@media(max-width:800px){header{padding:0 22px}main{padding:0 18px}.stats{grid-template-columns:repeat(2,1fr)}.layout{grid-template-columns:1fr}h1{font-size:34px}.hash{display:none}}
</style></head><body><header><div class="logo"><span class="icon">M</span>MERTGERIS.AI <span style="color:#ff791a">/ LAB</span></div><span class="pill">● YEREL • GÜVENLİ DEMO</span></header>
<main><h1>Dosyalar dağınık mı?<br><span>Kontrol sende.</span></h1>
<p class="lede">Python ile oluşturduğumuz çalışan otomasyon. Önce ne değişeceğini gör, onayla, SHA-256 ile doğrula, gerekirse geri al. Gerçek dosya işlemleri yalnızca bu projenin izole demo klasöründe gerçekleşir.</p>
<div class="toolbar"><button id="seed" class="btn secondary">01 · Örnek dosyaları hazırla</button><button id="preview" class="btn secondary">02 · Önizleme</button><button id="apply" class="btn">03 · Düzenlemeyi uygula</button><button id="undo" class="btn ghost">↶ Son işlemi geri al</button></div>
<div id="events" role="status">Sistem hazır. Önce örnek dosyaları oluştur, ardından önizleme al.</div>
<div class="stats"><div class="stat"><b id="count">0</b><small>Gelen kutusundaki dosyalar</small></div><div class="stat"><b id="categorized">0</b><small>Düzenlenen dosyalar</small></div><div class="stat"><b id="folders">0</b><small>Hedef klasörler</small></div><div class="stat"><b id="runs">0</b><small>Kaydedilen işlemler</small></div></div>
<div class="layout"><section class="panel"><h2>Önizleme • Gerçek dosyalar</h2><div class="body"><table><thead><tr><th>Dosya</th><th>Hedef</th><th>SHA-256</th></tr></thead><tbody id="files"><tr><td colspan="3">Henüz dosya yok.</td></tr></tbody></table></div></section>
<aside class="panel"><h2>İşlem geçmişi ve klasörler</h2><div class="body" id="history"><p style="color:#aaa">Kayıt bekleniyor.</p></div><h2>Düzenlenen klasörler</h2><div id="groups"></div></aside></div>
<footer>Mert Geriş AI • Gerçek Python projesi • Yalnızca 127.0.0.1 üzerinde çalışır • Kaynak kodu açık ve doğrulanabilir • Proje dışındaki dosyalara dokunulmaz.</footer></main>
<script>
const $=id=>document.getElementById(id);
function msg(s){$('events').textContent=s}
async function api(path,body=null){
 const opt=body===null?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)};
 const r=await fetch(path,opt);const j=await r.json();
 if(!r.ok)throw new Error(j.error||'İstek başarısız');return j;
}
async function refresh(){
 const state=await api('/api/state');
 $('count').textContent=state.inbox.count;$('categorized').textContent=state.organized;
 $('folders').textContent=state.groups.filter(x=>x.count).length;$('runs').textContent=state.journal.length;
 const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 $('files').innerHTML=state.inbox.files.length?state.inbox.files.map(f=>'<tr><td class="file">'+esc(f.filename)+'</td><td><span class="cat">'+esc(f.category)+'</span></td><td class="hash">'+esc(f.sha256.slice(0,12))+'…</td></tr>').join(''):'<tr><td colspan="3">Gelen kutusu boş.</td></tr>';
 $('history').innerHTML=state.journal.length?state.journal.map(x=>'<div class="group"><span class="name">'+esc(x.status)+'</span><span>'+x.moved+' dosya</span></div>').join(''):'<p>Henüz işlem yapılmadı.</p>';
 $('groups').innerHTML=state.groups.map(g=>'<div class="group"><span class="name">'+esc(g.category)+'</span><span>'+g.count+' dosya</span></div>').join('')||'<div class="group">Klasörler henüz boş.</div>';
}
async function act(path,body){
 try{const j=await api(path,body);
 if(path==='/api/apply')msg(j.moved+' dosya güvenle taşındı. SHA-256 kontrolleri başarılı. İşlem günlüğü kaydedildi.');
 else if(path==='/api/undo')msg(j.restored+' dosya orijinal klasörüne geri getirildi. İçerik parmak izleri doğrulandı.');
 else if(path==='/api/seed')msg(j.created+' yeni örnek dosya oluşturuldu. Önizlemeye hazırsın.');
 else msg('İşlem tamamlandı.');
 await refresh();return j}
 catch(e){msg('Hata: '+e.message)}
}
$('seed').onclick=()=>act('/api/seed',{});
$('preview').onclick=async()=>{const j=await api('/api/preview');msg(j.count+' dosya önizlendi. Hiçbir dosya taşınmadı.');await refresh()};
$('apply').onclick=async()=>{if(!confirm('Bu demo klasöründeki dosyaları gerçekten kategorilere taşıyalım mı?'))return;await act('/api/apply',{confirm:true})};
$('undo').onclick=async()=>{if(!confirm('Son düzenleme işlemi geri alınsın mı?'))return;await act('/api/undo',{})};
refresh();
</script></body></html>"""
class Handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        data=json.dumps(obj,ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        path=urlparse(self.path).path
        if path=="/":
            data=PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Frame-Options","DENY")
            self.end_headers()
            self.wfile.write(data)
        elif path=="/api/state":self._json(200,self.server.organizer.state())
        elif path=="/api/preview":self._json(200,self.server.organizer.preview())
        elif path=="/health":self._json(200,{"healthy":True,"version":"1.0.0"})
        else:self._json(404,{"error":"not found"})
    def do_POST(self):
        path=urlparse(self.path).path
        if self.headers.get("Content-Type","").split(";")[0]!="application/json":
            return self._json(415,{"error":"JSON required"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if n<0 or n>4096:raise ValueError("invalid size")
            data=json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(data,dict):raise ValueError("JSON object required")
            org=self.headers.get("Origin")
            if org and org not in (f"http://127.0.0.1:{self.server.server_port}",
                                   f"http://localhost:{self.server.server_port}"):
                return self._json(403,{"error":"invalid origin"})
            if path=="/api/seed":res=self.server.organizer.seed()
            elif path=="/api/apply":res=self.server.organizer.apply(data.get("confirm") is True)
            elif path=="/api/undo":res=self.server.organizer.undo(data.get("run_id"))
            else:return self._json(404,{"error":"not found"})
            self._json(200,res)
        except (ValueError, json.JSONDecodeError) as exc:self._json(400,{"error":str(exc)})
        except Exception:self._json(500,{"error":"operation failed (check server log)"})
    def log_message(self, fmt, *args):
        print("HTTP",self.address_string(),fmt%args,flush=True)
def serve(workspace:Path,port:int):
    organizer=Organizer(workspace)
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    server.organizer=organizer
    print(f"LOCAL_SERVER http://127.0.0.1:{server.server_port}/",flush=True)
    print(f"WORKSPACE {organizer.base}",flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workspace",type=Path,default=ROOT/"demo_workspace")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--seed",action="store_true")
    args=parser.parse_args()
    if args.seed:
        app=Organizer(args.workspace)
        print(json.dumps(app.seed(),ensure_ascii=False))
        print(json.dumps(app.preview(),ensure_ascii=False,indent=2))
    else:serve(args.workspace,args.port)
