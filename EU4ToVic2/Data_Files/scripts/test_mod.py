#!/usr/bin/env python3
"""Tests a converted mod without starting the game: looks for things that Victoria 2 would crash on, ignore or show broken.

    test_mod.py MOD_FOLDER

MOD_FOLDER is the converter's output, in output/ or in Victoria 2/mod. Nothing in the mod is changed, apart from
test_report.txt with everything that was found. ERROR is for what breaks the game or an event, WARNING for blemishes.
"""
import argparse, collections, re, sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves it out
from vic2mod import DECISION_FILE, EVENT_FILE, TEXT_FILE, Problem, find_vic2, log, read, tree, values

ERROR, WARNING = "ERROR", "WARNING"


def walk(items):
    for key, value in items:
        yield key, value
        if isinstance(value, list):
            yield from walk(value)


def uncommented(text):
    return re.sub(r"#[^\n]*", "", text)


class Report:
    def __init__(self):
        self.sections, self.found = [], {}

    def section(self, title):
        self.sections.append((title, []))

    def add(self, level, what, thing):
        if (level, what) not in self.found:
            self.found[level, what] = collections.Counter()
            self.sections[-1][1].append((level, what))
        self.found[level, what][str(thing)] += 1

    def count(self, level):
        return sum(kind == level for kind, _ in self.found)


