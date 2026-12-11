CLASSES={"WARRIOR","PALADIN","HUNTER","ROGUE","PRIEST","SHAMAN","MAGE","WARLOCK","DRUID"}
ROLES={"T":"Tank","H":"Heiler","D":"DD"}

def group_characters(characters):
    by_name={p["name"].casefold():p for p in characters}
    def root(p):
        current=p
        visited={p["name"].casefold()}
        while current.get("main"):
            key=current["main"].casefold()
            if key in visited or key not in by_name:
                return p["name"].casefold()
            visited.add(key)
            current=by_name[key]
        return current["name"].casefold()
    groups={}
    for p in characters:
        key=root(p)
        group=groups.setdefault(key,{"main":by_name[key],"twinks":[]})
        if p["name"].casefold()!=key:group["twinks"].append(p)
    for group in groups.values():
        group["twinks"].sort(key=lambda p:p["name"].casefold())
    return sorted(groups.values(),key=lambda g:g["main"]["name"].casefold())

def role_labels(value):
    return [label for code,label in ROLES.items() if code in (value or "")]
