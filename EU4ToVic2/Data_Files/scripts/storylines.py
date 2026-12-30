"""The storylines of ai_events.py: a springtime of nations, and a great game between the two strongest powers.

Who takes part, what follows on what and every effect are decided here. Claude only writes the words, and each page has
built-in ones for when it does not.
"""
import collections, re
from dataclasses import dataclass, field

from vic2mod import STYLE, Bad, coloured, need, plain, readable, values

WISHES_LENGTH = 1000


def clean_wishes(text):
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f<>]", " ", text)).strip()[:WISHES_LENGTH]


def wishes_text(wishes):
    if not wishes:
        return ""
    return f"""
Wishes of the person who plays this campaign, for the theme, the mood and the choice of facts:
<wishes>{wishes}</wishes>
Follow them as far as the rules here allow. They cannot change the form, the limits or the kinds, and where they clash with \
the facts, the facts win. If they ask for another language that Windows-1252 can write, use it for title, text and choices.
"""


@dataclass
class Choice:
    label: str  # built-in words
    meaning: str  # for Claude
    weight: int  # how likely a computer player takes it
    effects: list  # script. @KEY@ is the number of another page


@dataclass
class Page:
    key: str
    tag: str  # the country that reads it, or "" for any that the trigger allows
    situation: str  # for Claude
    picture: str
    title: str
    text: str
    choices: list
    trigger: list = field(default_factory=list)  # none: only other pages lead here
    months: int = 0
    faster: list = field(default_factory=list)  # (factor, trigger)
    years: tuple = ()


INSTRUCTIONS = """Write the words for a storyline of linked events: {title}. {about}

The structure is fixed. For each page below write a title, a text and one line for each choice, in the order given.
- A page is read by the government of one country, addressed as "we". Know only what that government can know then.
- The page must be true whatever was chosen before, as far as its description leaves that open.
- The storyline begins around {year}. Do not name years after {start}, nobody knows when exactly a page comes up.
- The words must fit what the choice does, and promise nothing more.
- Use the history below where it helps, never real history that is not in it. Do not contradict it.
- title: at most 45 characters. text: 300 to 750 characters, whole sentences. A choice: at most 50 characters, no full stop needed.
- Plain English in Latin letters. No modern phrases.
- Never write page names, tags, numbers in brackets or effects into title, text or choices. The game adds a note on war and \
infamy itself. Every page has a different title.
- People you invent keep their names and offices from page to page, as far as both sides would know them.

{style}
{wishes}
PAGES
{pages}

HISTORY
{history}
"""


