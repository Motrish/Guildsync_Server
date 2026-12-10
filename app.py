import os, json, sqlite3, hmac, time, datetime
from pathlib import Path
from flask import Flask, request, jsonify, render_template_string, abort

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
TOKEN = os.environ.get("GUILDSYNC_TOKEN", "")
if len(TOKEN) < 24:
    raise RuntimeError("GUILDSYNC_TOKEN must contain at least 24 characters")
DB = Path(os.environ.get("GUILDSYNC_DB", "/data/calendar.db"))
DB.parent.mkdir(parents=True, exist_ok=True)
def connect():
    return sqlite3.connect(DB, timeout=15)
with connect() as db:
    db.execute("CREATE TABLE IF NOT EXISTS snapshots (realm TEXT, guild TEXT, exported INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(realm,guild))")

def valid(data):
    if not isinstance(data, dict) or data.get("schemaVersion") != 1:
        return False
    if not all(isinstance(data.get(k), str) and 0 < len(data[k]) <= 200 for k in ("realm", "guild")):
        return False
    ts = data.get("exportedAt")
    if type(ts) is not int or ts < 0 or ts > time.time() + 86400:
        return False
    events = data.get("events")
    if not isinstance(events, list) or len(events) > 5000:
        return False
    ids = set()
    for e in events:
        if not isinstance(e, dict):
            return False
        for k, limit in (("id",500),("title",500),("startTime",40)):
            if not isinstance(e.get(k), str) or not 0 < len(e[k]) <= limit:
                return False
        if e["id"] in ids:
            return False
        ids.add(e["id"])
        try:
            dt = datetime.datetime.strptime(e["startTime"], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            return False
        if any(not isinstance(e.get(k,""),str) or len(e.get(k,"")) > 10000 for k in ("description","eventType","inviteStatus")):
            return False
    return True

@app.post("/api/v1/sync/calendar")
def sync():
    if not hmac.compare_digest(request.headers.get("Authorization","").encode(), ("Bearer " + TOKEN).encode()):
        abort(401)
    data = request.get_json(silent=True)
    if not valid(data):
        return jsonify(error="Invalid schema v1 snapshot"),400
    with connect() as db:
        cursor = db.execute("""INSERT INTO snapshots VALUES (?,?,?,?)
          ON CONFLICT(realm,guild) DO UPDATE SET exported=excluded.exported,payload=excluded.payload
          WHERE excluded.exported > snapshots.exported""",
          (data["realm"], data["guild"], data["exportedAt"], json.dumps(data, ensure_ascii=False)))
        changed = cursor.rowcount > 0
    return jsonify(accepted=changed, events=len(data["events"]))

def snapshots():
    with connect() as db:
        return [json.loads(row[0]) for row in db.execute("SELECT payload FROM snapshots ORDER BY guild,realm")]

@app.get("/api/v1/events")
def events():
    return jsonify(snapshots=snapshots())

@app.get("/health")
def health():
    return jsonify(status="ok")

PAGE = """<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Guildsync · Gildenkalender</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#11151c;color:#e5e9f1;font:16px system-ui,sans-serif}
header{border-bottom:1px solid #303846;background:#191f29;padding:26px max(5%,20px)}
header b{color:#e7bd72;font-size:26px}header span{color:#9ba6b7;margin-left:12px}
main{max-width:1100px;margin:auto;padding:30px 20px}h1{font-size:30px;margin:0 0 12px}
h2{font-size:20px;margin-top:30px}small,.muted{color:#a7b2c4}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:16px}
article{border:1px solid #384353;border-radius:12px;background:#1b222e;padding:20px;overflow-wrap:anywhere}
article h3{margin:10px 0;font-size:22px;color:#f1d29a}time{font-weight:600;color:#b9c9ed}
p{white-space:pre-wrap;line-height:1.55}.empty{padding:30px;border:1px dashed #465164;border-radius:12px}
</style></head><body><header><b>Guildsync</b><span>WoW Forever</span></header>
<main><h1>Gildenkalender</h1><div class="muted">Termine aus World of Warcraft · Uhrzeiten wie im Spielkalender</div>
{% for s in snapshots %}
<h2>{{s.guild}} <small>· {{s.realm}}</small></h2>
<p class="muted">Letzter Export: {{s.exportedAt|stamp}} · {{s.events|length}} Termine</p>
<div class="grid">{% for e in s.events|sort(attribute='startTime') %}
<article><time>{{e.startTime[8:10]}}.{{e.startTime[5:7]}}.{{e.startTime[:4]}} · {{e.startTime[11:16]}} Uhr</time>
<h3>{{e.title}}</h3><small>{{e.eventType}}</small><p>{{e.description}}</p></article>
{% else %}<div class="empty">Keine Termine im letzten Export.</div>{% endfor %}</div>
{% else %}<p class="empty">Noch keine Kalenderdaten vorhanden. Starte den Export in WoW mit /gs sync.</p>{% endfor %}
</main></body></html>"""

@app.template_filter("stamp")
def stamp(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%d.%m.%Y %H:%M UTC")

@app.get("/")
def index():
    return render_template_string(PAGE, snapshots=snapshots())

if __name__ == "__main__":
    app.run(host="127.0.0.1",port=8080)
