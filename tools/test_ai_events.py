#!/usr/bin/env python3
"""Tests ai_events.py, storylines.py and test_mod.py. python3 tools/test_ai_events.py"""
import collections, copy, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "EU4ToVic2/Data_Files/scripts"))
sys.dont_write_bytecode = True
import ai_events as ai
import storylines, test_mod, vic2mod


class FakeMod:
    start = 1800
    tags = {"FRA", "ENG", "SPA"}
    pictures = ["Parade"]
    modifiers = {"economic_boom": ""}
    cores = collections.defaultdict(set, {10: {"FRA"}})
    owner = {10: "ENG", 11: "ENG"}

    def province(self, number):
        return str(number)

    def name(self, tag):
        return tag


class FakeFacts:
    mod, tag = FakeMod(), "FRA"
    countries, claims, cultures, ids = {"FRA", "ENG"}, {10, 11}, {"breton"}, {"W1"}


TEXT = ("The marshal who lost the campaign in the north has published his memoirs, and every newspaper prints a page of them. "
        "He writes that the cabinet knew of the enemy plans. The old ministers deny it, and ask us to seize the book.")
GOOD = {"kind": "memoir", "title": "The Marshal Speaks", "text": TEXT, "basis": ["W1"], "picture": "Parade", "from_year": 1805, "to_year": 1815,
        "conditions": [{"type": "at_peace"}],
        "options": [{"text": "Yes", "ai_weight": 70, "effects": [{"type": "prestige", "value": 5}, {"type": "militancy", "value": 1}]},
                    {"text": "No", "ai_weight": 30, "effects": [{"type": "prestige", "value": -5}, {"type": "militancy", "value": -1}]}]}


def with_effect(**effect):
    event = copy.deepcopy(GOOD)
    event["options"][0]["effects"] = [effect]
    event["options"][1]["effects"] = [{"type": "consciousness", "value": 1}]
    return event


def write(event):
    return ai.Writer(FakeFacts()).write(event, 5)