class ModTest:
    def __init__(self, folder):
        self.mod = Path(folder).resolve()
        if not (self.mod / "common/countries.txt").exists():
            raise Problem(f"{self.mod} is not a converted mod.")
        self.vic2 = find_vic2(self.mod)
        if not self.vic2:
            raise Problem("Cannot find Victoria 2. Run this next to the converter's configuration.txt, or on a mod in Victoria 2/mod.")
        self.gfm = self.vic2 / "mod/GFM"
        self.report = Report()

    def file(self, name):
        """A file as the game finds it: the mod's, or else its own."""
        return next((p for p in (self.mod / name, self.vic2 / name) if p.exists()), None)

    def script(self, name):
        path = self.file(name)
        return tree(read(path)) if path else []

    def files(self, folder):
        """All files of a folder, those of the mod in place of the game's"""
        return {p.name: p for base in (self.vic2, self.mod) for p in sorted((base / folder).glob("*.txt"))}.values()

    def error(self, what, thing):
        self.report.add(ERROR, what, thing)

    def warn(self, what, thing):
        self.report.add(WARNING, what, thing)

    def run(self):
        for title, test in (("Countries, cultures and religions", self.definitions), ("Provinces and people", self.provinces),
                            ("Country histories", self.countries), ("Armies, treaties and wars", self.armies),
                            ("Events and decisions", self.scripts), ("Events written by ai_events.py", self.ai_events), ("Texts", self.texts)):
            self.report.section(title)
            test()
        return self.report

    def definitions(self):
        listed = uncommented(read(self.mod / "common/countries.txt"))
        self.tags = dict(re.findall(r'^\s*([A-Z0-9]{3})\s*=\s*"([^"]+)"', listed, re.M))
        self.dynamic = set(re.findall(r"^\s*([A-Z0-9]{3})\s*=", listed[listed.find("dynamic_tags"):], re.M)) if "dynamic_tags" in listed else set()
        for tag, count in collections.Counter(re.findall(r"^\s*([A-Z0-9]{3})\s*=", listed, re.M)).items():
            if count > 1:
                self.error("country is listed twice", tag)
        self.ideologies = {k for _, group in self.script("common/ideologies.txt") if isinstance(group, list) for k, v in group if isinstance(v, list)}
        self.parties = collections.defaultdict(set)
        for tag, name in self.tags.items():
            path = self.file("common/" + name)
            if not path:
                self.error("country without its file in common/countries", tag)
                continue
            block = tree(read(path))
            if not any(k == "color" for k, _ in block):
                self.warn("country without a colour", tag)
            for key, party in block:
                if key == "party" and isinstance(party, list):
                    party = values(party)
                    self.parties[tag].add(party.get("name"))
                    if party.get("ideology") not in self.ideologies:
                        self.warn("party with an unknown ideology", f"{tag} {party.get('ideology')}")
            if not self.file(f"gfx/flags/{tag}.tga"):
                self.error("country without a flag", tag)
        self.cultures, self.culture_groups = set(), set()
        for group, block in self.script("common/cultures.txt"):
            self.culture_groups.add(group)
            for key, value in block if isinstance(block, list) else []:
                if isinstance(value, list):
                    if key in self.cultures:
                        self.error("culture in two groups", key)
                    self.cultures.add(key)
                elif key == "union" and value not in self.tags:
                    self.warn("culture group with an unknown union country", f"{group} {value}")
        self.religions = {k for _, group in self.script("common/religion.txt") if isinstance(group, list) for k, v in group if isinstance(v, list)}

    def provinces(self):
        self.defined = {int(line.split(";")[0]) for line in read(self.file("map/definition.csv")).splitlines() if line.split(";")[0].isdigit()}
        found = re.search(r"sea_starts\s*=\s*\{([^}]*)\}", uncommented(read(self.file("map/default.map"))))
        self.sea = set(map(int, found[1].split())) if found else set()
        self.regions = {k: [int(x) for _, x in b if isinstance(x, str) and x.isdigit()] for k, b in self.script("map/region.txt") if isinstance(b, list)}
        goods = {k for _, group in self.script("common/goods.txt") if isinstance(group, list) for k, v in group if isinstance(v, list)}
        self.owner, self.land = {}, set()
        for path in (self.mod / "history/provinces").rglob("*.txt"):
            number = re.match(r"\d+", path.name)
            if not number:
                continue
            province = int(number[0])
            if province in self.land:
                self.warn("province with two history files", province)
            self.land.add(province)
            if province not in self.defined or province in self.sea:
                self.warn("history of a province that is no land", province)
            for key, value in tree(read(path)):
                if key in ("owner", "controller", "add_core") and value not in self.tags:
                    self.error("province belongs to an unknown country", f"{province} {value}")
                if key == "owner":
                    self.owner[province] = value
                if key == "trade_goods" and value not in goods:
                    self.error("province with unknown goods", f"{province} {value}")
        types = {p.stem for p in self.files("poptypes")}
        inhabited, people = set(), 0
        for path in (self.mod / "history/pops/1836.1.1").glob("*.txt"):
            for province, pops in tree(read(path)):
                if not province or not province.isdigit() or not isinstance(pops, list):
                    continue
                province = int(province)
                if province in inhabited:
                    self.error("people listed twice for a province", province)
                inhabited.add(province)
                for kind, pop in pops:
                    pop = values(pop) if isinstance(pop, list) else {}
                    size = pop.get("size", "0")
                    if not size.isdigit():
                        self.error("people of an impossible number", f"{province} {size}")
                    else:
                        people += 4 * int(size)
                    if kind not in types:
                        self.error("people of an unknown class", f"{province} {kind}")
                    if pop.get("culture") not in self.cultures:
                        self.error("people of an unknown culture", f"{province} {pop.get('culture')}")
                    if pop.get("religion") not in self.religions:
                        self.error("people of an unknown religion", f"{province} {pop.get('religion')}")
        for province in sorted(set(self.owner) - inhabited):
            self.warn("owned province without people", province)
        self.summary = (f"{len(set(self.owner.values()))} countries own {len(self.owner)} of {len(self.land)} provinces "
                        f"with {people / 1e6:.0f} million people")
        if len(self.owner) < 100 or people < 50e6:
            self.error("the world is nearly empty", self.summary)

    def countries(self):
        governments = {k for k, _ in self.script("common/governments.txt")}
        capitals = set()
        for path in sorted((self.mod / "history/countries").glob("*.txt")):
            tag, history = path.name[:3], tree(read(path))
            if tag not in self.tags:
                self.warn("history of an unknown country", path.name)
                continue
            state = values(history)
            if state.get("capital", "").isdigit():
                capitals.add(tag)
                if int(state["capital"]) not in self.land:
                    self.error("country with an impossible capital", f"{tag} {state['capital']}")
            for key, value in history:
                if key in ("primary_culture", "culture") and value not in self.cultures:
                    self.error("country with an unknown culture", f"{tag} {value}")
                elif key == "religion" and value not in self.religions:
                    self.error("country with an unknown religion", f"{tag} {value}")
                elif key == "government" and value not in governments:
                    self.error("country with an unknown government", f"{tag} {value}")
                elif key == "ruling_party" and value not in self.parties[tag]:
                    self.warn("country with an unknown ruling party", f"{tag} {value}")
        for tag in sorted(set(self.owner.values()) - capitals):
            self.warn("living country without a capital", tag)

    def armies(self):
        units = {k for path in self.files("units") for k, _ in tree(read(path))}
        for path in (self.mod / "history/units").glob("*.txt"):
            for kind, block in tree(read(path)):
                if kind not in ("army", "navy") or not isinstance(block, list):
                    continue
                where = values(block).get("location", "")
                if not where.isdigit() or int(where) not in self.defined:
                    self.error(f"{kind} in an unknown province", f"{path.name[:3]} {where}")
                for part, unit in block:
                    if part in ("regiment", "ship") and isinstance(unit, list) and values(unit).get("type") not in units:
                        self.error("unit of an unknown type", f"{path.name[:3]} {values(unit).get('type')}")
        for folder in ("diplomacy", "wars"):
            for path in (self.mod / "history" / folder).glob("*.txt"):
                for key, value in walk(tree(read(path))):
                    if key in ("first", "second", "add_attacker", "add_defender", "actor", "receiver") and value not in self.tags:
                        self.error("treaty or war of an unknown country", f"{path.name} {value}")

    def scripts(self):
        """References to what does not exist. The game skips those lines, so they are warnings, and GFM has its own."""
        tag_keys = {"tag", "exists", "owned_by", "controlled_by", "add_core", "remove_core", "is_core", "change_tag", "vassal_of", "secede_province",
                    "release", "release_vassal", "create_alliance", "leave_alliance", "alliance_with", "war_with", "who", "target"}
        culture_keys = {"primary_culture", "accepted_culture", "has_pop_culture", "add_accepted_culture", "remove_accepted_culture"}
        scopes = {"THIS", "FROM", "REB", "AND", "NOT"}
        self.defined_events, self.called = {}, []
        for folder in ("events", "decisions"):
            for path in self.files(folder):
                if self.mod not in path.parents:
                    continue  # the game's own file. Its ids are read below.
                text = read(path)
                plain_text = re.sub(r'"[^"\n]*"', '""', uncommented(text))
                theirs = self.gfm / folder / path.name
                ours = not (theirs.exists() and theirs.stat().st_size == path.stat().st_size and theirs.read_bytes() == path.read_bytes())
                if plain_text.count("{") != plain_text.count("}"):
                    add = self.error if ours else self.warn
                    add("file with unequal braces, the game loses what follows", f"{folder}/{path.name}")
                block = tree(text)
                if folder == "events":
                    self.read_events(path, block, ours)
                if not ours:
                    continue
                for key, value in walk(block):
                    if isinstance(value, list):
                        if key and key.isdigit() and int(key) > 100 and int(key) not in self.defined:
                            self.warn("script about an unknown province", f"{path.name} {key}")
                        elif key and re.fullmatch("[A-Z]{3}", key) and key not in self.tags and key not in self.dynamic | scopes:
                            self.warn("script about an unknown country", f"{path.name} {key}")
                        elif key and re.fullmatch(r"[A-Z]{3}_\d+", key) and key not in self.regions:
                            self.warn("script about an unknown region", f"{path.name} {key}")
                    elif key in tag_keys and re.fullmatch("[A-Z][A-Z0-9]{2}", value) and value not in self.tags and value not in self.dynamic | scopes:
                        self.warn("script about an unknown country", f"{path.name} {value}")
                    elif key in culture_keys and value not in self.cultures and value not in scopes and not re.fullmatch("[A-Z]{3}", value) and value != "union":
                        self.warn("script about an unknown culture", f"{path.name} {value}")
        for path in self.files("events"):
            if self.mod not in path.parents:
                self.read_events(path, tree(read(path)), False)
        for path, number in self.called:
            if number not in self.defined_events:
                self.warn("event that calls one which does not exist", f"{path.name} {number}")

    def read_events(self, path, block, ours):
        for kind, event in block:
            if kind in ("country_event", "province_event") and isinstance(event, list):
                number = values(event).get("id")
                if number in self.defined_events and (ours or self.defined_events[number].name == Path(EVENT_FILE).name):
                    add = self.error if Path(EVENT_FILE).name in (path.name, self.defined_events[number].name) else self.warn
                    add("two events with the same number", f"{number} in {path.name} and {self.defined_events[number].name}")
                self.defined_events[number] = path
                if ours:
                    for key, value in walk([(k, v) for k, v in event if isinstance(v, list)]):
                        if key in ("country_event", "province_event"):
                            self.called.append((path, value if isinstance(value, str) else values(value).get("id")))

    def ai_events(self):
        path = self.mod / EVENT_FILE
        self.ai_count = 0
        if not path.exists():
            return
        texts = {}
        for line in read(self.mod / TEXT_FILE).splitlines() if (self.mod / TEXT_FILE).exists() else []:
            key, *cells = line.split(";")
            if key in texts:
                self.error("text written twice", key)
            if len(cells) < 13:
                self.error("text line that is too short", key)
            texts[key] = cells[0] if cells else ""
        pictures = {p.stem.lower() for base in (self.vic2, self.mod) for p in (base / "gfx/pictures/events").glob("*")}
        modifiers = {k for k, _ in self.script("common/event_modifiers.txt")}
        reasons = {k for k, _ in self.script("common/cb_types.txt")}
        written, numbers, called, flags_set, flags_asked = [], set(), set(), set(), set()
        for kind, event in tree(read(path)):
            if kind == "country_event" and isinstance(event, list):
                written.append(event)
                numbers.add(values(event).get("id"))
        for event in written:
            state, number = values(event), values(event).get("id")
            options = [v for k, v in event if k == "option"]
            for key in [state.get("title"), state.get("desc")] + [values(o).get("name") for o in options]:
                if not texts.get(key):
                    self.error("event without a text", f"{number} {key}")
                elif re.sub("\u00a7[A-Z]", "", texts[key]).count("\u00a7") or "$" in texts[key]:
                    self.error("text with a stray sign", key)
            if not options:
                self.error("event without a choice", number)
            if state.get("picture", "").lower() not in pictures:
                self.warn("event with an unknown picture", f"{number} {state.get('picture')}")
            trigger = next((v for k, v in event if k == "trigger"), None)
            if state.get("is_triggered_only") != "yes":
                if not trigger or not any(k == "mean_time_to_happen" for k, _ in event):
                    self.error("event that can never happen, or always", number)
                else:
                    tag, years = values(trigger).get("tag"), values(trigger).get("year")
                    if tag and tag not in self.owner.values():
                        self.error("event for a country that does not exist", f"{number} {tag}")
                    late = next((values(v)["year"] for k, v in trigger if k == "NOT" and "year" in values(v)), None)
                    if years and late and int(years) >= int(late):
                        self.error("event that ends before it begins", number)
            for key, value in walk(event):
                if key == "country_event":
                    called.add(values(value).get("id") if isinstance(value, list) else value)
                elif key in ("set_global_flag", "set_country_flag"):
                    flags_set.add(value)
                elif key in ("has_global_flag", "has_country_flag"):
                    flags_asked.add(value)
                elif key == "add_country_modifier" and values(value).get("name") not in modifiers:
                    self.error("event with an unknown modifier", f"{number} {values(value).get('name')}")
                elif key == "casus_belli":
                    reason = value if isinstance(value, str) else values(value).get("type")
                    if reason not in reasons:
                        self.error("event with an unknown reason for war", f"{number} {reason}")
                elif isinstance(value, list) and key and re.fullmatch("[A-Z]{3}", key) and key not in self.tags and key != "NOT":
                    self.error("event about an unknown country", f"{number} {key}")
        for number in sorted(called - numbers):
            self.error("event that leads nowhere", number)
        for event in written:
            if values(event).get("is_triggered_only") == "yes" and values(event).get("id") not in called:
                self.error("event that nothing leads to", values(event).get("id"))
        for flag in sorted(flags_asked - flags_set):
            self.error("event that waits for something that never happens", flag)
        self.ai_count = len(written)
        for kind, block in tree(read(self.mod / DECISION_FILE)) if (self.mod / DECISION_FILE).exists() else []:
            for name, decision in block if isinstance(block, list) else []:
                parts = {k: v for k, v in decision if isinstance(v, list)}
                for missing in {"potential", "allow", "effect"} - set(parts):
                    self.error("decision without a part that it needs", f"{name} {missing}")
                for key in (f"{name}_title", f"{name}_desc"):
                    if not texts.get(key):
                        self.error("decision without a text", key)
                if values(parts.get("potential", [])).get("tag") not in self.owner.values():
                    self.error("decision for a country that does not exist", name)
                for key, value in walk(parts.get("effect", [])):
                    if key == "casus_belli" and values(value).get("type") not in reasons:
                        self.error("decision with an unknown reason for war", name)

    def texts(self):
        named = set()
        for base in (self.vic2, self.mod):
            for path in sorted((base / "localisation").glob("*.csv")):
                theirs = self.gfm / "localisation" / path.name
                ours = base == self.mod and not (theirs.exists() and theirs.read_bytes() == path.read_bytes())
                for number, line in enumerate(path.read_bytes().rstrip(b"\n").split(b"\n"), 1):
                    if line.split(b";")[0] and line.count(b";"):
                        named.add(line.split(b";")[0].decode("cp1252", errors="replace"))
                    if ours and line.strip() and not line.startswith(b"#") and line.count(b";") < 13:
                        self.warn("text line that is too short, what follows may shift", f"{path.name}:{number}")
        for what, names in (("country without a name", set(self.owner.values())), ("culture without a name", self.cultures),
                            ("religion without a name", self.religions)):
            for name in sorted(names - named):
                self.warn(what, name)


