#!/usr/bin/env python3
"""The American Republic for Victoria 2: a government whose elections can't be called, and come every four years.

Writes it twice: as a submod of the Greater Flavor Mod (into Victoria 2's mod folder), and into the converter's data for GFM and for
the vanilla game (american_republic in configurables and configurables/GFM). make_gfm.py runs it. The submod is built from GFM alone.

How it works: a government with "election = no" has its Hold Election button switched off by the game, but a campaign started by an event
never ends there: nobody counts the votes. While a campaign runs the button is off under any government. So there are two governments of the
same name. An event changes to the one with elections and starts the campaign, on a fixed date, and another changes back once it's over.
Whatever the mods ask of a democracy has to be true of this government as well, so every condition "government = democracy" is widened.
"""
import re, shutil, sys
from pdx import *

SUBMOD = "GFM_American_Republic"  # no spaces: the game ignores a mod it can't find by the name it is given
GOV = "american_republic"
CAMPAIGN = GOV + "_campaign"  # its twin while a campaign runs
MARK = "american republic - made by tools/make_american_republic.py"
TERM = "american_presidential_term"
# the campaign takes half a year: it starts in May, and the vote is in November
MONTH, TERM_DAYS = 4, 1300
NATIONS = {"USA - USA": True, "CSA - CSA": True, "CAL - Californian Republic": True}  # start with it in GFM
CONDITION = {"trigger", "limit", "potential", "allow", "modifier", "ai_chance", "ai_will_do", "mean_time_to_happen", "can_use", "spawn_chance",
             "movement_effect", "will_rise", "defect_delay", "group", "promote_to", "country_migration_target", "migration_target", "possible"}
EFFECT = {"option", "immediate", "effect", "demands_enforced_effect", "on_execute", "on_add", "on_po_accepted", "siege_won_effect"}
TOKEN = re.compile(r'#[^\n]*|"[^"]*"|[{}=]|[^\s{}="#]+')


def widen(t):
    """conditions about democracies include the new government; rebels treat it like a democracy"""
    tk = list(TOKEN.finditer(t))
    tk = [m for m in tk if not m[0].startswith("#")]
    stack, out, last = [], [], 0
    for i, m in enumerate(tk):
        x = m[0]
        if x == "{":
            stack.append(tk[i - 2][0] if i > 1 and tk[i - 1][0] == "=" else "")
        elif x == "}":
            if stack:
                stack.pop()
        elif i + 2 < len(tk) and tk[i + 1][0] == "=":
            if x == "government" and tk[i + 2][0] == "democracy":
                near = next((s for s in reversed(stack) if s in CONDITION or s in EFFECT), None)
                if near in CONDITION and not (i + 5 < len(tk) and tk[i + 3][0] == "government" and tk[i + 5][0] == GOV):
                    out += [t[last:m.start()], f"OR = {{ government = democracy government = {GOV} government = {CAMPAIGN} }}"]
                    last = tk[i + 2].end()
            elif x == "democracy" and stack and stack[-1] == "government":  # what rebels turn each government into
                out += [t[last:m.start()], f"{GOV} = {tk[i + 2][0]}\n\t\t{CAMPAIGN} = {tk[i + 2][0]}\n\t\t"]
                last = m.start()
    return "".join(out) + t[last:]


def governments(t):
    radical = "radical" if re.search(r"\bradical\s*=\s*yes", t) else "anarcho_liberal"
    out = f"\n\n# {MARK}\n# the second one is for the months of a campaign, see the events\n"
    for name, election in ((GOV, "election = no"), (CAMPAIGN, "election = yes\n\tduration = 48")):
        out += f"""{name} = {{
	liberal = yes
	socialist = yes
	conservative = yes
	reactionary = yes
	communist = yes
	{radical} = yes
	fascist = yes

	{election}
	appoint_ruling_party = no
	flagType = republic
}}
"""
    return t.rstrip() + out


def modifier(t):
    return t.rstrip() + f"\n\n# {MARK}\n{TERM} = {{\n\ticon = 17\n}}\n"