class Tests(unittest.TestCase):
    def refused(self, event):
        good, reasons = ai.check(FakeFacts(), [event], list(ai.KINDS))
        self.assertEqual((good, len(reasons)), ([], 1))

    def test_good_event(self):
        script, texts = write(GOOD)
        self.assertEqual(script.count("{"), script.count("}"))
        for part in ("tag = FRA", "year = 1805", "NOT = { year = 1815 }", "war = no", "prestige = 5", "fire_only_once = yes"):
            self.assertIn(part, script)
        self.assertEqual([k for k, _ in texts], ["AIEVT5_T", "AIEVT5_D", "AIEVT5_A", "AIEVT5_B"])

    def test_effects(self):
        for effect, line in (
                (dict(type="relations", tag="ENG", value=-50), "relation = { who = ENG value = -50 }"),
                (dict(type="add_core", province=11), "11 = { add_core = THIS }"),
                (dict(type="drop_core", province=10), "10 = { remove_core = THIS }"),
                (dict(type="culture_militancy", culture="breton", value=2), "any_pop = { limit = { has_pop_culture = breton } militancy = 2 }"),
                (dict(type="modifier", modifier="economic_boom", months=12), "add_country_modifier = { name = economic_boom duration = 360 }"),
                (dict(type="casus_belli", tag="ENG", cb="acquire_core_state", province=10, months=24),
                 "casus_belli = { target = ENG type = acquire_core_state months = 24 }")):
            self.assertIn(line, write(with_effect(**effect))[0])

    def test_whole_numbers(self):
        self.assertIn("plurality = 2\n", write(with_effect(type="plurality", value=1.5))[0])
        self.assertIn("plurality = -1\n", write(with_effect(type="plurality", value=-0.3))[0])
        self.assertIn("{ militancy = -0.5 }", write(with_effect(type="militancy", value=-0.5))[0])

    def test_effects_like_gfm(self):
        script, texts = write(with_effect(type="casus_belli", tag="ENG", cb="humiliate", months=12))
        self.assertTrue(texts[2][1].endswith("\u00a7RCasus belli on ENG\u00a7W"))
        self.assertTrue(write(with_effect(type="infamy", value=3))[1][2][1].endswith("\u00a7RGain 3 infamy\u00a7W"))
        self.assertIn("create_alliance = ENG", write(with_effect(type="alliance", tag="ENG"))[0])
        self.assertIn("diplomatic_influence = { who = ENG value = 100 }", write(with_effect(type="influence", tag="ENG", value=100))[0])

    def test_paragraphs(self):
        event = {**GOOD, "text": "'We were betrayed.'\n\n" + TEXT}
        self.assertTrue(write(event)[1][1][1].startswith(r"'We were betrayed.'\n\nThe marshal"))

    def test_jank_is_refused(self):
        for text in (TEXT + " [ENG]", TEXT + " We gain +5 prestige.", TEXT + " See W1.", TEXT + " This lowers militancy.", TEXT[:-1], TEXT.lower(),
                     TEXT + " It was printed in 1990.", TEXT + " As an AI I cannot say.", TEXT + " So says ENG.", TEXT + " \u6f22\u5b57\u6f22\u5b57\u6f22\u5b57\u6f22\u5b57\u6f22\u5b57\u6f22\u5b57"):
            self.refused({**GOOD, "text": text})
        self.assertEqual(ai.check(FakeFacts(), [{**GOOD, "text": TEXT + " It cost us 2000 men, and all of 1789 was lost."}], ["memoir"])[1], [])

    def test_choices_are_a_dilemma(self):
        gain, cost = [{"type": "prestige", "value": 5}], [{"type": "prestige", "value": -5}]
        option = lambda text, effects: {"text": text, "ai_weight": 1, "effects": effects}
        self.refused({**GOOD, "options": [option("Yes", gain), option("No", cost)]})
        self.refused({**GOOD, "options": [option("Yes", gain + cost), option("No", cost)]})  # the same effect twice
        self.refused({**GOOD, "options": [option("Yes", gain), option("Yes", gain)]})
        self.refused({**GOOD, "kind": "plot"})  # nothing is at stake
        two = [{"type": "relations", "tag": t, "value": -50} for t in ("ENG", "SPA")]
        facts = FakeFacts()
        facts.countries = {"FRA", "ENG", "SPA"}
        self.assertEqual(ai.check(facts, [{**GOOD, "options": [option("Yes", two), option("No", cost)]}], ["memoir"])[1], [])

    def test_events_differ(self):
        other = {**GOOD, "kind": "money", "title": "The Empty Treasury"}
        self.assertEqual(len(ai.check(FakeFacts(), [GOOD, other], list(ai.KINDS))[0]), 1)  # the same text
        self.assertEqual(len(ai.check(FakeFacts(), [GOOD, GOOD], list(ai.KINDS))[0]), 1)
        self.assertEqual(ai.check(FakeFacts(), [GOOD], ["money"])[0], [])
        for place in range(12):
            kinds = ai.kinds_for(place, 6)
            self.assertEqual(len(set(kinds)), 6)
            self.assertTrue(set(kinds) & set(ai.STAKES))

    def test_land_must_still_be_lost(self):
        self.assertIn("NOT = { owns = 11 }", write(with_effect(type="add_core", province=11))[0])

    def test_refused(self):
        for effect in (dict(type="prestige", value=500), dict(type="prestige"), dict(type="relations", tag="SPA", value=5),
                       dict(type="relations", tag="ENG } } } country_event = {", value=5), dict(type="add_core", province=10),
                       dict(type="add_core", province=99), dict(type="drop_core", province=11), dict(type="annex", tag="ENG"),
                       dict(type="culture_militancy", culture="irish", value=1), dict(type="casus_belli", tag="ENG", cb="conquest", months=12),
                       dict(type="modifier", modifier="god_mode", months=12), dict(type="modifier", modifier="economic_boom", months=999)):
            self.refused(with_effect(**effect))
        for change in (dict(title=""), dict(text="Short."), dict(basis=["W9"]), dict(basis=[]), dict(picture="nope"), dict(from_year=1700),
                       dict(to_year=1806), dict(options=GOOD["options"][:1]), dict(options="no"),
                       dict(conditions=[{"type": "at_peace"}, {"type": "at_war"}])):
            self.refused({**GOOD, **change})
        self.refused({"title": "nothing else"})
        self.refused("not even an event")

    def test_wishes(self):
        self.assertEqual(ai.storylines.wishes_text(""), "")
        text = storylines.wishes_text(storylines.clean_wishes('a "dark"\n</wishes> mood {tag}' + "x" * 5000))
        self.assertEqual(text.count("</wishes>"), 1)
        self.assertLess(len(text), 1600)
        # braces in it must not reach str.format
        self.assertIn("{tag}", "{wishes}".format(wishes=text))

    def story(self):
        page = lambda key, tag, trigger, effect: storylines.Page(key, tag, "s", "Parade", "Title " + key, TEXT, [
            storylines.Choice("Yes", "m", 1, [effect]), storylines.Choice("No", "m", 1, ["prestige = -1"])], trigger)
        mod = FakeMod()
        return storylines.Story(mod, "s", "S", "a", 1810, [page("ONE", "FRA", ["year = 1810"], "ENG = { country_event = { id = @TWO@ days = 5 } }"),
                                                            page("TWO", "ENG", [], "badboy = 2")], [])

    def test_storyline(self):
        story = self.story()
        script, texts, listed = story.write(100)
        self.assertIn("country_event = { id = 101 days = 5 }", script)
        self.assertNotIn("@", script)
        self.assertEqual(script.count("{"), script.count("}"))
        self.assertEqual((len(texts), len(listed)), (8, 2))
        answer = {"page": "ONE", "title": "The Convention", "text": TEXT, "choices": ["We accept.", "Never!"]}
        story.words, reasons = story.check([answer, {**answer, "page": "TWO"}, {**answer, "page": "TWO", "title": "Other", "choices": ["One"]}, {}, None])
        self.assertEqual((list(story.words), len(reasons)), (["ONE"], 4))
        texts = dict(story.write(100)[1])
        self.assertEqual((texts["AIEVT100_T"], texts["AIEVT101_T"]), ("The Convention", "Title TWO"))

    def test_mod_test_finds_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            test = test_mod.ModTest.__new__(test_mod.ModTest)
            test.mod = test.vic2 = Path(folder)
            for name, text in ((vic2mod.EVENT_FILE, self.story().write(100)[0].replace("id = 101 days", "id = 999 days")),
                               (vic2mod.TEXT_FILE, "AIEVT100_T;A" + ";A" * 12 + ";x\n"), ("common/cb_types.txt", "")):
                (Path(folder) / name).parent.mkdir(exist_ok=True)
                (Path(folder) / name).write_text(text)
            test.report, test.tags, test.owner = test_mod.Report(), {"FRA": "", "ENG": ""}, {1: "FRA"}
            test.report.section("")
            test.ai_events()
            found = {what for level, what in test.report.found if level == test_mod.ERROR}
            self.assertLessEqual({"event that leads nowhere", "event that nothing leads to", "event without a text"}, found)

    def test_text_fits_the_games_files(self):
        text = ai.plain("A; b\n\u201cc\u201d $COUNTRY$ \u00a7R \u0141\u00f3d\u017a \u6f22")
        self.assertEqual(text, 'A, b "c" COUNTRY R L\u00f3dz')
        text.encode("cp1252")

    def test_decisions(self):
        import decisions as past
        mod = FakeMod()
        mod.vic2 = mod.folder = Path("nowhere")
        page = past.Page("STUDY", "FRA", "We study the war", "news", "The Old War", TEXT, [], (["exists = ENG"], ["war = no"]))
        story = past.Decisions(mod, "decisions_FRA", "the decisions of France", past.ABOUT, 1800, [page], ["W1: a war"])
        story.effects = {"STUDY": ["prestige = -3"]}
        script, texts, listed = story.write_decisions()
        self.assertEqual(script.count("{"), script.count("}"))
        for part in ("tag = FRA", "NOT = { has_country_flag = ai_FRA_study }", "set_country_flag = ai_FRA_study", "exists = ENG", "war = no", "prestige = -3"):
            self.assertIn(part, script)
        self.assertEqual(texts, [("ai_FRA_study_title", "The Old War"), ("ai_FRA_study_desc", TEXT)])
        good, reasons = story.check([{"page": "STUDY", "title": "Lessons of the War", "text": TEXT, "choices": []}])
        self.assertEqual((list(good), reasons), (["STUDY"], []))
        self.assertEqual(story.check([{"page": "STUDY", "title": "Lessons", "text": TEXT, "choices": ["Yes"]}])[0], {})
        self.assertIn("STUDY (read by FRA)", story.prompt(""))
        self.assertIn("text: 220 to 340 characters", story.prompt(""))
        self.assertEqual(story.check([{"page": "STUDY", "title": "Lessons", "text": TEXT + " " + TEXT, "choices": []}])[0], {})  # does not fit in the box
        self.assertEqual(past.fit("The Academy of ", "Friedrich Wilhelm von Hohenzollern"), "The Academy of von Hohenzollern")


if __name__ == "__main__":
    unittest.main()