def show(test, report):
    """The short version for the log, the long one for test_report.txt"""
    long = [f"Test of {test.mod.name}", test.summary, f"{len(test.defined_events)} events, {test.ai_count} of them written by ai_events.py", ""]
    log(f"Testing {test.mod.name}: {test.summary}.")
    for title, kinds in report.sections:
        errors, warnings = (sum(level == kind for level, _ in kinds) for kind in (ERROR, WARNING))
        result = "FAILED" if errors else f"passed, {warnings} remark{'s' if warnings != 1 else ''}" if warnings else "passed"
        log(f"\t{title}: {result}", "WARNING" if errors else "INFO")
        long.append(f"== {title}: {result}")
        for level, what in sorted(kinds):
            things = report.found[level, what]
            if level == ERROR:
                log(f"\t\t{what}: {', '.join(list(things)[:3])}{f' and {len(things) - 3} more' if len(things) > 3 else ''}", "WARNING")
            long.append(f"{level}: {what} ({len(things)})")
            long += [f"    {thing}" + (f" x{count}" if count > 1 else "") for thing, count in things.items()]
        long.append("")
    path = test.mod / "test_report.txt"
    path.write_text("\n".join(long), "utf-8")
    errors = report.count(ERROR)
    log(f"{'The mod passed the test' if not errors else f'The test found {errors} kinds of errors'}. Everything it noticed is in {path.name}, "
        "in the folder of the mod.", "WARNING" if errors else "INFO")


def main():
    parser = argparse.ArgumentParser(description="Tests a converted mod without starting Victoria 2.")
    parser.add_argument("mod", help="folder of the converted mod")
    try:
        test = ModTest(parser.parse_args().mod)
        report = test.run()
    except Problem as why:
        log(str(why), "WARNING")
        return 2
    show(test, report)
    return 1 if report.count(ERROR) else 0


if __name__ == "__main__":
    sys.exit(main())