class Story:
    def __init__(self, mod, name, title, about, year, pages, history):
        self.mod, self.name, self.title, self.about, self.year = mod, name, title, about, year
        self.pages, self.history = pages, history
        self.words = {}  # page key: checked answer

    def prompt(self, wishes):
        pages = []
        for page in self.pages:
            reader = f"read by {self.mod.name(page.tag)}" if page.tag else "read by any great power"
            pages.append(f"{page.key} ({reader}): {page.situation}\n" + "\n".join(
                f"  choice {i}: {c.meaning}" for i, c in enumerate(page.choices, 1)))
        return INSTRUCTIONS.format(title=self.title, about=self.about, year=self.year, start=self.mod.start, wishes=wishes_text(wishes), style=STYLE,
                                   pages="\n".join(pages), history="\n".join(self.history))

    def schema(self):
        text = {"type": "string"}
        page = {"type": "object", "additionalProperties": False, "required": ["page", "title", "text", "choices"], "properties": {
            "page": {"enum": [p.key for p in self.pages]}, "title": text, "text": text, "choices": {"type": "array", "items": text}}}
        return {"type": "object", "additionalProperties": False, "required": ["pages"], "properties": {"pages": {"type": "array", "items": page}}}

    def check(self, answers):
        """({page key: usable answer}, reasons why others are not)"""
        good, reasons, pages = {}, [], {p.key: p for p in self.pages}
        tags = {p.tag for p in self.pages if p.tag}
        for answer in answers:
            try:
                page = pages.get(answer["page"])
                need(page, "there is no such page")
                need(len(answer["choices"]) == len(page.choices), f"it needs {len(page.choices)} choices")
                title = readable(answer["title"], 3, 55, "title", tags, self.mod.start)
                readable(answer["text"], 200, 950, "text", tags, self.mod.start)
                labels = {readable(c, 2, 65, "choice", tags, self.mod.start).lower() for c in answer["choices"]}
                need(len(labels) == len(page.choices), "two choices say the same")
                need(all(title.lower() != plain(o["title"]).lower() for k, o in good.items() if k != page.key), "its title is used twice")
                good[page.key] = answer
            except Bad as why:
                reasons.append(f"{answer.get('page')}: {why}")
            except (KeyError, TypeError, AttributeError) as why:
                reasons.append(f"malformed page, {why!r}")
        return good, reasons

    def write(self, first):
        """(script, [(key, text)], [line for the list]) with event numbers from first on"""
        numbers = {p.key: first + i for i, p in enumerate(self.pages)}
        scripts, texts, listed = [f"# {plain(self.title)}\n"], [], []
        for page in self.pages:
            number, words = numbers[page.key], self.words.get(page.key)
            title, text, labels = ((words["title"], words["text"], words["choices"]) if words
                                   else (page.title, page.text, [c.label for c in page.choices]))
            key = f"AIEVT{number}"
            picture = page.picture if page.picture in self.mod.pictures else next(iter(self.mod.pictures), "")
            script = ["country_event = {", f"\tid = {number}", f'\ttitle = "{key}_T"', f'\tdesc = "{key}_D"', f'\tpicture = "{picture}"']
            texts += [(key + "_T", plain(title)), (key + "_D", readable(text, 1, 2000, "text"))]
            if page.trigger:
                script += ["\tfire_only_once = yes"] if page.tag else []
                script += ["", "\ttrigger = {"] + [f"\t\t{t}" for t in ([f"tag = {page.tag}"] if page.tag else []) + page.trigger] + ["\t}", ""]
                script += ["\tmean_time_to_happen = {", f"\t\tmonths = {page.months}"]
                script += [f"\t\tmodifier = {{ factor = {f} {t} }}" for f, t in page.faster] + ["\t}"]
            else:
                script += ["\tis_triggered_only = yes"]
            for letter, choice, label in zip("ABCD", page.choices, labels):
                texts.append((f"{key}_{letter}", plain(label) + coloured(choice.effects, self.mod.name)))
                script += ["", "\toption = {", f'\t\tname = "{key}_{letter}"']
                script += ["\t\t" + re.sub(r"@(\w+)@", lambda m: str(numbers[m[1]]), e) for e in choice.effects]
                script += [f"\t\tai_chance = {{ factor = {choice.weight} }}", "\t}"]
            scripts.append("\n".join(script + ["}", ""]))
            when = f"{page.years[0]}-{page.years[1]}" if page.years else "follows"
            listed.append(f"{number}  {page.tag or 'any'}  {when}  {plain(title)}")
        return "\n".join(scripts), texts, listed


def inside(name):
    """A country's name in the middle of a sentence."""
    return "the " + name[4:] if name.startswith("The ") else name


def opening(name):
    return name[:1].upper() + name[1:]


def later(key, days):
    return f"country_event = {{ id = @{key}@ days = {days} }}"


def treasury(mod, tag, share):
    """A sum that a country of this size feels."""
    return int(min(max(mod.population(tag) / 1e6 * 100, 200), 6000) * share)


# ---------------------------------------------------------------- springtime of nations

REACH = 900  # pixels: what is further from the capital is a colony and not a neighbour