# in 1836 the USA has had its election of 1832
HISTORIC = "\t\tOR = { year = 1832 NOT = { tag = USA } } # 1828, 1832, 1836...\n"
EVENTS = f"""# {MARK}
# The election of the president: every four years, on a date nobody can change.
country_event = {{
	id = 1776100
	title = "EVTNAME1776100"
	desc = "EVTDESC1776100"
	picture = "PICTURE"

	trigger = {{
		government = {GOV}
		month = {MONTH}
		NOT = {{ month = {MONTH + 1} }}
		NOT = {{ has_country_modifier = {TERM} }}
HISTORIC	}}

	mean_time_to_happen = {{ days = 1 }}

	option = {{
		name = "EVTOPTA1776100"
		add_country_modifier = {{ name = {TERM} duration = {TERM_DAYS} }}
		set_country_flag = american_constitution
		government = {CAMPAIGN}
		election = yes
		country_event = {{ id = 1776102 days = 185 }} # the day after the result: six months from the start of May are 184 days
	}}
}}

# The votes are counted. The game looks at the triggers once a month, which is only for the case that the one above got lost.
country_event = {{
	id = 1776102
	title = "EVTNAME1776102"
	desc = "EVTDESC1776102"
	picture = "PICTURE"

	trigger = {{
		government = {CAMPAIGN}
		election = no
	}}

	mean_time_to_happen = {{ days = 1 }}

	option = {{
		name = "EVTOPTA1776102"
		random_owned = {{ # not if somebody overthrew the republic in the meantime
			limit = {{ owner = {{ government = {CAMPAIGN} }} }}
			owner = {{ government = {GOV} }}
		}}
	}}
}}

# Other events make nations democracies again, after a civil war for instance. A nation that had this constitution gets it back.
country_event = {{
	id = 1776101
	title = "EVTNAME1776101"
	desc = "EVTDESC1776101"
	picture = "PICTURE"

	trigger = {{
		government = democracy
		has_country_flag = american_constitution
		election = no
	}}

	mean_time_to_happen = {{ days = 10 }}

	option = {{
		name = "EVTOPTA1776101"
		government = {GOV}
	}}
}}
"""

DECISIONS = f"""# {MARK}
political_decisions = {{
	adopt_american_constitution = {{
		picture = "PICTURE"
		potential = {{
			government = democracy
			OR = {{
				capital_scope = {{ continent = north_america }}
				capital_scope = {{ continent = south_america }}
				primary_culture = afro_american
				alliance_with = USA
			}}
			NOT = {{ has_country_flag = american_constitution }}
		}}
		allow = {{
			war = no
			election = no
			NOT = {{ average_militancy = 5 }}
		}}
		effect = {{
			government = {GOV}
			set_country_flag = american_constitution
			prestige = 5
		}}
		ai_will_do = {{
			factor = 0
			modifier = {{
				factor = 1
				OR = {{
					primary_culture = yankee
					primary_culture = dixie
					primary_culture = texan
					primary_culture = afro_american
				}}
			}}
		}}
	}}

	abandon_american_constitution = {{
		picture = "PICTURE"
		potential = {{
			government = {GOV}
			ai = no
		}}
		allow = {{
			war = no
			election = no
			NOT = {{ average_militancy = 5 }}
		}}
		effect = {{
			government = democracy
			clr_country_flag = american_constitution
			remove_country_modifier = {TERM}
			prestige = -10
		}}
		ai_will_do = {{ factor = 0 }}
	}}
}}
"""

TEXTS = [
    (GOV, "American Republic"),
    (GOV + "_ruler", "President"),
    (GOV + "_gov", "American Republic"),
    (CAMPAIGN, "American Republic"),
    (CAMPAIGN + "_ruler", "President"),
    (CAMPAIGN + "_gov", "American Republic"),
    ("EVTNAME1776102", "The Votes Are Counted"),
    ("EVTDESC1776102", "The electors have met and the new president takes the oath. The next election is four years away, and neither the government nor its opponents can bring it forward by a day."),
    ("EVTOPTA1776102", "To the next four years."),
    (TERM, "Presidential Term"),
    (TERM + "_desc", "The president has been elected for four years. The constitution fixes the day of the next election, and nobody can call one before it."),
    ("desc_" + TERM, "The president has been elected for four years. The constitution fixes the day of the next election, and nobody can call one before it."),
    # what the politics screen says of every government without the button
    ("TERM_FOR_LIFE", "The government can't call elections."),
    ("POLITICS_CANNOT_HOLD_ELECTION_TOOLTIP", "$GOVERNMENT$ does not let the government call an election.\\n"),
    ("EVTNAME1776100", "A Presidential Election"),
    ("EVTDESC1776100", "Four years are over, and the constitution leaves no choice: war or peace, good times or bad, the nation elects its president this November. The parties have named their candidates and the campaign begins."),
    ("EVTOPTA1776100", "Let the people decide."),
    ("EVTNAME1776101", "The Constitution Restored"),
    ("EVTDESC1776101", "The republic has returned to its old constitution, with a president elected for a fixed term of four years."),
    ("EVTOPTA1776101", "As the founders intended."),
    ("adopt_american_constitution_title", "Adopt the American Constitution"),
    ("adopt_american_constitution_desc", "A president elected for four years, on a day fixed by the constitution. No government can call an election early, and none can put one off."),
    ("abandon_american_constitution_title", "Give Up the Fixed Presidential Term"),
    ("abandon_american_constitution_desc", "Turn our constitution into that of an ordinary republic, whose government can call an election when it wants one."),
]


