"""The decisions of ai_events.py: what a country can still do about its EU4 past.

Which rulers and wars they name and every effect are decided here. Claude only writes the words, and each decision has
built-in ones for when it does not.
"""
import collections, re

from storylines import Page, Story, inside, treasury
from vic2mod import as_date, plain, readable, year

ABOUT = ("They are read in the list of political decisions, one by one and in any order. A text says what would be done and why some want it. "
         "They have no choices: leave \"choices\" empty.")
LONGEST = 370  # characters that fit in the game's box
PICTURES = {"REMEMBER": "niederwald_denkmal", "STUDY": "das_zivilgesetzbuch", "ACADEMY": "pass_folkskolereformen", "PRESS": "ems_dispatch",
            "BURY": "law_of_guarantees", "COMRADES": "die_wacht_am_rhein"}


class Decisions(Story):
    def prompt(self, wishes):
        return re.sub(r"text: 300 to 750 characters, whole sentences\..*", "text: 220 to 340 characters, whole sentences.", super().prompt(wishes))

    def check(self, answers):
        good, reasons = super().check(answers)
        for key in [k for k, a in good.items() if len(plain(a["text"])) > LONGEST]:
            reasons.append(f"{key}: text has {len(plain(good.pop(key)['text']))} characters, 340 fit")
        return good, reasons

    def picture(self, key):
        there = any((base / f"gfx/pictures/decisions/{PICTURES[key]}.dds").exists() for base in (self.mod.vic2, self.mod.folder))
        return [f'\t\tpicture = "{PICTURES[key]}"'] if there else []

    def write_decisions(self):
        """(script, [(key, text)], [line for the list])"""
        scripts, texts, listed = [f"\t# {plain(self.mod.name(self.pages[0].tag))}"], [], []
        for page in self.pages:
            words = self.words.get(page.key)
            title, text = (words["title"], words["text"]) if words else (page.title, page.text)
            key = f"ai_{page.tag}_{page.key.lower()}"
            texts += [(key + "_title", plain(title)), (key + "_desc", readable(text, 1, 2000, "text"))]
            visible, allowed = page.trigger
            scripts += [f"\t{key} = {{", *self.picture(page.key), "\t\tpotential = {", f"\t\t\ttag = {page.tag}", f"\t\t\tNOT = {{ has_country_flag = {key} }}"]
            scripts += [f"\t\t\t{t}" for t in visible] + ["\t\t}", "\t\tallow = {"] + [f"\t\t\t{t}" for t in allowed] + ["\t\t}", "\t\teffect = {", f"\t\t\tset_country_flag = {key}"]
            scripts += [f"\t\t\t{e}" for e in self.effects[page.key]] + ["\t\t}", "\t\tai_will_do = { factor = 1 }", "\t}", ""]
            listed.append(f"decision  {page.tag}  {plain(title)}")
        return "\n".join(scripts), texts, listed


def fit(before, name, limit=38):
    """A title with a name in it. If it gets too long, only the last part of the name."""
    parts = name.split()
    while len(before + " ".join(parts)) > limit and len(parts) > 1:
        parts = parts[1:]
    return (before + " ".join(parts))[:limit + 10]