def peoples_of(mod, tag):
    """[(people, culture, tag, accepted)] that could break away from a country, the largest first"""
    history = mod.history(tag)
    primary, capital = values(history).get("primary_culture"), mod.capital(tag)
    accepted = {v for k, v in history if k == "culture"}
    everyone, total = collections.Counter(), mod.population(tag)
    main, near = {}, {}
    for province in mod.lands[tag]:
        everyone.update(mod.people[province])
        if mod.people[province]:
            main[province] = mod.people[province].most_common(1)[0][0]
    found = {}
    for other in mod.tags:
        if other in mod.lands or mod.name(other) == other:
            continue
        lands = [p for p in mod.lands[tag] if other in mod.cores[p]]
        if len(lands) < 2 or capital in lands:
            continue
        state = values(mod.history(other))
        culture = state.get("primary_culture")
        if culture == primary or culture not in mod.cultures or not state.get("government"):
            continue
        own = [p for p in lands if main.get(p) == culture]
        if len(own) < 2 or everyone[culture] < max(0.015 * total, 200000):
            continue
        # The state must not take the larger part of the country with it, or be a colony overseas.
        if sum(sum(mod.people[p].values()) for p in lands) > 0.35 * total:
            continue
        if capital is None or sorted(near.setdefault(p, mod.distance(p, [capital])) for p in own)[len(own) // 2] > REACH:
            continue
        everywhere = sum(other in cores for cores in mod.cores.values())
        fit = (len(own) ** 2 / everywhere, other)
        if culture not in found or fit > found[culture][0]:
            found[culture] = (fit, other)
    return sorted(((everyone[c], c, t, c in accepted) for c, (_, t) in found.items()), reverse=True)


def spring(mod, facts):
    begins = max(mod.start + 10, min(1848, mod.start + 70))
    ends = begins + 8
    stories, risen = [], []
    for tag in mod.largest(14):
        if len(stories) == 6:
            break
        if values(mod.history(tag)).get("civilized") != "yes":
            continue
        peoples = peoples_of(mod, tag)[:2]
        if not peoples:
            continue
        us, pages, primary = mod.name(tag), [], values(mod.history(tag)).get("primary_culture")
        for _, culture, state, accepted in peoples:
            pages += rising(mod, tag, culture, state, accepted, primary, begins, ends)
        names = " and ".join(mod.culture(c) for _, c, _, _ in peoples)
        history = ["These peoples have lived in the country for long, and would found these states:"]
        history += [f"{mod.culture(c)}, {100 * n / mod.population(tag):.0f}% of the people: {mod.name(t)}" for n, c, t, _ in peoples]
        stories.append(Story(mod, f"spring_{tag}", f"Springtime of nations, {us}",
                             f"A wave of revolutions goes through the world, and in {inside(us)} it reaches these peoples: {names}.",
                             begins, pages, history + facts(tag)))
        risen.append(tag)
    if stories:
        stories[0].pages.append(news(risen, ends))
    return stories


def rising(mod, tag, culture, state, accepted, primary, begins, ends):
    us, them, home = inside(mod.name(tag)), mod.culture(culture), inside(mod.name(state))
    people = f"limit = {{ has_pop_culture = {culture} }}"
    cost = treasury(mod, tag, 0.5)
    call, war, diet = f"CALL_{state}", f"WAR_{state}", f"DIET_{state}"
    town = mod.province(max((p for p in mod.lands[tag] if state in mod.cores[p] and mod.people[p]), key=lambda p: mod.people[p][culture]))
    flag = "set_global_flag = ai_springtime"
    partner = ([] if accepted else [f"add_accepted_culture = {culture}"]) + [
        f"any_pop = {{ {people} militancy = -6 }}", f"any_pop = {{ limit = {{ has_pop_culture = {primary} }} militancy = 1 }}", "prestige = -10"]
    return [
        Page(call, tag, f"The revolutions reach our {them} subjects. Crowds in {town} demand rights and a parliament for {home}, which is not a "
                        "state now. No blood has been shed yet.", "Demonstration",
             f"The {town} Demands",
             f"Since the first news of revolution abroad, {them} students, lawyers and clergy have met openly in the coffeehouses of {town}. Today "
             f"a crowd of several thousand marched to the governor's residence under the colours of {home} and handed over a list of demands: a "
             f"free press, {them} officials, and a parliament of their own. The garrison was not ordered to fire. Conservatives in the cabinet call "
             f"it open treason, while others warn that it will not end with one town if we give the wrong answer.",
             [Choice("Send in the troops!", "send troops at once: some respect, great bitterness among them, tired soldiers", 50,
                     [flag, "prestige = 5", "war_exhaustion = 2", f"any_pop = {{ {people} militancy = 5 consciousness = 2 }}", later(war, 240)]),
              Choice("Grant them a diet of their own.", "grant a local parliament: calms them, looks weak, encourages reform", 35,
                     [flag, "prestige = -10", "plurality = 4", f"any_pop = {{ {people} militancy = -4 consciousness = 2 }}", later(diet, 300)]),
              Choice("Promise them a commission.", "promise a commission and play for time: they grow angrier", 15,
                     [flag, "prestige = -3", f"any_pop = {{ {people} militancy = 2 }}", later(war, 500)])],
             [f"year = {begins}", f"NOT = {{ year = {ends} }}", f"NOT = {{ exists = {state} }}", "is_vassal = no",
              f"any_owned_province = {{ is_core = {state} }}"],
             30, [(0.4, "has_global_flag = ai_springtime"), (0.7, "average_militancy = 3")], (begins, ends)),
        Page(war, tag, f"Months later the {them} have taken up arms and proclaimed the independence of {home} in {town}. Talks have failed. It can "
                       "still be put down, at a price.", "Rebellion",
             f"The {town} Proclamation",
             f"The unrest among our {them} subjects has become an armed rising. Last night a provisional government in {town} proclaimed the "
             f"independence of {home}, and its militia has seized the arsenal and the roads around the town. Envoys are said to be on their way to "
             f"foreign courts to ask for recognition. The general staff is certain that order can be restored, but expects a hard campaign against "
             f"a population that shelters the rebels.",
             [Choice("Order must be restored!", "crush the rising: costs money and tires the country, and breaks their resistance", 75,
                     ["prestige = 10", "war_exhaustion = 6", f"treasury = -{cost}", f"any_pop = {{ {people} militancy = -3 }}"]),
              Choice("We cannot hold them.", f"accept the independence of {home}: lose the land and much respect, but end the bloodshed", 25,
                     [f"any_owned = {{ limit = {{ is_core = {state} }} secede_province = {state} }}", "prestige = -25", "war_exhaustion = -5",
                      "badboy = -3", f"relation = {{ who = {state} value = 50 }}"])]),
        Page(diet, tag, f"The parliament we granted to the {them} has met in {town}, and now demands that they rule {us} as equal partners. Our own "
                        "people grumble.", "Voting",
             f"The Diet of {town}",
             f"The {them} diet that we granted to end the unrest has met in {town} for its first session. It was called to deliberate on schools, "
             f"roads and local taxes. Instead the deputies have resolved by a large majority that the {them} are to stand as equals beside the "
             f"ruling nation, with their own language in office, court and army. The delegation that brought us the resolution was "
             f"received coldly in the capital, where the newspapers speak of blackmail.",
             [Choice("Let us be partners in one state.", "accept them as equals: they are won over, our own people resent it", 60, partner),
              Choice("Dissolve the diet at once!", "dissolve it: a show of strength that will end in an armed rising", 40,
                     ["prestige = 5", "plurality = -3", f"any_pop = {{ {people} militancy = 5 }}", later(war, 200)])]),
    ]


def news(risen, ends):
    done = "set_country_flag = ai_springtime_news"
    return Page("NEWS", "", "Revolutions have broken out abroad, in the name of peoples who want states of their own. It is quiet here so far, but "
                            "the newspapers write of nothing else.", "news",
                "The Springtime of Nations",
                "What began as a demonstration in a single town has become a movement that no frontier stops. Peoples who have lived under foreign "
                "crowns for generations demand constitutions, parliaments and states of their own, and governments that seemed secure a year ago "
                "negotiate with students and lawyers. There has been no unrest in our own cities so far, but the newspapers report on little else, "
                "and the proclamations are read aloud in taverns and universities. The minister of police asks for the power to stop it.",
                [Choice("The press shall remain free.", "leave the press alone: people think and talk more, reform gains ground", 50,
                        [done, "plurality = 3", "any_pop = { consciousness = 1 }"]),
                 Choice("Censor them all!", "censor the press: keeps ideas out for now and annoys people", 50,
                        [done, "plurality = -3", "any_pop = { militancy = 0.5 }"])],
                ["has_global_flag = ai_springtime", "is_greater_power = yes", "NOT = { year = %d }" % (ends + 1),
                 "NOT = { has_country_flag = ai_springtime_news }"] + [f"NOT = {{ tag = {t} }}" for t in risen], 3, [], (ends - 8, ends + 1))


# ---------------------------------------------------------------- the great game

def powers(mod):
    """The independent countries with their weight in the world, the heaviest first. Subjects count for their lord."""
    def weight(tag):
        state = values(mod.history(tag))
        people = mod.population(tag) + sum(mod.population(s) for s, lord in mod.overlord.items() if lord == tag)
        return people * (0.25 + float(state.get("literacy", 0))) * (1 if state.get("civilized") == "yes" else 0.2)
    return sorted((t for t in mod.lands if t in mod.tags and t not in mod.overlord), key=lambda t: (-weight(t), t))


def contested(mod, one, two):
    """Up to three weak countries that lie between two powers."""
    # Great powers are out of reach for influence. The game ranks by prestige as well, and early on mostly by it.
    prestige = {t: float(values(mod.history(t)).get("prestige", 0)) for t in mod.lands if t not in mod.overlord}
    great = set(powers(mod)[:8]) | set(sorted(prestige, key=lambda t: (-prestige[t], t))[:10])
    ranked = []
    for tag in set(mod.lands) - great:
        capital, people = mod.capital(tag), mod.population(tag)
        if tag in (one, two) or tag not in mod.tags or tag in mod.overlord or capital is None or mod.name(tag) == tag:
            continue
        if mod.allies[tag] & {one, two} or not 300000 <= people <= 0.3 * min(mod.population(one), mod.population(two)):
            continue
        far = [mod.distance(capital, mod.lands[p]) for p in (one, two)]
        easy = 0 if values(mod.history(tag)).get("civilized") == "yes" else 150  # they are what such games are about
        ranked.append((max(far) + sum(far) / 2 - easy - min(people / 1e5, 100), tag, max(far)))
    return [tag for _, tag, far in sorted(ranked)[:3] if far < 1300]


def great_game(mod, facts):
    ranked = powers(mod)
    if len(ranked) < 2:
        return []
    one, two = ranked[:2]
    prizes = contested(mod, one, two)
    if not prizes:
        return []
    begins = mod.start + 8
    name = {t: inside(mod.name(t)) for t in (one, two, *prizes)}
    adjective = {t: mod.text.get(t + "_ADJ", mod.name(t)) for t in name}
    tension = lambda n: f"{one} = {{ change_variable = {{ which = ai_rivalry value = {n} }} }}"
    over = "set_global_flag = ai_great_game_over"
    relation = lambda t, n: f"relation = {{ who = {t} value = {n} }}"

    def ready(other):
        return ["is_greater_power = yes", f"exists = {other}", f"{other} = {{ is_greater_power = yes }}", f"NOT = {{ war_with = {other} }}"]

    running = ["has_global_flag = ai_great_game", "NOT = { has_global_flag = ai_great_game_over }"]
    split = lambda ours, theirs: [f"diplomatic_influence = {{ who = {p} value = {ours if i % 2 == 0 else theirs} }}" for i, p in enumerate(prizes)]
    partition = split(300, -200) + [f"{two} = {{ {' '.join(split(-200, 300))} }}"]
    first_prize, all_prizes = name[prizes[0]], " and ".join(name[p] for p in prizes)
    pages = [
        Page("OPEN", one, f"Our agents report that {name[two]} is gathering influence in the weaker countries between us, first of all in "
                          f"{first_prize}. The cabinet must decide whether to compete or to come to terms.", "greatpowers",
             "The Great Game",
             f"For years the interests of {name[one]} and {name[two]} have drawn closer to each other, and no two powers in the world now "
             f"weigh as much. Between them lie weaker states that neither can leave to the other. Dispatches from {first_prize} now "
             f"report {adjective[two]} officers who travel as merchants and {adjective[two]} surveyors on roads that lead to our frontier. The "
             f"foreign ministry is convinced that a contest for the lands between us has begun, and that whoever hesitates has lost it.",
             [Choice("They shall find us prepared.", "take up the contest: relations sour, respect grows", 85,
                     ["set_global_flag = ai_great_game", "set_variable = { which = ai_rivalry value = 2 }", "prestige = 10",
                      f"leave_alliance = {two}", relation(two, -100), f"{two} = {{ {later('ANSWER', 14)} }}"]),
              Choice("There is room for both of us.", "seek an understanding: relations improve, it looks timid, the contest goes on more quietly", 15,
                     ["set_global_flag = ai_great_game", "set_variable = { which = ai_rivalry value = 0 }", "prestige = -10", relation(two, 75)])],
             [f"year = {begins}", f"NOT = {{ year = {begins + 10} }}"] + ready(two), 18, [], (begins, begins + 10)),
        Page("ANSWER", two, f"We learn that {name[one]} has decided to contest our influence in the weaker countries between us.", "Spies",
             f"The {adjective[one]} Memorandum",
             f"A memorandum of the {adjective[one]} foreign ministry has come into the hands of our ambassador. It names {name[two]} as the "
             f"chief rival of {name[one]}, and lists the courts where our influence is to be broken: {all_prizes}. Money has been set aside, and "
             f"officers who know the languages are being recalled from their regiments. Our own agents in these countries are few and badly paid. "
             f"The ambassador urges us to answer in kind before it is too late.",
             [Choice("Two can play this game.", "match them: costs money, relations sour further", 70,
                     [f"treasury = -{treasury(mod, two, 0.5)}", "prestige = 5", relation(one, -75), tension(1)]),
              Choice("We will not be provoked.", "take no notice: looks weak, keeps the peace", 30, ["prestige = -10", relation(one, 25)])]),
    ]
    for i, prize in enumerate(prizes):
        mover, other = (one, two) if i % 2 == 0 else (two, one)
        first = begins + 3 + 5 * i
        move, reply = f"MOVE_{prize}", f"REPLY_{prize}"
        gold, theirs = treasury(mod, mover, 0.6), treasury(mod, other, 0.6)
        court = mod.province(mod.capital(prize))
        influence = lambda n: f"diplomatic_influence = {{ who = {prize} value = {n} }}"
        # GFM has a reason for war that was made for this. It is meant for uncivilized countries.
        wild = values(mod.history(prize)).get("civilized") != "yes"
        cb = "great_game_cb" if mod.digest.get("gfm") and wild else "make_puppet"
        pages += [
            Page(move, mover, f"The court of {name[prize]} in {court} wavers between us and {name[other]}. We can win it with a mission and money, or "
                              "force it.", "Outside_influences",
                 f"The {court} Question",
                 f"The government of {name[prize]} has long kept its independence by playing its stronger neighbours against each other. Now its "
                 f"treasury is empty, and an envoy of {name[other]} has been received in {court} with unusual honours. Our own "
                 f"resident reports that a mission with money and instructors would still find open doors there. The generals consider this a waste "
                 f"of time: an expedition could settle the matter within a year, whatever {name[other]} may think of it.",
                 [Choice("Send a mission with gold.", "send money and advisers: gains influence there", 50,
                         [f"treasury = -{gold}", influence(150), relation(prize, 100), tension(1), f"{other} = {{ {later(reply, 10)} }}"]),
                  Choice("Prepare an expedition!", f"prepare an expedition: a reason for war to make {name[prize]} our puppet; the world "
                                                    "disapproves and the rival is furious", 30,
                         [f"casus_belli = {{ target = {prize} type = {cb} months = 24 }}", "badboy = 3", f"leave_alliance = {prize}",
                          relation(prize, -150), relation(other, -75), tension(2), f"{other} = {{ {later(reply, 10)} }}"]),
                  Choice("It is none of our concern.", "stay out: looks timid, the rival is pleased", 20,
                         ["prestige = -15", relation(other, 25), tension(-1)])],
                 running + [f"year = {first}", f"NOT = {{ year = {first + 10} }}", f"exists = {prize}",
                            f"{prize} = {{ is_vassal = no is_greater_power = no }}", f"NOT = {{ war_with = {prize} }}"] + ready(other),
                 20, [], (first, first + 10)),
            Page(reply, other, f"{opening(name[mover])} has made a move to bring {name[prize]} under its influence, by gold or by threats, we do not "
                               "know yet which.", "treaty",
                 f"The {adjective[mover]} Mission to {court}",
                 f"Our envoy in {court} reports that {adjective[mover]} officers have been seen at the palace, and that ministers who were our friends "
                 f"no longer receive him. Whether {name[prize]} was bought or threatened he cannot say. The consequences are plain in either case: if "
                 f"nothing is done, {name[mover]} will soon decide who governs there, and our merchants and our frontier will be at its mercy. "
                 f"Part of the cabinet wants to outbid the {adjective[mover]} mission, others demand a note that leaves no doubt.",
                 [Choice("Whatever they offer, offer more.", "spend more than the rival: regains influence there", 45,
                         [f"treasury = -{theirs}", influence(150), relation(prize, 50), tension(1)]),
                  Choice("They must withdraw at once!", "a sharp note to the rival: respect at home, worse relations", 35,
                         ["prestige = 10", relation(mover, -100), tension(2)]),
                  Choice("Let them have it.", "let it pass: costs respect and influence there, calms things", 20,
                         ["prestige = -15", influence(-100), relation(mover, 50), tension(-1)])]),
        ]
    climax, settled = begins + 15, begins + 28
    fight = f"war = {{ target = {two} attacker_goal = {{ casus_belli = humiliate }} defender_goal = {{ casus_belli = humiliate }} call_ally = yes }}"
    pages += [
        Page("CRISIS", one, f"After years of rivalry a clash between our men and those of {name[two]} on the border of {first_prize} brings both "
                            "powers to the edge of war.", "crisis",
             f"The {adjective[prizes[0]]} Incident",
             f"The rivalry between {name[one]} and {name[two]} has claimed its first dead. On the border of {first_prize} a "
             f"{adjective[two]} detachment and an escort of ours met at dawn, and eleven of our men did not return. Each side "
             f"says that the other fired first. The reserves are being called up in both countries, and crowds in the capital demand "
             f"satisfaction. An ultimatum has been drafted. So has an invitation to a conference that would divide the disputed lands by treaty.",
             [Choice("Send the ultimatum!", "an ultimatum to the rival: relations collapse, their answer decides over war and peace", 55,
                     ["prestige = 10", f"leave_alliance = {two}", relation(two, -150), f"{two} = {{ {later('ULTIMATUM', 7)} }}"]),
              Choice("Invite them to a conference.", f"a conference that divides {all_prizes} between the two and ends the rivalry", 45,
                     [over, "prestige = -10", "badboy = -3", relation(two, 150)] + partition)],
             running + [f"year = {climax}", "check_variable = { which = ai_rivalry value = 6 }"] + ready(two), 10, [], (climax, settled)),
        Page("ULTIMATUM", two, f"{opening(name[one])} has sent us an ultimatum after a deadly border clash: withdraw from the countries between us, "
                               "or it is war.", "Harassment",
             f"The {adjective[one]} Ultimatum",
             f"'The government of {name[one]} expects within seven days the recall of all officers, agents and advisers of {name[two]} from "
             f"{all_prizes}. It will regard any other answer as a declaration of war.'\n\nThe {adjective[one]} ambassador handed over this note at "
             f"noon and has asked for his passports. The general staff declares that the army is ready, but cannot promise a short war. If "
             f"we give way, we give up the work of a generation, and every court will know it.",
             [Choice("Let them come!", f"refuse: {name[one]} declares war at once, with all allies", 55,
                     [over, "prestige = 10", relation(one, -200), f"{one} = {{ {fight} }}"]),
              Choice("We have no choice but to yield.", "give in: a humiliation, and the end of the rivalry", 45,
                     [over, "prestige = -35", relation(one, 25)] + split(-200, -200) + [f"{one} = {{ prestige = 25 }}"])],
),
        Page("TREATY", one, f"The rivalry with {name[two]} has cooled without a war. Their ambassador proposes a treaty that divides the countries "
                            "between us into spheres.", "Alliance",
             f"The {adjective[one]}-{adjective[two]} Convention",
             f"The {adjective[two]} ambassador has come to us with an interesting proposal. A generation of rivalry has cost both powers dearly and "
             f"brought neither a decision. {opening(name[two])} is now prepared to divide the disputed countries by treaty: each side would "
             f"recognise the influence of the other in its own part, and both would recall their agents from the rest. Many in the ministry have "
             f"spent their careers in this contest, and call the convention a betrayal of those who died for it.",
             [Choice("We accept the proposal.", f"sign: divides {all_prizes} between the two, much better relations, some call it weakness", 80,
                     [over, "prestige = -5", "badboy = -3", relation(two, 200)] + partition),
              Choice("We will do as we please there.", "decline: proud, and the distrust remains", 20,
                     [over, "prestige = 15", "badboy = 2", relation(two, -150)])],
             running + [f"year = {settled}"] + ready(two), 12, [], (settled, settled + 10)),
    ]
    history = [f"The countries they compete for: " + "; ".join(
        f"{mod.name(t)}, {mod.population(t) / 1e6:.1f} million people, mostly {mod.culture(state.get('primary_culture', 'unknown'))}, "
        f"religion {mod.text.get(state.get('religion'), state.get('religion'))}" for t in prizes for state in [values(mod.history(t))])]
    for tag in (one, two):
        history += ["", f"History of {mod.name(tag)}, as its own government tells it:"] + facts(tag)
    return [Story(mod, "great_game", "The Great Game", f"{opening(name[one])} and {name[two]} are the two strongest powers, and compete for "
                  f"influence in weaker countries: {', '.join(name[p] for p in prizes)}.", begins, pages, history)]
