# Local dashboard server: http://127.0.0.1:8765  (python server.py)
import os, re, sys, json, subprocess, mimetypes, imaplib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import agents as A

PORT = 8765
RUNNING = {}  # agent -> Popen
STATUSES = {"new", "shortlisted", "low_fit", "tailored", "below_ats", "ready", "applied", "interview", "accepted", "refused", "ignored"}


def data():
    c = A.db()
    q = lambda sql, *p: [dict(r) for r in c.execute(sql, p)]
    count = lambda where: c.execute(f"SELECT COUNT(*) FROM offers WHERE {where}").fetchone()[0]
    stats = {
        "found": count("1"),
        "tunisia": count("country='Tunisia'"),
        "abroad": count("country<>'Tunisia'"),
        "matching": count("status NOT IN ('low_fit','new','ignored')"),
        "tailored": count("folder IS NOT NULL AND status NOT IN ('low_fit','new','ignored')"),
        "ats98": count(f"ats>={A.CFG['min_ats']}"),
        "ready": count("status='ready'"),
        "applied": count("applied_at IS NOT NULL"),
        "bounced": count("applied_at IS NOT NULL AND note LIKE 'E-mail introuvable%'"),
        "replied": c.execute("SELECT COUNT(DISTINCT offer_id) FROM events WHERE kind NOT IN ('bounce') AND offer_id IN (SELECT id FROM offers WHERE applied_at IS NOT NULL)").fetchone()[0],
        "interview": count("status='interview'"),
        "accepted": count("status='accepted'"),
        "refused": count("status='refused'"),
    }
    for r in RUNNING.copy():
        if RUNNING[r].poll() is not None: RUNNING.pop(r)
    logp = os.path.join(A.HERE, "agents.log")
    tail = open(logp, encoding="utf8").read().splitlines()[-40:] if os.path.exists(logp) else []
    return {
        "stats": stats,
        "offers": q("""SELECT id,source,url,title,company,location,country,posted,email,lang,match,ats,matched,missing,
                       status,folder,applied_at,note,created_at FROM offers ORDER BY
                       CASE status WHEN 'accepted' THEN 0 WHEN 'interview' THEN 1 WHEN 'applied' THEN 2 WHEN 'ready' THEN 3
                       WHEN 'tailored' THEN 4 WHEN 'shortlisted' THEN 5 ELSE 9 END, COALESCE(ats,match) DESC LIMIT 1500"""),
        "events": q("""SELECT e.*, o.company, o.title FROM events e LEFT JOIN offers o ON o.id=e.offer_id
                       ORDER BY CASE WHEN e.when_dt='' THEN 1 ELSE 0 END, e.when_dt, e.id DESC"""),
        "runs": {a: (q("SELECT * FROM runs WHERE agent=? ORDER BY id DESC LIMIT 1", a) or [None])[0] for a in A.AGENTS},
        "running": list(RUNNING),
        "config": {k: A.CFG[k] for k in ("min_match", "min_ats", "auto_send", "daily_send_cap", "email")},
        "has_password": bool(re.fullmatch(r"[a-zA-Z]{16}", A.secret("PFE_GMAIL_APP_PASSWORD"))),
        "log": tail,
    }


