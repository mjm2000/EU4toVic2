"""What the scripts beside this one share: reading a converted Victoria 2 mod, and text that the game can show."""
import collections, glob, json, os, re, threading, time, unicodedata
from pathlib import Path

EVENT_FILE = "events/AI_events.txt"
DECISION_FILE = "decisions/AI_decisions.txt"
TEXT_FILE = "localisation/0_AI_events.csv"
MODIFIERS = """national_tragedy nationalist_agitation liberal_agitation economic_boom trade_restrictions naval_school
minority_building_restrictions libertine_culture anti_jacobin_tract academic_confusion educational_reform organic_work
central_bank_established the_french_foreign_legion temperance_league springtime_of_nations""".split()
PICTURES = """Administration Alliance arrested Artillery Bankruptcy Celebration charity cityfire colonial_uprising countryside
crisis Demonstration emigration Execution Expansion Finepeople fortification greatpowers Harassment meeting Merchants
Military_reform Monarchy native_force news Oldsoldiers Orthodox Outside_influences Parade patrol Poor pope Prosper publishers
Rebellion Recruits Revolution Riot School SeaPower ship_attacked Spies starving theatre Tomb Travel treaty Unite Upperhouse
Voting Workers banquet deliberation telegraph Strike Assassination""".split()

log_lock = threading.Lock()


def log(message, level="INFO"):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {'[' + level + ']':>10} {message}"
    with log_lock:
        print(line, flush=True)
        if Path("configuration.txt").exists() and Path("log.txt").exists():  # started by the converter, its window shows log.txt
            with open("log.txt", "a", encoding="utf-8") as f:
                f.write(line + "\n")


class Problem(Exception):
    """Something that stops the whole run, with a message for the user."""


# ---------------------------------------------------------------- reading the mod

def read(path):
    return Path(path).read_bytes().decode("cp1252", errors="replace")


def tree(text):
    """[(key or None, value or list)] of a script text."""
    tokens = re.findall(r'"[^"]*"|[{}=]|[^\s{}="]+', re.sub(r"#[^\n]*", "", text))
    i, root, stack = 0, [], []
    current = root
    while i < len(tokens):
        if tokens[i] == "}":
            if stack:
                current = stack.pop()
            i += 1
        elif tokens[i] == "{" or (i + 2 < len(tokens) and tokens[i + 1] == "=" and tokens[i + 2] == "{"):
            named = tokens[i] != "{"
            new = []
            current.append((tokens[i].strip('"') if named else None, new))
            stack.append(current)
            current = new
            i += 3 if named else 1
        elif i + 2 < len(tokens) and tokens[i + 1] == "=":
            current.append((tokens[i].strip('"'), tokens[i + 2].strip('"')))
            i += 3
        else:
            current.append((None, tokens[i].strip('"')))
            i += 1
    return root


def values(items):
    return {k: v for k, v in items if isinstance(v, str)}


def settings():
    """The options of the converter, when a script runs beside its configuration.txt."""
    path = Path("configuration.txt")
    if not path.exists():
        return {}
    # To the last quote of the line: the converter's window does not escape quotes that someone types.
    return dict(re.findall(r'^\s*(\w+)\s*=\s*"(.*)"\s*$', path.read_text("utf-8", errors="replace"), re.M))


def find_vic2(mod):
    if (mod.parent.parent / "map/definition.csv").exists() and mod.parent.name == "mod":
        return mod.parent.parent
    folder = settings().get("Vic2directory")
    if folder and Path(folder).is_dir():
        return Path(folder)
    return None


