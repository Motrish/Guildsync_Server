import json
import time
from urllib.request import Request, urlopen

CATALOG_URL = "https://umbralmarket.com/api/forever/v1/recipes?loc=de"
PROFESSIONS = {129:("first-aid","Erste Hilfe"),164:("blacksmithing","Schmiedekunst"),165:("leatherworking","Lederverarbeitung"),171:("alchemy","Alchimie"),182:("herbalism","Kräuterkunde"),185:("cooking","Kochkunst"),186:("mining","Bergbau"),197:("tailoring","Schneiderei"),202:("engineering","Ingenieurskunst"),333:("enchanting","Verzauberkunst"),356:("fishing","Angeln"),393:("skinning","Kürschnerei"),633:("lockpicking","Schlossknacken")}

def clean_crafters(value):
    def integer(v, low, high):
        return type(v) is int and low <= v <= high
    def label(v, limit):
        return isinstance(v,str) and 0<len(v.strip())<=limit and len(v)<=limit and not any(ord(ch)<32 for ch in v)
    if not isinstance(value,list) or len(value)>5000: raise ValueError("Invalid crafters")
    result=[]; names=set(); total=0
    for c in value:
        if not isinstance(c,dict): raise ValueError("Invalid crafter")
        name,stamp,ps=c.get("name"),c.get("updatedAt"),c.get("professions")
        if not label(name,200) or name.casefold() in names or not integer(stamp,1,int(time.time())+86400) or not isinstance(ps,list) or len(ps)>40: raise ValueError("Invalid crafter")
        names.add(name.casefold()); professions=[]; prof_ids=set()
        for p in ps:
            if not isinstance(p,dict): raise ValueError("Invalid profession")
            pid,skill,maximum,rs=p.get("professionId"),p.get("skill"),p.get("maxSkill"),p.get("recipes")
            if not integer(pid,1,100000) or pid in prof_ids or not integer(skill,0,10000) or not integer(maximum,0,10000) or not isinstance(rs,list) or len(rs)>3000: raise ValueError("Invalid profession")
            prof_ids.add(pid); pairs=set()
            for r in rs:
                if not isinstance(r,dict) or not integer(r.get("spellId"),1,2147483647) or not integer(r.get("itemId"),0,2147483647): raise ValueError("Invalid recipe")
                pairs.add((r["spellId"],r["itemId"]))
            total+=len(pairs)
            if total>100000: raise ValueError("Too many recipes")
            pname=p.get("name","")
            if not isinstance(pname,str) or len(pname)>100 or any(ord(ch)<32 for ch in pname): raise ValueError("Invalid profession name")
            professions.append(dict(professionId=pid,name=pname,skill=skill,maxSkill=maximum,recipes=[dict(spellId=a,itemId=b) for a,b in sorted(pairs)]))
        result.append(dict(name=name,updatedAt=stamp,professions=professions))
    return result

def refresh_catalog(connect, force=False):
    # Reserve one refresh across workers, no guild data goes to the remote API.
    now=int(time.time())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT value FROM portal_config WHERE name='recipe_catalog_attempt'").fetchone()
        if not force and row and now-int(row[0])<86400: return False
        db.execute("INSERT INTO portal_config VALUES ('recipe_catalog_attempt',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(str(now),))
    req=Request(CATALOG_URL,headers={"User-Agent":"Guildsync/0.3 recipe catalog","Accept":"application/json"})
    try:
        with urlopen(req,timeout=8) as response:
            raw=response.read(12*1024*1024+1)
        if len(raw)>12*1024*1024: raise ValueError("Catalog too large")
        data=json.loads(raw); records=data["recipes"]
        if not isinstance(records,list) or not records: raise ValueError("Empty catalog")
        clean=[]
        for r in records:
            if not isinstance(r,dict): continue
            spell=r.get("spell"); item=r.get("product") or 0
            name=r.get("name"); english=r.get("name_en") or ""
            if type(spell) is not int or spell<=0 or type(item) is not int or item<0 or not isinstance(name,str) or not name.strip() or len(name)>300: continue
            clean.append((spell,item,name,english[:300] if isinstance(english,str) else "",str(r.get("profession",""))[:50]))
        if not clean: raise ValueError("No usable catalog records")
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM recipe_catalog")
            db.executemany("INSERT OR REPLACE INTO recipe_catalog VALUES (?,?,?,?,?)",clean)
            db.execute("INSERT INTO portal_config VALUES ('recipe_catalog_updated',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(str(now),))
        return True
    except (OSError,ValueError,KeyError,TypeError):
        return False

def search_recipes(crafters,catalog,q="",profession="",character="",items=None):
    items=items or {}
    by_spell={}
    for row in catalog:
        by_spell.setdefault(row[0],[]).append(row)
    result={}; professions={}
    for crafter in crafters:
        if character and character.casefold() not in crafter["name"].casefold(): continue
        for p in crafter["professions"]:
            pid=p["professionId"]
            label=PROFESSIONS.get(pid,("",p["name"] or str(pid)))[1]
            professions[pid]=label
            if profession and str(pid)!=profession: continue
            for r in p["recipes"]:
                spell,item=r["spellId"],r["itemId"]
                key=(pid,spell,item)
                if key not in result:
                    candidates=by_spell.get(spell,[])
                    exact=[x for x in candidates if x[1]==item]
                    # Do not silently substitute an unrelated recipe with the same product.
                    matched=exact[0] if len(exact)==1 else None
                    item_data=items.get(item,{})
                    name=matched[2] if matched else item_data.get("name") or "Rezept #"+str(spell)
                    result[key]=dict(name=name,english=matched[3] if matched else "",resolved=bool(matched or item_data),spellId=spell,itemId=item,profession=label,professionId=pid,key=f"{pid}-{spell}-{item}",icon=item_data.get("icon",""),quality=item_data.get("quality",1),itemName=item_data.get("name",""),itemEnglish=item_data.get("english",""),crafters=[])
                result[key]["crafters"].append(dict(name=crafter["name"],skill=p["skill"],maxSkill=p["maxSkill"],updatedAt=crafter["updatedAt"]))
    found=[]
    for r in result.values():
        hay=" ".join([r["name"],r["english"],str(r["spellId"]),str(r["itemId"]),r["profession"],r["itemName"],r["itemEnglish"]]+[c["name"] for c in r["crafters"]]).casefold()
        if all(word in hay for word in q.casefold().split()):
            r["crafters"].sort(key=lambda c:(-c["skill"],c["name"].casefold()))
            found.append(r)
    found.sort(key=lambda r:(not r["resolved"],r["name"].casefold(),r["spellId"],r["itemId"]))
    return found,sorted(professions.items(),key=lambda x:x[1].casefold())
