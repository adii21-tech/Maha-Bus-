"""
Bus ticket prototype: conductor enters passenger's mobile number, passenger gets
the ticket by SMS (no paper). Run:  pip install flask  &&  python app.py
Open http://localhost:5000   (conductor screen)
"""
import os, re, sqlite3, secrets
from datetime import datetime
from flask import Flask, request, redirect, render_template_string, g, abort

app = Flask(__name__)
DB = os.path.join(os.path.dirname(__file__), "tickets.db")

# Sample route (edit freely). Fare = base + per-stop rate * stops travelled.
STOPS = ["Satara", "Khambatki", "Shirwal", "Khed Shivapur", "Katraj", "Pune"]
BASE, PER_STOP = 10, 18
FULL_FARE = lambda a, b, n: (BASE + PER_STOP * abs(b - a)) * n


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("""CREATE TABLE IF NOT EXISTS tickets(
            id TEXT PRIMARY KEY, mobile TEXT, src TEXT, dst TEXT, seats INT,
            fare INT, pay TEXT, created TEXT, used INT DEFAULT 0)""")
        g.db.execute("""CREATE TABLE IF NOT EXISTS sms_log(
            id INTEGER PRIMARY KEY AUTOINCREMENT, mobile TEXT, body TEXT, created TEXT)""")
    return g.db


@app.teardown_appcontext
def close(_):
    d = g.pop("db", None)
    if d:
        d.close()


def send_sms(mobile, body):
    """Demo mode: saves the SMS in sms_log. To go live, call your SMS provider
    here (MSG91 / Fast2SMS / Twilio). In India you need DLT-approved templates."""
    db().execute("INSERT INTO sms_log(mobile,body,created) VALUES(?,?,?)",
                 (mobile, body, datetime.now().strftime("%d-%m-%Y %H:%M")))
    db().commit()


PAGE = """<!doctype html><html lang="mr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }}</title>
<style>
:root{--ink:#1d2a33;--road:#2f3b44;--paper:#fffdf6;--line:#d9d4c3;--sig:#e8b100;--ok:#1f7a4d;--bad:#b3261e}
*{box-sizing:border-box}body{margin:0;font:16px/1.5 "Segoe UI",system-ui,sans-serif;background:var(--paper);color:var(--ink)}
header{background:var(--road);color:#fff;padding:14px 18px;border-bottom:6px solid var(--sig)}
header b{font-size:18px}header nav{margin-top:6px}header a{color:#f3e7b5;margin-right:14px;text-decoration:none}
main{max-width:520px;margin:0 auto;padding:18px}
label{display:block;margin:14px 0 4px;font-weight:600}
input,select,button{width:100%;padding:12px;font-size:17px;border:1.5px solid var(--line);border-radius:6px;background:#fff}
input:focus,select:focus,button:focus{outline:3px solid var(--sig)}
button{background:var(--road);color:#fff;border:0;margin-top:20px;font-weight:700;cursor:pointer}
.row{display:flex;gap:10px}.row>div{flex:1}
.ticket{border:2px dashed var(--ink);background:#fff;padding:16px;border-radius:8px}
.ticket h2{margin:0 0 8px}.big{font-size:26px;font-weight:800;letter-spacing:1px}
.ok{color:var(--ok);font-weight:700}.bad{color:var(--bad);font-weight:700}
.sms{background:#e9f5ee;border-left:5px solid var(--ok);padding:10px;margin:14px 0;white-space:pre-wrap}
table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid var(--line);text-align:left}
</style></head><body>
<header><b>बस तिकीट · Bus Ticket</b>
<nav><a href="/">Conductor</a><a href="/check">Check ticket</a><a href="/report">Report</a><a href="/sms">SMS log</a></nav></header>
<main>{{ body|safe }}</main></body></html>"""


def page(title, body):
    return render_template_string(PAGE, title=title, body=body)