class Mod:
    """The parts of a converted mod that the facts and the checks need."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        digest = self.folder / "history_digest.json"
        if not digest.exists():
            raise Problem(f"{digest} is missing. Convert the save again with this version of the converter.")
        self.digest = json.loads(digest.read_text("utf-8"))
        self.vic2 = find_vic2(self.folder)
        if not self.vic2:
            raise Problem("Cannot find Victoria 2. Run this next to the converter's configuration.txt, or on a mod in Victoria 2/mod.")
        self.start = int(self.digest["end_date"].split(".")[0])
        self.text = {}
        for base in (self.vic2, self.folder):
            for path in sorted((base / "localisation").glob("*.csv"), reverse=True):
                if path.name == TEXT_FILE.split("/")[1]:
                    continue
                for line in read(path).splitlines():
                    parts = line.split(";", 2)
                    if len(parts) > 1 and parts[1]:
                        self.text[parts[0]] = parts[1]
        self.tags = set(re.findall(r'^\s*([A-Z0-9]{3})\s*=\s*"', read(self.folder / "common/countries.txt"), re.M))
        self.cultures = {c for _, group in tree(read(self.folder / "common/cultures.txt")) if isinstance(group, list)
                         for c, v in group if isinstance(v, list)}
        self.owner, self.cores = {}, collections.defaultdict(set)
        for path in glob.glob(str(self.folder / "history/provinces/**/*.txt"), recursive=True):
            m = re.match(r"\d+", os.path.basename(path))
            if not m:
                continue
            for key, value in tree(read(path)):
                if key == "owner":
                    self.owner[int(m[0])] = value
                elif key == "add_core":
                    self.cores[int(m[0])].add(value)
        self.people = collections.defaultdict(collections.Counter)  # province: culture: people
        for path in glob.glob(str(self.folder / "history/pops/1836.1.1/*.txt")):
            for province, pops in tree(read(path)):
                if province and province.isdigit() and isinstance(pops, list):
                    for _, pop in pops:
                        if isinstance(pop, list):
                            pop = values(pop)
                            self.people[int(province)][pop.get("culture", "")] += 4 * int(pop.get("size", 0))
        self.overlord, self.allies = {}, collections.defaultdict(set)
        for path in (self.folder / "history/diplomacy").glob("*.txt"):
            for kind, block in tree(read(path)):
                if not isinstance(block, list):
                    continue
                pact = values(block)
                if kind in ("vassal", "substate", "union"):
                    self.overlord[pact.get("second")] = pact.get("first")
                elif kind == "alliance":
                    self.allies[pact.get("first")].add(pact.get("second"))
                    self.allies[pact.get("second")].add(pact.get("first"))
        self.lands = collections.defaultdict(list)
        for province, tag in self.owner.items():
            self.lands[tag].append(province)
        self.positions = {}
        self.modifiers = self.read_modifiers()
        self.pictures = self.read_pictures()

    def read_modifiers(self):
        found = {}
        for base in (self.vic2, self.folder):
            path = base / "common/event_modifiers.txt"
            if path.exists():
                if base == self.folder:
                    found = {}  # the mod's file replaces the game's
                for name, block in tree(read(path)):
                    if name in MODIFIERS and isinstance(block, list):
                        found[name] = ", ".join(f"{k} {v}" for k, v in block if k and k != "icon" and isinstance(v, str))
        return found

    def read_pictures(self):
        there = {}
        for base in (self.vic2, self.folder):
            for path in (base / "gfx/pictures/events").glob("*"):
                there[path.stem.lower()] = path.stem
        return [there[p.lower()] for p in PICTURES if p.lower() in there]

    def name(self, tag):
        return self.text.get(tag, tag)

    def province(self, number):
        return self.text.get(f"PROV{number}", f"province {number}")

    def culture(self, culture):
        return self.text.get(culture, culture.replace("_", " "))

    def population(self, tag):
        return sum(sum(self.people[p].values()) for p in self.lands[tag])

    def history(self, tag):
        path = next(iter(sorted((self.folder / "history/countries").glob(tag + "*.txt"))), None)
        return tree(read(path)) if path else []

    def places(self):
        """{province: (x, y)} on the map, and the width of the map"""
        if not self.positions:
            path = next(p for p in (self.folder / "map/positions.txt", self.vic2 / "map/positions.txt") if p.exists())
            for province, block in tree(read(path)):
                spot = next((values(v) for _, v in block if isinstance(v, list) and {"x", "y"} <= set(values(v))), None)
                if province and province.isdigit() and spot:
                    self.positions[int(province)] = (float(spot["x"]), float(spot["y"]))
        return self.positions, 5616  # the size of the game's map, which mods cannot change

    def distance(self, province, others):
        """From a province to the nearest of others, in pixels of the map."""
        places, width = self.places()
        if province not in places:
            return width
        x, y = places[province]
        across = lambda a: min(abs(a - x), width - abs(a - x))
        return min(((across(places[o][0]) ** 2 + (places[o][1] - y) ** 2) ** 0.5 for o in others if o in places), default=width)

    def capital(self, tag):
        number = values(self.history(tag)).get("capital", "")
        return int(number) if number.isdigit() else None

    def largest(self, count):
        """The independent countries worth writing about, the player's first."""
        def weight(tag):
            civilized = values(self.history(tag)).get("civilized") == "yes"
            return self.population(tag) * (1 if civilized else 0.2)
        living = [t for t in self.lands if t not in self.overlord and t in self.tags]
        ranked = sorted(living, key=weight, reverse=True)
        player = self.digest["countries"].get(self.digest.get("player"), {}).get("vic2")
        if player in self.lands:
            ranked = [player] + [t for t in ranked if t != player]
        return ranked[:count]


def year(when):
    return int(when.split(".")[0])


def as_date(when):
    return tuple(int(x) for x in when.split("."))


# ---------------------------------------------------------------- text

