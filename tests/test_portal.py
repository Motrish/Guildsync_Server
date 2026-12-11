import os, tempfile, time, unittest, re
from pathlib import Path
tmp = tempfile.TemporaryDirectory()
os.environ["GUILDSYNC_DB"] = str(Path(tmp.name)/"test.db")
from app import app, connect
from werkzeug.security import generate_password_hash

class PortalTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True,SESSION_COOKIE_SECURE=False)
        with connect() as db:
            for table in ("discord_raid_posts","discord_baseline","discord_seen","discord_config","raid_role_visibility","guild_view_data","guild_view_visibility","item_catalog","ginvite_crafters","recipe_visibility","recipe_catalog","ginvite_rosters","ginvite_visibility","personal_feeds","hidden_events","members","guild_keys","guilds","users","attempts","snapshots"):
                db.execute("DELETE FROM "+table)
            db.execute("INSERT INTO users(id,username,password,admin) VALUES (1,'leader',?,1)",(generate_password_hash("test-password-123"),))
            db.execute("INSERT INTO guilds(id,realm,name,owner,approved,visibility,calendar,names,statuses) VALUES ('g1','Forever','Guild A',1,1,'public',1,1,1)")
            db.execute("INSERT INTO guilds(id,realm,name,owner,approved,visibility,calendar) VALUES ('g2','Forever','Guild B',1,1,'private',1)")
            import hashlib
            for key,kind in (("upload-key","upload"),("read-key","calendar")):
                db.execute("INSERT INTO guild_keys(guild_id,digest,kind,label,created) VALUES ('g1',?,?,?,0)",(hashlib.sha256(key.encode()).hexdigest(),kind,kind))
        self.c=app.test_client()
        self.payload=dict(schemaVersion=1,guild="Guild A",realm="Forever",exportedAt=int(time.time()),events=[dict(id="1",title="Test raid",startTime="2099-12-11T20:00:00",description="Test",participantsComplete=True,participants=[dict(name="Testmage",status=6,level=60,**{"class":"MAGE"})])])
    def upload(self,key="upload-key",payload=None):
        return self.c.post("/api/v1/sync/calendar",json=payload or self.payload,headers={"Authorization":"Bearer "+key})
    def login(self):
        r=self.c.get("/login")
        csrf=re.search(r'name="csrf" value="([^"]+)"',r.get_data(as_text=True)).group(1)
        self.assertEqual(self.c.post("/login",data=dict(csrf=csrf,username="leader",password="test-password-123")).status_code,302)
    def test_scoped_upload_and_public_redaction(self):
        self.assertEqual(self.upload("wrong").status_code,401)
        self.assertEqual(self.upload("read-key").status_code,401)
        self.assertEqual(self.upload(payload=dict(self.payload,guild="Guild B")).status_code,403)
        self.assertEqual(self.upload().status_code,200)
        self.assertFalse(self.upload().json["accepted"])
        self.assertEqual(self.c.get("/api/v1/guilds/g2/events").status_code,404)
        self.assertEqual(self.c.get("/guild/g2/calendar.ics").status_code,404)
        self.assertIn("Testmage",self.c.get("/guild/g1").get_data(as_text=True))
        self.assertIn("Test raid",self.c.get("/guild/g1/calendar.ics").get_data(as_text=True))
        with connect() as db: db.execute("UPDATE guilds SET names=0 WHERE id='g1'")
        self.assertNotIn("Testmage",self.c.get("/api/v1/guilds/g1/events").get_data(as_text=True))
        with connect() as db: db.execute("INSERT INTO hidden_events VALUES ('g1','1')")
        self.assertNotIn("Test raid",self.c.get("/guild/g1/calendar.ics").get_data(as_text=True))
    def test_login_settings_and_csrf(self):
        self.assertEqual(self.c.get("/guild/g1/settings").status_code,404)
        self.login()
        self.assertEqual(self.c.get("/dashboard").status_code,200)
        self.assertEqual(self.c.get("/account").status_code,200)
        self.assertEqual(self.c.get("/guild/g1/settings").status_code,200)
        self.assertEqual(self.c.post("/guild/g1/keys",data={"kind":"upload"}).status_code,400)
    def test_ginvite_scoping_and_visibility(self):
        data=dict(schemaVersion=1,guild="Guild A",realm="Forever",exportedAt=int(time.time()),characters=[dict(name="Example",level=60,role="TH",specialization="Protection",private="must-not-store")])
        def send(key,payload):
            return self.c.post("/api/v1/sync/ginvite",json=payload,headers={"Authorization":"Bearer "+key})
        self.assertEqual(send("read-key",data).status_code,401)
        self.assertEqual(send("upload-key",dict(data,guild="Guild B")).status_code,403)
        self.assertEqual(send("upload-key",dict(data,characters=[dict(name="Bad",level=999)])).status_code,400)
        self.assertTrue(send("upload-key",data).json["accepted"])
        self.assertFalse(send("upload-key",data).json["accepted"])
        self.assertEqual(self.c.get("/guild/g1/roster").status_code,404)
        with connect() as db:
            row=db.execute("SELECT payload FROM ginvite_rosters WHERE guild_id='g1'").fetchone()
            self.assertNotIn("must-not-store",row[0])
            db.execute("INSERT INTO ginvite_visibility VALUES ('g1',1)")
        self.assertIn("Example",self.c.get("/guild/g1/roster").get_data(as_text=True))
        self.assertEqual(self.c.get("/guild/g2/roster").status_code,404)
        with connect() as db: db.execute("UPDATE guild_keys SET revoked=1")
        self.assertEqual(send("upload-key",data).status_code,401)
    def test_recipe_import_search_visibility_and_staleness(self):
        stamp=int(time.time())
        c=dict(name="Crafter",updatedAt=stamp,professions=[dict(professionId=186,name="Mining",skill=300,maxSkill=300,recipes=[dict(spellId=2657,itemId=2840),dict(spellId=2657,itemId=2840)])])
        data=dict(schemaVersion=1,guild="Guild A",realm="Forever",exportedAt=stamp,characters=[dict(name="Crafter",level=60)],crafters=[c])
        def send(payload,key="upload-key"):
            return self.c.post("/api/v1/sync/ginvite",json=payload,headers={"Authorization":"Bearer "+key})
        self.assertEqual(send(data,"read-key").status_code,401)
        self.assertEqual(send(dict(data,guild="Guild B")).status_code,403)
        # Existing old client snapshot with same timestamp must not block recipe import.
        old=dict(data); old.pop("crafters")
        self.assertTrue(send(old).json["accepted"])
        self.assertTrue(send(data).json["accepted"])
        self.assertEqual(send(data).json["updatedCrafters"],0)
        self.assertEqual(send(dict(data,crafters=[dict(c,updatedAt=stamp-1,professions=[])])).json["updatedCrafters"],0)
        self.assertEqual(self.c.get("/guild/g1/recipes").status_code,404)
        with connect() as db:
            db.execute("INSERT INTO recipe_visibility VALUES ('g1',1)")
            db.execute("INSERT INTO recipe_catalog VALUES (2657,2840,'Kupfer verhütten','Smelt Copper','mining')")
        page=self.c.get("/guild/g1/recipes?q=kupfer&profession=186")
        self.assertEqual(page.status_code,200)
        self.assertIn("Kupfer verhütten",page.get_data(as_text=True))
        self.assertIn("Crafter",page.get_data(as_text=True))
        self.assertNotIn("Kupfer verhütten",self.c.get("/guild/g1/recipes?q=unmatched").get_data(as_text=True))
        self.assertIn("Kupfer verhütten",self.c.get("/guild/g1/recipes?q=Smelt").get_data(as_text=True))
        self.assertEqual(self.c.get("/guild/g2/recipes").status_code,404)
        with connect() as db: db.execute("UPDATE guilds SET visibility='private' WHERE id='g1'")
        self.assertEqual(self.c.get("/guild/g1/recipes").status_code,404)
    def test_extended_views_and_assets(self):
        stamp=int(time.time())
        data=dict(schemaVersion=1,guild="Guild A",realm="Forever",exportedAt=stamp,characters=[dict(name="Example",level=60)],guildViews={"wishlist":[dict(title="Wunschitem",character="Example",detail="",timestamp=stamp,itemId=2840,classToken="",value=0,private="discard")]})
        def send(payload,key="upload-key"):
            return self.c.post("/api/v1/sync/ginvite",json=payload,headers={"Authorization":"Bearer "+key})
        self.assertEqual(send(data,"read-key").status_code,401)
        self.assertEqual(send(dict(data,guild="Guild B")).status_code,403)
        self.assertEqual(send(dict(data,guildViews={"private":[]})).status_code,400)
        self.assertTrue(send(data).json["accepted"])
        self.assertEqual(self.c.get("/guild/g1/modules/wishlist").status_code,404)
        with connect() as db:
            db.execute("INSERT INTO guild_view_visibility VALUES ('g1','wishlist',1)")
            db.execute("INSERT INTO item_catalog VALUES (2840,'Kupferbarren','Copper Bar','inv_ingot_02',1)")
            self.assertNotIn("discard",db.execute("SELECT payload FROM guild_view_data").fetchone()[0])
        page=self.c.get("/guild/g1/modules/wishlist?q=kupfer")
        self.assertEqual(page.status_code,200)
        self.assertIn("Kupferbarren",page.get_data(as_text=True))
        self.assertIn("/assets/wow/inv_ingot_02.jpg",page.get_data(as_text=True))
        self.assertEqual(self.c.get("/assets/wow/inv_ingot_02.jpg").status_code,200)
        self.assertEqual(self.c.get("/assets/wow/classicon_mage.jpg").status_code,200)
        self.assertEqual(self.c.get("/assets/wow/arbitrary.jpg").status_code,404)
        self.assertEqual(self.c.get("/guild/g2/modules/wishlist").status_code,404)
        self.assertEqual(self.c.get("/guild/g1/overview").status_code,200)
        self.upload()
        self.assertIn("Test raid",self.c.get("/guild/g1/month?month=2099-12").get_data(as_text=True))
        self.login()
        self.assertEqual(self.c.get("/guild/g1/settings").status_code,200)
        self.assertEqual(self.c.get("/guild/g1/modules/achievements").status_code,200)
    def test_discord_settings_and_main_links(self):
        stamp=int(time.time())
        payload=dict(schemaVersion=1,guild="Guild A",realm="Forever",exportedAt=stamp,characters=[dict(name="Main",level=60,role="T"),dict(name="Twink",role="HD")])
        def send(p):
            return self.c.post("/api/v1/sync/ginvite",json=p,headers={"Authorization":"Bearer upload-key"})
        self.assertTrue(send(payload).json["accepted"])
        payload["characters"][0].update(main="",classToken="WARRIOR")
        payload["characters"][1].update(main="Main",classToken="PRIEST")
        self.assertTrue(send(payload).json["accepted"])
        self.assertFalse(send(payload).json["accepted"])
        self.assertEqual(self.c.get("/guild/g1/roster").status_code,404)
        self.login()
        view=self.c.get("/guild/g1/roster").get_data(as_text=True)
        self.assertIn("twink-row",view)
        self.assertIn("classicon_priest",view)
        self.assertIn("Heiler",view)
        self.assertIn("Tank",view)
        with self.c.session_transaction() as s:csrf=s["csrf"]
        server="123456789012345678"
        channel="223456789012345678"
        self.assertEqual(self.c.post("/guild/g1/discord",data=dict(csrf=csrf,action="bind",server_id=server)).status_code,302)
        self.assertEqual(self.c.post("/guild/g2/discord",data=dict(csrf=csrf,action="bind",server_id=server)).status_code,409)
        self.assertEqual(self.c.post("/guild/g1/discord",data=dict(csrf=csrf,enabled="on",news_channel=channel,raid_channel=channel,recipe_channel=channel,event_news="on",participant_names="on")).status_code,302)
        self.assertEqual(self.c.post("/guild/g1/discord",data=dict(enabled="on")).status_code,400)
        with connect() as db:
            d=db.execute("SELECT server_id,enabled,news_channel FROM discord_config WHERE guild_id='g1'").fetchone()
            self.assertEqual(d,(server,1,channel))
    def test_personal_feed(self):
        self.upload()
        self.login()
        self.c.get("/guild/g1")
        with self.c.session_transaction() as s: csrf=s["csrf"]
        r=self.c.post("/guild/g1/personal-calendar",data={"csrf":csrf,"character":"Testmage"})
        self.assertEqual(r.status_code,200)
        path=re.search(r'(/personal-calendar/gsp_[A-Za-z0-9_-]+\.ics)',r.get_data(as_text=True)).group(1)
        self.assertIn("Test raid",self.c.get(path).get_data(as_text=True))
        with connect() as db: db.execute("UPDATE guilds SET statuses=0 WHERE id='g1'")
        self.assertEqual(self.c.get(path).status_code,404)

if __name__=="__main__": unittest.main()
