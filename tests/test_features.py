import unittest
from discord_support import recipe_question,rank_recipes,snowflake
from characters import group_characters,role_labels

class FeatureTests(unittest.TestCase):
    def test_questions(self):
        self.assertEqual(recipe_question("Wer kann arkanitbarren?"),"arkanitbarren")
        self.assertEqual(recipe_question("Wer stellt Runenstofftasche her?"),"Runenstofftasche")
        self.assertIsNone(recipe_question("Heute Raid?"))
        self.assertEqual(recipe_question("Who can arcanite bar?"),"arcanite bar")
        r=dict(name="Arkanitbarren",english="Arcanite Bar",itemName="Arkanitbarren",itemEnglish="Arcanite Bar",spellId=17187,itemId=12360,crafters=[{"name":"Example"}])
        self.assertEqual(rank_recipes([r],"arkanitbarren"),[r])
        self.assertEqual(rank_recipes([r],"arkanitbaren"),[r])
        self.assertEqual(rank_recipes([r],"12360"),[r])
        self.assertEqual(rank_recipes([r],"not-a-recipe"),[])
        self.assertFalse(snowflake("https://example.com"))
        self.assertTrue(snowflake("123456789012345678"))
    def test_grouping(self):
        people=[dict(name="Main"),dict(name="Twink",main="main"),dict(name="Alt",main="Twink"),dict(name="CycleA",main="CycleB"),dict(name="CycleB",main="CycleA"),dict(name="Unknown",main="Missing")]
        groups=group_characters(people)
        m=next(g for g in groups if g["main"]["name"]=="Main")
        self.assertEqual([x["name"] for x in m["twinks"]],["Alt","Twink"])
        self.assertEqual(sum(1+len(g["twinks"]) for g in groups),len(people))
        self.assertEqual(role_labels("TH"),["Tank","Heiler"])

    def test_raid_embed_limits(self):
        # The bot's rendering path is exercised without connecting to Discord.
        from discord_bot import raid_embed
        e=dict(id="1",title="Test",startTime="2099-12-11T20:00:00",participantsComplete=True,participants=[dict(name=f"Character {i} "+"x"*90,status=i%9) for i in range(1000)])
        c=dict(guild_id="g1",timezone="Europe/Berlin",participant_names=1)
        embed=raid_embed(e,c,{})
        self.assertLessEqual(len(embed),6000)
        self.assertTrue(all(len(f.value)<=1024 for f in embed.fields))
        c["participant_names"]=0
        self.assertNotIn("Character",str(raid_embed(e,c,{}).to_dict()))