def country_names(folders):
    """a nation is called what it's called as a democracy"""
    d = {}
    for f in folders:
        for p in sorted(Path(f).glob("*.csv")):
            for l in read(p, "cp1252").splitlines():
                q = l.split(";")
                if re.fullmatch(r"[A-Z0-9]{3}_democracy(_ADJ)?", q[0]):
                    for g in (GOV, CAMPAIGN):
                        d.setdefault(q[0].replace("democracy", g), ";" + ";".join([q[1]] * 13) + ";x")
    return [k + v for k, v in d.items()]


def put(path, text, enc="cp1252"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode(enc, errors="replace"))


def build(base, over, out, loc_folders, picture, historic=False):
    """base: a game or mod, over: files which replace some of its files; writes what has to differ into out. Returns their number."""
    n = 0
    files = {}
    taken = "".join(read(p, "cp1252") for f in loc_folders for p in Path(f).glob("*.csv") if p.name != "000000_American_Republic.csv")
    for root in [r for r in (base, over) if r]:
        for folder in ("common", "decisions", "events", "poptypes"):
            for p in sorted((root / folder).glob("*.txt")):
                files[p.relative_to(root)] = p
    for rel, p in files.items():
        old = read(p, "cp1252")
        taken += old if rel.parts[0] == "events" else ""
        new = widen(old)
        if rel == Path("common/governments.txt"):
            new = governments(new)
        elif rel == Path("common/event_modifiers.txt"):
            new = modifier(new)
        if new != old:
            put(out / rel, new); n += 1
    assert "17761" not in re.sub(r"\d{8,}", "", taken), "our event numbers are taken"
    put(out / "events/American_Republic.txt", EVENTS.replace("PICTURE", picture).replace("HISTORIC", HISTORIC if historic else ""))
    put(out / "decisions/American_Republic.txt", DECISIONS.replace("PICTURE", picture))
    # the first file with a text wins, by name
    rows = [k + ";" + ";".join([v] * 13) + ";x" for k, v in TEXTS] + country_names(loc_folders)
    put(out / "localisation/000000_American_Republic.csv", "\n".join(rows) + "\n")
    return n + 3


def submod():
    out = VIC2 / "mod" / SUBMOD
    if out.exists():
        assert (out / "events/American_Republic.txt").exists(), f"{out} isn't ours"
        shutil.rmtree(out)
    n = build(GFM, None, out, [GFM / "localisation", VIC2 / "localisation"], "election", historic=True)
    for f in NATIONS:
        t = read(GFM / f"history/countries/{f}.txt", "cp1252")
        new, k = re.subn(r"(?m)^government = democracy", f"government = {GOV}", t, count=1)
        assert k == 1, f
        put(out / f"history/countries/{f}.txt", new); n += 1
    put(VIC2 / "mod" / (SUBMOD + ".mod"), f'name = "GFM American Republic Submod"\npath = "mod/{SUBMOD}"\ndependencies = {{ "Greater Flavor Mod" }}\n')
    print(f"submod: {n} files in {out}")


def converter():
    """for the converter: files of the game (or GFM) and of the converter which have to know of the government"""
    for name, base, over, out, loc, picture in (
            ("vanilla", VIC2, BLANK, CONF / "american_republic", [BLANK / "localisation", VIC2 / "localisation"], "meeting3"),
            ("GFM", GFM, CONF / "GFM/output", CONF / "GFM/american_republic", [GFM / "localisation", VIC2 / "localisation"], "election")):
        if out.exists():
            shutil.rmtree(out)
        print(f"converter, {name}: {build(base, over, out, loc, picture)} files")


if __name__ == "__main__":
    submod()
    converter()