def files_of(folder):
    return sorted(f for f in os.listdir(folder) if f.endswith((".pdf", ".docx", ".txt"))) if folder and os.path.isdir(folder) else []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        b = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/":
            return self.send(200, open(os.path.join(A.HERE, "dashboard.html"), "rb").read(), "text/html; charset=utf-8")
        if p == "/api/data":
            return self.send(200, data())
        if p == "/meetings.ics":
            A.write_ics()
            return self.send(200, open(os.path.join(A.HERE, "meetings.ics"), "rb").read(), "text/calendar",
                             {"Content-Disposition": "attachment; filename=meetings_pfe.ics"})
        m = re.fullmatch(r"/api/offer/(\d+)", p)
        if m:
            r = A.db().execute("SELECT * FROM offers WHERE id=?", (m.group(1),)).fetchone()
            return self.send(200, dict(r, files=files_of(r["folder"]))) if r else self.send(404, {"error": "not found"})
        m = re.fullmatch(r"/files/(\d+)/([^/]+)", p)
        if m:
            r = A.db().execute("SELECT folder FROM offers WHERE id=?", (m.group(1),)).fetchone()
            name = os.path.basename(m.group(2).replace("%20", " "))
            if r and name in files_of(r["folder"]):  # only files listed in that offer's own folder
                fp = os.path.join(r["folder"], name)
                return self.send(200, open(fp, "rb").read(), mimetypes.guess_type(fp)[0] or "application/octet-stream")
            return self.send(404, {"error": "not found"})
        self.send(404, {"error": "not found"})

    def do_POST(self):
        p = self.path
        if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self.send(403, {"error": "bad origin"})  # other websites must not drive the agents
        b = self.body()
        m = re.fullmatch(r"/api/run/(hunt|tailor|audit|apply|inbox|all)", p)
        if m:
            a = m.group(1)
            if a in RUNNING and RUNNING[a].poll() is None: return self.send(409, {"error": f"{a} already running"})
            RUNNING[a] = subprocess.Popen([sys.executable, os.path.join(A.HERE, "agents.py"), a], cwd=A.HERE,
                                          env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return self.send(200, {"started": a})
        m = re.fullmatch(r"/api/offer/(\d+)", p)
        if m:
            c = A.db()
            if b.get("status") in STATUSES:
                c.execute("UPDATE offers SET status=?, updated_at=? WHERE id=?", (b["status"], A.now(), m.group(1)))
                if b["status"] == "applied":
                    c.execute("UPDATE offers SET applied_at=COALESCE(applied_at,?) WHERE id=?", (A.now(), m.group(1)))
            if "note" in b:
                c.execute("UPDATE offers SET note=? WHERE id=?", (str(b["note"])[:2000], m.group(1)))
            c.commit()
            return self.send(200, {"ok": True})
        if p == "/api/offer":  # manual add (offer found by you or by Claude in the browser)
            t = f"{b.get('title','')}\n{b.get('description','')}"
            if not b.get("title"): return self.send(400, {"error": "title required"})
            sc, got, miss = A.score(t)
            c = A.db()
            c.execute("""INSERT OR IGNORE INTO offers(key,source,url,title,company,location,country,description,email,lang,
                         match,matched,missing,status,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      ("manual:" + (b.get("url") or b["title"])[:300], b.get("source") or "Manuel", b.get("url", ""), b["title"],
                       b.get("company", ""), b.get("location", ""), b.get("country") or "Tunisia", b.get("description", ""),
                       (b.get("email") or A.find_email(b.get("description", ""))).strip(), A.lang_of(t), sc,
                       json.dumps(got), json.dumps(miss), "shortlisted" if sc >= A.CFG["min_match"] else "low_fit", A.now()))
            c.commit()
            return self.send(200, {"ok": True, "match": sc})
        if p == "/api/event":  # manual meeting / result
            c = A.db()
            if b.get("kind") not in ("interview", "accepted", "refused", "info"): return self.send(400, {"error": "kind"})
            c.execute("INSERT INTO events(offer_id,kind,when_dt,subject,sender,msg_id) VALUES(?,?,?,?,?,?)",
                      (b.get("offer_id") or None, b["kind"], (b.get("when_dt") or "").replace("T", " ")[:16],
                       b.get("subject", ""), "manuel", f"manual-{A.now()}-{os.urandom(4).hex()}"))
            if b.get("offer_id") and b["kind"] != "info":
                c.execute("UPDATE offers SET status=? WHERE id=?", (b["kind"], b["offer_id"]))
            c.commit()
            return self.send(200, {"ok": True})
        if p == "/api/settings":
            cfgp = os.path.join(A.HERE, "config.json")
            cfg = json.load(open(cfgp, encoding="utf8"))
            for k, typ in (("min_ats", float), ("min_match", float), ("daily_send_cap", int), ("auto_send", bool)):
                if k in b: cfg[k] = A.CFG[k] = typ(b[k])
            json.dump(cfg, open(cfgp, "w", encoding="utf8"), ensure_ascii=False, indent=2)
            if b.get("app_password"):
                pw = re.sub(r"\s", "", b["app_password"])
                if not re.fullmatch(r"[a-zA-Z]{16}", pw):
                    return self.send(400, {"error": "Ce n'est pas un mot de passe d'application : il faut 16 lettres (ex. abcd efgh ijkl mnop), "
                                                    "créé sur myaccount.google.com/apppasswords. Les codes de secours (8 chiffres) ne marchent pas."})
                try:  # test before saving: never replace a working key with a wrong one
                    im = imaplib.IMAP4_SSL("imap.gmail.com"); im.login(A.CFG["email"], pw); im.logout()
                except Exception:
                    return self.send(400, {"error": f"Gmail refuse ce mot de passe pour {A.CFG['email']}. Crée-en un nouveau sur myaccount.google.com/apppasswords."})
                sp = os.path.join(A.HERE, "secrets.json")
                json.dump({"PFE_GMAIL_APP_PASSWORD": pw}, open(sp, "w", encoding="utf8"))
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    A.db().close()
    print(f"PFE Hunter dashboard: http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