class Past:
    """The rulers, wars, enemies and friends of a country, from the digest"""

    def __init__(self, mod, facts):
        self.mod, self.tag = mod, facts.tag
        self.wars, self.enemies, self.friends = [], collections.Counter(), collections.Counter()
        self.last_war, now = {}, as_date(mod.digest["end_date"])
        for war in mod.digest["wars"]:
            for side, other in (("attackers", "defenders"), ("defenders", "attackers")):
                us = next((t for t in war[side] if facts.is_us(t, war["end"])), None)
                if us is None:
                    continue
                weight = 1 / (1 + (now[0] - year(war["end"])) / 60)
                for tags, count in ((war[other], self.enemies), (war[side], self.friends)):
                    for old in tags:
                        tag = mod.digest["countries"].get(old, {}).get("vic2")
                        if tag in mod.lands and tag != self.tag and mod.overlord.get(tag) != self.tag and mod.overlord.get(self.tag) != tag:
                            main = old in (war["original_attacker"], war["original_defender"])
                            count[tag] += weight * (2 if main else 1)
                            if count is self.enemies:
                                self.last_war[tag] = max(self.last_war.get(tag, 0), year(war["end"]))
                battle = war.get("land_battle")
                fought = battle and us in (battle["attacker"], battle["defender"])
                self.wars.append({"name": war["name"], "from": year(war["start"]), "to": year(war["end"]), "won": war["outcome"] == side,
                                  "score": weight * (1 + war["losses"].get(us, 0) / 10000 + 5 * bool(fought)), "battle": battle if fought else None,
                                  "ours": "attack" if fought and battle["attacker"] == us else "defend", "dead": war["losses"].get(us, 0)})
                break
        self.wars.sort(key=lambda w: -w["score"])
        rulers = facts.source.get("rulers", [])
        start, reigns = as_date(mod.digest["start_date"]), []
        for (since, name, house), following in zip(rulers, rulers[1:]):  # the last one still rules
            if house and as_date(following[0]) > start and re.fullmatch(r"[^\W\d_][\w .,'-]+", name):
                reigns.append({"name": name, "house": house, "from": year(since), "to": year(following[0])})
        old = lambda r: 1 + (now[0] - r["to"]) / 150
        won = lambda r: sum(w["won"] and r["from"] <= w["to"] <= r["to"] for w in self.wars)
        self.ruler = max(reigns, key=lambda r: (3 * won(r) + (r["to"] - r["from"]) / 10) / old(r), default=None)
        self.rival = next((t for t, _ in self.enemies.most_common() if self.friends[t] < self.enemies[t] and t not in mod.allies[self.tag]), None)
        self.friend = next((t for t, _ in self.friends.most_common() if t != self.rival and self.enemies[t] < self.friends[t]), None)