def plain(text):
    """Text that Vic2 can show: Windows-1252, no line breaks, none of the characters that mean something in its text files."""
    for a, b in (("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\u2013", "-"), ("\u2014", " - "),
                 ("\u2026", "..."), (";", ","), ("$", ""), ("\u00a7", ""), ("\u0142", "l"), ("\u0141", "L"), ("\u0111", "d"), ("\u0131", "i")):
        text = text.replace(a, b)
    out = ""
    for c in text:
        try:
            c.encode("cp1252")
            out += c
        except UnicodeEncodeError:
            out += "".join(x for x in unicodedata.normalize("NFKD", c) if x.isascii())
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f-\x9f\\]", " ", out)).strip()


class Bad(Exception):
    """Why an event cannot be used."""


# Signs that the text is about the game and not about the world, or that something of the prompt slipped into it.
LEAKS = re.compile(r"[\[\]{}<>_|*#=^~`]|https?:|\b[RMWL]\d{1,2}\b|\bAI\b|[+-]\d+ (?:prestige|relations|money)")
META = re.compile(r"\b(EU ?4|EU IV|Europa Universalis|Vic(toria)? ?2|save ?games?|the player|language model|gameplay|militancy|plurality"
                  r"|infamy|war exhaustion|okay)\b", re.I)
YEAR = re.compile(r"\b(?:in|of|since|by|until|from|after|before|year) (1\d{3}|20\d\d)\b(?! \w+(?:s|men)\b)")


STYLE = """Style: like the events of the Greater Flavor Mod for Victoria 2, a paragraph from a history book put before the cabinet.
- A title is the name that historians will give to it: "The Convention of Riga", "Uprising in Multan", "The Weber Affair". \
Not a riddle, a joke or a mood.
- The text first gives the background in a sentence or two: what lies behind this, and since when. Then what has happened now, \
where and by whose hand. It ends with what the government must decide, or with how opinion is split. Now and then it opens \
with a quotation from a speech, a treaty or a newspaper, and goes on in a new paragraph.
- It is concrete: officers, envoys, ministers and agitators have names and offices, places are named, numbers are given. \
Invented people get names that fit their people and their time. Towns come from the facts.
- The tone is sober and informed, with weight. No jokes, no morals, no purple prose.
- A choice is a short spoken answer of the government: "We will not tolerate this.", "Let them come!", "This is a terrible idea." """


def coloured(effects, name):
    """What GFM writes in colour behind a choice: the consequences that nobody should overlook."""
    notes = []
    for effect in effects:
        if m := re.fullmatch(r"badboy = (-?)(\d+)", effect):
            notes.append(f"\u00a7GLose {m[2]} infamy\u00a7W" if m[1] else f"\u00a7RGain {m[2]} infamy\u00a7W")
        elif m := re.search(r"\bwar = \{ target = (\w+)", effect):
            notes.append("\u00a7RThis means war\u00a7W")
        elif m := re.match(r"casus_belli = \{ target = (\w+)", effect):
            notes.append(f"\u00a7RCasus belli on {plain(name(m[1]))}\u00a7W")
        elif "secede_province" in effect:
            notes.append("\u00a7RThey become independent\u00a7W")
    return "".join(" " + n for n in notes)


def readable(raw, low, high, what, tags=(), last_year=None):
    """The text as the game can show it, or Bad if a player would stumble over it."""
    # A new paragraph is a \\n in the game's text files. plain() has taken out any backslash before.
    text = (r"\n\n" if what == "text" else " ").join(filter(None, map(plain, re.split(r"\n+|(?:\\n)+", raw))))
    need(low <= len(text) <= high, f"{what} has {len(text)} characters, {low} to {high} fit")
    letters = lambda t: sum(c.isalpha() for c in t)
    need(letters(text) > 0.97 * letters(raw) - 4, f"{what} has letters that the game cannot show")
    for pattern in (LEAKS, META):
        found = pattern.search(text)
        need(not found, f"{what} says '{found and found[0]}', which belongs to the game and not to its world")
    found = next((t for t in tags if re.search(rf"\b{t}\b", text)), None)
    need(not found, f"{what} has the tag {found} in it")
    need(not text[0].islower(), f"{what} does not begin with a capital")
    if what == "text":
        need(text[-1] in ".!?\"')", "text breaks off without a full stop")
    if last_year:
        late = next((y for y in YEAR.findall(text) if int(y) > last_year), None)
        need(not late, f"{what} names the year {late}, which is after the event")
    return text


def words(text):
    return set(re.findall(r"[^\W\d_]{5,}", text.lower()))


def alike(a, b):
    """Whether two texts tell the same story in nearly the same words."""
    a, b = words(a), words(b)
    return len(a & b) > 0.45 * len(a | b)


def need(condition, reason):
    if not condition:
        raise Bad(reason)
