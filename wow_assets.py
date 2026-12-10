import json
import re
import time
import os
from pathlib import Path
from urllib.request import Request, urlopen
from flask import abort, send_file

ITEMS_URL="https://umbralmarket.com/api/forever/v1/items?region=eu&set=B&faction=alliance&loc=de"
ICON_ROOT="https://wow.zamimg.com/images/wow/icons/large/"
CLASS_ICONS={c:"classicon_"+c.lower() for c in ("WARRIOR","PALADIN","HUNTER","ROGUE","PRIEST","SHAMAN","MAGE","WARLOCK","DRUID")}
PROF_ICONS={129:"spell_holy_sealofsacrifice",164:"trade_blacksmithing",165:"trade_leatherworking",171:"trade_alchemy",182:"trade_herbalism",185:"inv_misc_food_15",186:"trade_mining",197:"trade_tailoring",202:"trade_engineering",333:"trade_engraving",356:"trade_fishing",393:"inv_misc_pelt_wolf_01",633:"spell_nature_moonkey"}
FALLBACK="inv_misc_questionmark"
SAFE=re.compile(r"^[a-z0-9_]{1,100}$")
QUALITY={0:"#9d9d9d",1:"#ffffff",2:"#1eff00",3:"#0070dd",4:"#a335ee",5:"#ff8000",6:"#e6cc80",7:"#00ccff"}

def initialize(db):
    db.execute("CREATE TABLE IF NOT EXISTS item_catalog (id INTEGER PRIMARY KEY,name TEXT NOT NULL,english TEXT NOT NULL,icon TEXT NOT NULL,quality INTEGER NOT NULL)")
def refresh_items(connect):
    now=int(time.time())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT value FROM portal_config WHERE name='item_catalog_attempt'").fetchone()
        if row and now-int(row[0])<86400: return
        db.execute("INSERT INTO portal_config VALUES ('item_catalog_attempt',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(str(now),))
    try:
        req=Request(ITEMS_URL,headers={"User-Agent":"Guildsync/0.4 item catalog","Accept":"application/json"})
        with urlopen(req,timeout=8) as response: raw=response.read(24*1024*1024+1)
        if len(raw)>24*1024*1024:return
        data=json.loads(raw); fields=data["fields"]
        if not isinstance(fields,list) or not isinstance(data["rows"],list):return
        idx={k:fields.index(k) for k in ("id","name","icon","q")}
        en=fields.index("name_en") if "name_en" in fields else None
        values={}
        for r in data["rows"]:
            if not isinstance(r,list) or len(r)<=max(idx.values()):continue
            i,n,icon,q=(r[idx[k]] for k in ("id","name","icon","q"))
            if type(i) is not int or not 0<i<=2147483647 or not isinstance(n,str) or not 0<len(n)<=300 or not isinstance(icon,str) or not SAFE.fullmatch(icon.lower()) or type(q) is not int or q not in QUALITY:continue
            english=r[en] if en is not None and en<len(r) and isinstance(r[en],str) else ""
            values.setdefault(i,(i,n,english[:300],icon.lower(),q))
        if not values:return
        with connect() as db:
            db.executemany("INSERT INTO item_catalog VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,english=excluded.english,icon=excluded.icon,quality=excluded.quality",values.values())
    except (OSError,ValueError,TypeError,KeyError,IndexError):return

def install_assets(app,connect):
    cache=Path(os.environ.get("GUILDSYNC_DB","/data/calendar.db")).parent/"wow-icons"
    @app.get("/assets/wow/<name>.jpg")
    def wow_icon(name):
        if not SAFE.fullmatch(name):abort(404)
        with connect() as db:
            known=name in set(CLASS_ICONS.values())|set(PROF_ICONS.values())|{FALLBACK} or db.execute("SELECT 1 FROM item_catalog WHERE icon=? LIMIT 1",(name,)).fetchone()
        if not known:abort(404)
        file=cache/(name+".jpg")
        if file.is_file():return send_file(file,mimetype="image/jpeg",max_age=86400)
        if not app.testing:
            # Cache only validated JPEG assets, never accept a caller supplied URL.
            try:
                with urlopen(Request(ICON_ROOT+name+".jpg",headers={"User-Agent":"Guildsync/0.4"}),timeout=4) as response: raw=response.read(256*1024+1)
                if 4<=len(raw)<=256*1024 and raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
                    cache.mkdir(parents=True,exist_ok=True)
                    import tempfile
                    with tempfile.NamedTemporaryFile(dir=cache,delete=False) as t:
                        t.write(raw); temp=t.name
                    os.replace(temp,file)
                    return send_file(file,mimetype="image/jpeg",max_age=86400)
            except OSError:pass
        return app.send_static_file("icon-fallback.svg")
    @app.template_filter("class_icon")
    def class_icon(value):
        return CLASS_ICONS.get(str(value).upper(),FALLBACK)
    @app.template_filter("profession_icon")
    def profession_icon(value):
        return PROF_ICONS.get(value,FALLBACK)
    @app.template_filter("quality_color")
    def quality_color(value):
        return QUALITY.get(value,QUALITY[1])
