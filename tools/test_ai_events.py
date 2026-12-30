#!/usr/bin/env python3
"""Checks that ai_events.py turns good answers into script and refuses bad ones. python3 tools/test_ai_events.py"""
import collections, copy, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "EU4ToVic2/Data_Files"))
sys.dont_write_bytecode = True
import ai_events as ai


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


GOOD = {"title": "The Veterans", "text": "x" * 200, "basis": ["W1"], "picture": "Parade", "from_year": 1805, "to_year": 1815,
        "conditions": [{"type": "at_peace"}],
        "options": [{"text": "Yes", "ai_weight": 70, "effects": [{"type": "prestige", "value": 5}]},
                    {"text": "No", "ai_weight": 30, "effects": [{"type": "militancy", "value": 1}]}]}


def with_effect(**effect):
    event = copy.deepcopy(GOOD)
    event["options"][0]["effects"] = [effect]
    return event


def write(event):
    return ai.Writer(FakeFacts()).write(event, 5)


class Tests(unittest.TestCase):
    def refused(self, event):
        good, reasons = ai.check(FakeFacts(), [event])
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

    def test_land_must_still_be_lost(self):
        self.assertIn("NOT = { owns = 11 }", write(with_effect(type="add_core", province=11))[0])

    def test_refused(self):
        for effect in (dict(type="prestige", value=500), dict(type="prestige"), dict(type="relations", tag="SPA", value=5),
                       dict(type="relations", tag="ENG } } } country_event = {", value=5), dict(type="add_core", province=10),
                       dict(type="add_core", province=99), dict(type="drop_core", province=11), dict(type="annex", tag="ENG"),
                       dict(type="culture_militancy", culture="irish", value=1), dict(type="casus_belli", tag="ENG", cb="conquest", months=12),
                       dict(type="modifier", modifier="god_mode", months=12), dict(type="modifier", modifier="economic_boom", months=999)):
            self.refused(with_effect(**effect))
        for change in (dict(title=""), dict(text="short"), dict(basis=["W9"]), dict(basis=[]), dict(picture="nope"), dict(from_year=1700),
                       dict(to_year=1806), dict(options=GOOD["options"][:1]), dict(options="no"),
                       dict(conditions=[{"type": "at_peace"}, {"type": "at_war"}])):
            self.refused({**GOOD, **change})
        self.refused({"title": "nothing else"})
        self.refused("not even an event")

    def test_text_fits_the_games_files(self):
        text = ai.plain("A; b\n\u201cc\u201d $COUNTRY$ \u00a7R \u0141\u00f3d\u017a \u6f22")
        self.assertEqual(text, 'A, b "c" COUNTRY R L\u00f3dz')
        text.encode("cp1252")


if __name__ == "__main__":
    unittest.main()