@app.route("/", methods=["GET", "POST"])
def conductor():
    err = ""
    if request.method == "POST":
        mobile = re.sub(r"\D", "", request.form["mobile"])[-10:]
        a, b = int(request.form["src"]), int(request.form["dst"])
        n = max(1, min(10, int(request.form["seats"])))
        if not re.fullmatch(r"[6-9]\d{9}", mobile):
            err = "<p class='bad'>Mobile number chukicha aahe (10 anki, 6-9 ne suru).</p>"
        elif a == b:
            err = "<p class='bad'>From aani To veglе pahijet.</p>"
        else:
            tid = "MH" + datetime.now().strftime("%y%m%d") + secrets.token_hex(2).upper()
            fare = FULL_FARE(a, b, n)
            db().execute("INSERT INTO tickets(id,mobile,src,dst,seats,fare,pay,created) VALUES(?,?,?,?,?,?,?,?)",
                         (tid, mobile, STOPS[a], STOPS[b], n, fare, request.form["pay"],
                          datetime.now().strftime("%d-%m-%Y %H:%M")))
            db().commit()
            link = request.host_url + "t/" + tid
            send_sms(mobile, f"Ticket {tid}: {STOPS[a]} to {STOPS[b]}, {n} pax, Rs {fare}. "
                             f"{datetime.now():%d-%m-%Y %H:%M}. View: {link}")
            return redirect("/t/" + tid + "?new=1")
    opts = "".join(f"<option value={i}>{s}</option>" for i, s in enumerate(STOPS))
    body = f"""<h2>Navin ticket</h2>{err}
<form method="post">
<label for=m>Passenger cha mobile number</label>
<input id=m name=mobile inputmode=numeric maxlength=10 required placeholder="98XXXXXXXX">
<div class=row><div><label for=s>From</label><select id=s name=src>{opts}</select></div>
<div><label for=d>To</label><select id=d name=dst>{opts}</select></div></div>
<div class=row><div><label for=n>Passenger</label><input id=n name=seats type=number value=1 min=1 max=10></div>
<div><label for=p>Payment</label><select id=p name=pay><option>Cash</option><option>UPI</option></select></div></div>
<button>Ticket SMS kara</button></form>"""
    return page("Conductor", body)


@app.route("/t/<tid>")
def ticket(tid):
    t = db().execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
    if not t:
        abort(404)
    note = "<p class=ok>Ticket tayar zale. SMS pathavla.</p>" if request.args.get("new") else ""
    sms = ""
    if request.args.get("new"):
        m = db().execute("SELECT body FROM sms_log WHERE mobile=? ORDER BY id DESC LIMIT 1", (t["mobile"],)).fetchone()
        sms = f"<p>Passenger la geleli SMS (demo):</p><div class=sms>{m['body']}</div>" if m else ""
    state = "<span class=bad>Vaparleli (used)</span>" if t["used"] else "<span class=ok>Valid</span>"
    body = f"""{note}{sms}<div class=ticket><h2>{t['src']} → {t['dst']}</h2>
<div class=big>{t['id']}</div>
<p>Passenger: {t['seats']} &nbsp; Bhada: ₹{t['fare']} ({t['pay']})<br>
Vel: {t['created']}<br>Mobile: XXXXXX{t['mobile'][-4:]}</p><p>Sthiti: {state}</p></div>"""
    return page("Ticket " + tid, body)


@app.route("/check", methods=["GET", "POST"])
def check():
    out = ""
    tid = (request.form.get("tid") or "").strip().upper()
    if tid:
        t = db().execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
        if not t:
            out = "<p class=bad>Ticket sapadle nahi.</p>"
        elif t["used"]:
            out = "<p class=bad>Ha ticket aadhich vaparla aahe.</p>"
        else:
            db().execute("UPDATE tickets SET used=1 WHERE id=?", (tid,))
            db().commit()
            out = f"<p class=ok>Valid: {t['src']} → {t['dst']}, {t['seats']} passenger.</p>"
    body = f"""<h2>Ticket tapasa</h2><form method=post>
<label for=t>Ticket number</label><input id=t name=tid required placeholder="MH2610..."><button>Tapasa</button></form>{out}"""
    return page("Check", body)


@app.route("/report")
def report():
    r = db().execute("SELECT COUNT(*) c, COALESCE(SUM(fare),0) s FROM tickets WHERE created LIKE ?",
                     (datetime.now().strftime("%d-%m-%Y") + "%",)).fetchone()
    rows = db().execute("SELECT * FROM tickets ORDER BY created DESC LIMIT 20").fetchall()
    tr = "".join(f"<tr><td>{x['id']}</td><td>{x['src']}→{x['dst']}</td><td>₹{x['fare']}</td></tr>" for x in rows)
    return page("Report", f"<h2>Aajcha report</h2><p>Tikiten: <b>{r['c']}</b> &nbsp; Jama: <b>₹{r['s']}</b></p>"
                          f"<table><tr><th>Ticket</th><th>Route</th><th>Bhada</th></tr>{tr}</table>")


@app.route("/sms")
def sms_log():
    rows = db().execute("SELECT * FROM sms_log ORDER BY id DESC LIMIT 20").fetchall()
    items = "".join(f"<div class=sms><b>{x['mobile']}</b> · {x['created']}\n{x['body']}</div>" for x in rows)
    return page("SMS log", "<h2>SMS log (demo)</h2>" + (items or "<p>Ajun SMS nahi.</p>"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