def decisions(mod, facts):
    past, tag = Past(mod, facts), facts.tag
    pages, effects = [], {}
    cost = lambda share: treasury(mod, tag, share)
    pay = lambda share: [f"money = {cost(share)}", "war = no"]

    def decision(key, situation, picture, title, text, what, visible=(), allowed=("war = no",)):
        pages.append(Page(key, tag, situation, picture, title, text, [], (list(visible), list(allowed))))
        effects[key] = what

    war = past.wars[0] if past.wars else None
    if war:
        when = f"{war['from']}-{war['to']}" if war["from"] != war["to"] else str(war["to"])
        battle, result = war["battle"], "won" if war["won"] else "did not win"
        if battle:
            general, dead = battle[war["ours"] + "ing_commander"], battle[war["ours"] + "er_losses"]
            victory = battle["attacker_won"] == (war["ours"] == "attack")
            place = f"{battle['name']}{', where ' + general + ' led our men,' if general else ''}"
            recent = mod.start - year(battle["date"]) < 45
            tell = f"The veterans of {place} are among us still, and too many of them beg" if recent else \
                   f"Nobody is left who fought at {place}"
            poorest = "the poorest of them" if recent else "the veterans of later wars"
            decision("REMEMBER", f"A yearly day of remembrance for the battle of {battle['name']} in {year(battle['date'])}, which we {'won' if victory else 'lost'}, "
                                 f"in the {war['name']} ({when}). Costs money, gives prestige, calms the people a little.", "Oldsoldiers",
                     fit("Remember ", battle["name"]),
                     f"{tell}. We {'won' if victory else 'lost'} that day in {year(battle['date'])}, and {dead:,} of ours never came back. "
                     f"A society of officers asks for a day in the calendar and a soup kitchen for {poorest}.",
                     [f"treasury = -{cost(0.3)}", "prestige = 5", "any_pop = { militancy = -0.2 }"], (), pay(0.4))
        decision("STUDY", f"The general staff studies the {war['name']} ({when}), which we {result}, and publishes what it finds. Costs prestige, gives knowledge, people begin to think.",
                 "Military_reform", "The Lessons of the Old War",
                 f"Nobody has ever written down without flattery how the {war['name']} was fought. We {result} it, and the staff believes that luck had more to do with it "
                 "than the paintings admit. Six officers want to open the archives and name the mistakes. Several old families have asked to see the report first.",
                 ["prestige = -3", "research_points = 500", "any_pop = { consciousness = 0.2 }"])
    if past.ruler:
        ruler = past.ruler
        who = f"{ruler['name']} of the house {ruler['house']}"
        decision("ACADEMY", f"An academy in the name of {who}, who ruled {ruler['from']}-{ruler['to']}. Costs much money, gives knowledge and prestige.", "School",
                 fit("The Academy of ", ruler["name"]),
                 f"{who} ruled from {ruler['from']} to {ruler['to']}. The learned societies propose an academy under this name, with a library, an observatory and places "
                 "for gifted sons of poor families. The architects have already drawn columns. The minister of finance has already crossed out most of them.",
                 [f"treasury = -{cost(0.8)}", "research_points = 1000", "prestige = 5"], (), pay(1))
    if past.rival:
        rival, them = past.rival, inside(mod.name(past.rival))
        settled, last = f"ai_{tag}_settled", past.last_war[past.rival]
        there = [f"exists = {rival}", f"NOT = {{ has_country_flag = {settled} }}"]
        peace = ["war = no", f"NOT = {{ alliance_with = {rival} }}", f"NOT = {{ truce_with = {rival} }}"]
        seen = ("and many who fought in it still serve" if mod.start - last < 30 else "and nobody under arms today has seen it")
        decision("PRESS", f"We hold our old quarrels against {them} publicly, whom we last fought in the war that ended in {last}. Ruins relations, gives a reason for war for two "
                          "years and prestige, angers nobody at home. Rules out the reconciliation.", "publishers", "The Old Account",
                 f"Since our last war with {them}, which ended in {last}, the foreign ministry has kept a file that no minister wanted to open: broken treaties, unpaid "
                 "ransoms, the names of burned villages. If it is printed, every newspaper will take its side, and no ambassador will be able to explain it away.",
                 [f"set_country_flag = {settled}", "prestige = 5", f"relation = {{ who = {rival} value = -100 }}", f"casus_belli = {{ target = {rival} type = humiliate months = 24 }}"],
                 there, peace)
        decision("BURY", f"We offer {them}, whom we last fought in the war that ended in {last}, to bury the old quarrels for good. Improves relations much, costs prestige, calms the people. "
                         "Rules out publishing the old quarrels.", "treaty", "An End to Old Quarrels",
                 f"The last war between us and {them} ended in {last}, {seen}. Merchants on both sides ask why their goods still pay for it. The foreign minister wants "
                 "to come home with a treaty. The officers' clubs have promised to turn his portrait to the wall.",
                 [f"set_country_flag = {settled}", "prestige = -5", f"relation = {{ who = {rival} value = 100 }}", "any_pop = { militancy = -0.3 }"], there, peace)
    if past.friend:
        friend, them = past.friend, inside(mod.name(past.friend))
        decision("COMRADES", f"We invite {them}, whose soldiers once fought at our side, to a great manoeuvre. Costs money, improves relations.", "Parade", "Old Comrades in Arms",
                 f"The soldiers of {them} have stood beside ours, and the songs of both armies still mention it, though the diplomats have forgotten. The war ministry "
                 "wants to invite their regiments to the autumn manoeuvres, with a common dinner and a sham battle that nobody is to lose.",
                 [f"treasury = -{cost(0.3)}", f"relation = {{ who = {friend} value = 60 }}"], [f"exists = {friend}"], pay(0.4) + [f"NOT = {{ war_with = {friend} }}"])
    if len(pages) < 2:
        return None
    story = Decisions(mod, f"decisions_{tag}", f"the decisions of {mod.name(tag)} about its past", ABOUT, mod.start, pages, facts.lines)
    story.effects = effects
    return story
