import time

MODULES={
    "community":("Gemeinschaft","Gildenneuigkeiten aus Ginvite"),
    "onboarding":("Neu hier","Bekannte Beitritte; keine persönlichen Aufgabenfortschritte"),
    "achievements":("Erfolge","Erfasste Erfolge und Bossaktivitäten"),
    "groups":("Gruppen","Gespeicherte Gruppen und Dungeonplanungen, keine Live-Gruppensuche"),
    "loot":("Raid & Loot","Erfasste Loot-Historie"),
    "wishlist":("Wunschliste","Wunschitems und bekannte Interessenten"),
    "members":("Mitgliederaktivität","Zuletzt beobachtete Charakterdaten; kein Live-Onlinestatus"),
}
CLASSES={"WARRIOR","PALADIN","HUNTER","ROGUE","PRIEST","SHAMAN","MAGE","WARLOCK","DRUID"}
def clean_views(value):
    if value is None:return {}
    if not isinstance(value,dict) or not set(value)<=set(MODULES):raise ValueError("Invalid guild views")
    now=int(time.time())
    def string(v,maxlen):
        if not isinstance(v,str) or len(v)>maxlen or any(ord(ch)<32 for ch in v):raise ValueError("Invalid view text")
        return v
    def integer(v,maximum):
        if type(v) is not int or not 0<=v<=maximum:raise ValueError("Invalid view number")
        return v
    clean={}
    for module,entries in value.items():
        if not isinstance(entries,list) or len(entries)>2000:raise ValueError("Invalid module rows")
        out=[]
        for r in entries:
            if not isinstance(r,dict):raise ValueError("Invalid view row")
            title=string(r.get("title",""),200)
            if not title.strip():raise ValueError("Empty title")
            token=string(r.get("classToken",""),32).upper()
            out.append(dict(title=title,character=string(r.get("character",""),200),detail=string(r.get("detail",""),520),timestamp=integer(r.get("timestamp"),now+86400),itemId=integer(r.get("itemId",0),2147483647),classToken=token if token in CLASSES else "",value=integer(r.get("value",0),2147483647)))
        clean[module]=out
    return clean
