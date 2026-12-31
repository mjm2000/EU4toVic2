#!/usr/bin/env python3
"""Adds the cultures, religions and tags of the EU4 mod Divided Colonies to the converter's data.

Run it again after changing the tables below or the mod; what it wrote before gets replaced.
Then run make_gfm.py, which builds on these files.
"""
import colorsys, hashlib
from pdx import *

MOD = EU4MODS / "divided_colonies"
ADDONS = sorted(p for p in EU4MODS.glob("dc_*_colonizers") if p.is_dir())
OUT = CONF / "DividedColonies"

# DC culture -> Vic2 culture of the same people
SAME = {
    "yankee": "yankee", "dixie": "dixie", "anglo_canadian": "anglo_canadian", "australian": "australian",
    "caledonian": "nova_scotian", "wladfan": "y_wladfan", "hibernian": "celtic_american",
    "canadien": "french_canadian", "haitian": "afro_antillean", "afro_american": "afro_american",
    "caribeno": "caribeno", "granadan": "north_andean", "centroamericano": "central_american",
    "peruano": "south_andean", "chileno": "south_andean", "spanish_american": "americano", "sudeste": "brazilian",
    "boer": "boer", "teuto_brazilian": "hunsrik", "colonial_german": "amerikaner",
    "nysvensk": "nyasverigian", "vinlander": "vinlander", "italo_american": "italoamericano",
    "polonian": "nowyswiat", "new_magyar": "ujvilag", "neo_romanian": "lumenoua",
    "huaqiao": "dongren", "qingqiuan": "dongren", "tusan": "dongren", "zhourao": "dongren",
    "kaiganese": "dongren", "nikkei": "dongren", "gyopo": "dongren",
    "russian_american": "alaskan", "neo_illyrian": "novisvet", "neo_hellene": "neokosmi",
}
# Settlers from East Asia outside of the Americas. These rules come before the ones above.
ASIANS = "huaqiao qingqiuan tusan zhourao kaiganese nikkei gyopo"
REGIONAL = [
    ("nanren", ASIANS, "region = oceania_superregion"),
    ("naiyeren", ASIANS, "region = east_indies_superregion"),
]
# In a mod that includes Divided Colonies, a culture whose name was taken has "dc_" in front of it, and the name belongs to the other one.
INCLUDED = [("new_lusitanian", "dc_lusitanian"), ("lusitanian", "lusitanian")]
NEO, LAT = "neo_european_cultures", "latin_american_cultures"
# DC culture -> (new Vic2 culture, group, culture to borrow names from if the mod has too few)
NEW = {
    "english_creole": ("english_creole", NEO, "yankee"),
    "acadian": ("acadian", NEO, "french_canadian"),
    "french_creole": ("french_creole", NEO, "french_canadian"),
    "french_american": ("french_american", NEO, "french_canadian"),
    "plantagenian": ("plantagenian", NEO, "french_canadian"),
    "tejano": ("tejano", LAT, "mexican"),
    "californio": ("californio", LAT, "mexican"),
    "nuevomexicano": ("nuevomexicano", LAT, "mexican"),
    "chicano": ("chicano", LAT, "mexican"),
    "criollo": ("criollo", LAT, "platinean"),
    "spanish_mestizo": ("spanish_mestizo", LAT, "mexican"),
    "nou_catala": ("nou_catala", LAT, "catalan"),
    "amerikanuak": ("amerikanuak", LAT, "basque"),
    "nordeste": ("nordeste", LAT, "brazilian"),
    "gaucho": ("gaucho", LAT, "brazilian"),
    "lusitanian": ("new_lusitanian", LAT, "brazilian"),  # "lusitanian" is the ancient people here
    "luso_creole": ("luso_creole", LAT, "brazilian"),
    "portuguese_american": ("portuguese_american", LAT, "brazilian"),
    "knickerbocker": ("knickerbocker", NEO, "nieuwereld"),
    "antillean": ("dutch_antillean", NEO, "surinamian"),
    "deitsch": ("deitsch", NEO, "amerikaner"),
    "crucian": ("crucian", NEO, "nyasverigian"),
    "nydansk": ("nydansk", NEO, "nyasverigian"),
    "uusisuomi": ("uusisuomi", NEO, "finnish"),
    "talian": ("talian", LAT, "italoamericano"),
    "cocoliche": ("cocoliche", LAT, "italoamericano"),
    "new_curonian": ("new_curonian", NEO, "latvian"),
    "new_lithuanian": ("new_lithuanian", NEO, "lithuanian"),
    "herrnhuter": ("herrnhuter", NEO, "czech"),
    "russian_creole": ("russian_creole", NEO, "alaskan"),
    "new_ruthenian": ("new_ruthenian", NEO, "ukrainian"),
}
# whose slaves speak whose language
CARIB = "region = carribeans_region"
SLAVES = [
    ("afro_caribbean", CARIB, "yankee dixie anglo_canadian australian caledonian wladfan english_creole hibernian afro_american"),
    ("afro_american", "", "yankee dixie anglo_canadian australian caledonian wladfan english_creole hibernian knickerbocker afro_american "
                           "huaqiao qingqiuan tusan zhourao kaiganese nikkei gyopo"),
    ("afro_antillean", "", "acadian canadien haitian french_creole french_american plantagenian"),
    ("afro_brazilian", "", "nordeste sudeste gaucho lusitanian dc_lusitanian luso_creole portuguese_american"),
    ("afro_caribeno", "", "tejano californio nuevomexicano caribeno granadan centroamericano peruano chileno chicano criollo nou_catala "
                          "amerikanuak spanish_american spanish_mestizo"),
    ("afro_norse", "", "antillean boer deitsch teuto_brazilian colonial_german nysvensk crucian nydansk vinlander uusisuomi new_curonian new_lithuanian"),
    ("afro_italian", "", "talian cocoliche italo_american"),
    ("afro_slavic", "", "polonian herrnhuter russian_creole new_ruthenian russian_american neo_illyrian"),
    ("afro_carpathian", "", "new_magyar neo_romanian"),
    ("afro_greek", "", "neo_hellene"),
]
# frames of the icon strip follow the 83 the converter had
RELIGIONS = {"baptist": ("Baptist", 84), "quaker": ("Quaker", 85), "methodist": ("Methodist", 86), "unitarian": ("Unitarian", 87), "mormon": ("Mormon", 88)}

# DC tag -> (Vic2 tag, GFM tag if another)
COUNTRIES = {
    "ACD": "ACA", "ALK": "LSK", "ERU": "RPL", "ATC": "CRB", "BLV": "BOL", "CTR": "COS", "DOM": "DOM", "ECU": "ECU", "DIX": "CSA", "FST": "FSA", "ELS": "ELS", "ENI": "MSK",
    "EOE": "UOR", "GCL": "GCO", "GTL": "GUA", "GYA": "GUY", "NGY": "SUR", "HND": "HON", "ILN": "UIL", "MRT": "MRU", "NEG": "NEN", "NFL": "NEW",
    "ENY": "UNY", "NRG": "NIC", "PBC": "PBC", "PGN": "PTG", "PMN": "MGR", "PMR": "MAR", "PMT": "MGO", "RGR": "RGR",
    "RGS": "RGS", "SAF": "SAF", "TXS": "TEX", "URU": "URU", "YUC": "YUC", "VAS": "NOV",
}

BEGIN, END = "# Divided Colonies - made by tools/make_divided_colonies.py", "# end of Divided Colonies"


csv = lambda key, name: key + ";" + ";".join([name] * 13) + ";x"


def put_block(path, body, enc, before=None):
    """Replaces our marked block, or adds it (at the end, or before the given text)."""
    t = path.read_bytes().decode(enc)
    nl = "\r\n" if "\r\n" in t else "\n"
    t = t.replace("\r\n", "\n")
    begin, end = BEGIN, END
    if path.suffix == ".csv":
        # Vic2 counts semicolons here. A comment or an empty line would shift every text in the game, so our marks are proper rows.
        t = re.sub(r"\n?" + re.escape(BEGIN) + ".*?" + re.escape(END) + r"\n?", "", t, flags=re.S)
        begin, end = (csv("DIVIDED_COLONIES_" + a, BEGIN[2:]) for a in ("BEGIN", "END"))
    t = re.sub(r"\n?" + re.escape(begin) + ".*?" + re.escape(end) + r"\n?", "", t, flags=re.S)
    block = ("" if path.suffix == ".csv" else "\n") + begin + "\n" + body.rstrip("\n") + "\n" + end + "\n"
    if before:
        assert t.count(before) == 1, (path, before)
        t = t.replace(before, block.lstrip("\n") + before)
    else:
        t = t.rstrip("\n") + "\n" + block
    path.write_bytes(t.replace("\n", nl).encode(enc))


def names(items):
    out, seen = [], set()
    for x in items:
        x = x.split("#")[0].strip().strip("-").replace('"', "")
        try:
            x.encode("cp1252")
        except UnicodeEncodeError:
            continue
        if x and x not in seen:
            seen.add(x); out.append(x)
    return out


def main():
    OUT.mkdir(exist_ok=True)
    dc = {}
    vanilla = {k for f in glob.glob(str(EU4 / "common/cultures/*.txt")) for _, g in tree(read(f)) for k, v in g if isinstance(v, list)}
    skip = {"male_names", "female_names", "dynasty_names", "country", "province"}
    for m in (MOD, *ADDONS):
        for f in sorted(glob.glob(str(m / "common/cultures/*.txt"))):
            for _, g in tree(read(f)):
                for k, v in g:
                    if isinstance(v, list) and k not in vanilla and k not in skip:
                        dc[k] = dict((a, b) for a, b in v if isinstance(b, list))
    assert set(dc) == set(SAME) | set(NEW), set(dc) ^ (set(SAME) | set(NEW))
    slaves = " ".join(x[2] for x in SLAVES).split()
    assert set(slaves) == set(dc) | {"dc_lusitanian"}, set(slaves) ^ set(dc)

    loc = {}
    for m in (MOD, *ADDONS):
        loc.update(yml_loc(glob.glob(str(m / "localisation/*l_english.yml"))))

    # cultures
    cd = CONF / "culture_definitions.txt"
    text = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), "", read(cd, "cp1252"), flags=re.S)
    defs = {k: dict(v) for _, g in tree(text) for k, v in g if isinstance(v, list)}
    taken = [k for k, _, _ in NEW.values() if k in defs]
    assert not taken, taken
    for target in SAME.values():
        assert target in defs, target
    body, group = [], None
    for src, (name, grp, like) in sorted(NEW.items(), key=lambda x: (x[1][1], x[1][0])):
        if grp != group:
            if group: body.append("}")
            body.append(grp + " = {"); group = grp
        first = names([n for _, n in dc[src].get("male_names", [])])
        last = names([n for _, n in dc[src].get("dynasty_names", [])])
        if len(first) < 20: first = names(first + [n for _, n in defs[like]["first_names"]])
        if len(last) < 20: last = names(last + [n for _, n in defs[like]["last_names"]])
        h = hashlib.md5(name.encode()).digest()
        r, g, b = (round(255 * c) for c in colorsys.hsv_to_rgb(h[0] / 256, .45 + h[1] / 640, .55 + h[2] / 640))
        body += [f"\t{name} = {{", f"\t\tcolor = {{ {r} {g} {b} }}",
                 "\t\tfirst_names = { " + " ".join(f'"{x}"' for x in first) + " }",
                 "\t\tlast_names = { " + " ".join(f'"{x}"' for x in last) + " }", "\t}"]
    body += ["}", "zzz_religions = {"]
    # Religions double as cultures for the converter's religious decisions
    sample = defs["zzz_religion_protestant"]
    fmt = lambda v: "{ " + " ".join(f'"{x}"' for _, x in v) + " }"
    for r in RELIGIONS:
        if r != "mormon":
            body += [f"\tzzz_religion_{r} = {{", "\t\tcolor = { 100 100 100 }", f"\t\tfirst_names = {fmt(sample['first_names'])}",
                     f"\t\tlast_names = {fmt(sample['last_names'])}", "\t}"]
    body.append("}")
    put_block(cd, "\n".join(body), "cp1252")

    cult = [csv(n, loc.get(s, n.replace("_", " ").title())) for s, (n, _, _) in sorted(NEW.items())]
    put_block(BLANK / "localisation/0_Cultures.csv", "\n".join(cult + [csv("nyasa", "Nyasa")]), "cp1252")

    # culture maps
    lines = ["# Cultures of the EU4 mod Divided Colonies. Used before culture_map.txt when the save has the mod.", "# Made by tools/make_divided_colonies.py", ""]
    for v, src, where in REGIONAL:
        lines.append(f"link = {{ vic2 = {v} " + " ".join("eu4 = " + s for s in src.split()) + f" {where} }}")
    for s in sorted(dc):
        lines.append(f"link = {{ vic2 = {SAME.get(s) or NEW[s][0]} eu4 = {s} }}")
    (OUT / "culture_map.txt").write_text("\n".join(lines) + "\n")
    lines = ["# Used before culture_map.txt of this folder when another mod, such as the output of CK2ToEU4, includes Divided Colonies.",
             "# Made by tools/make_divided_colonies.py", ""] + [f"link = {{ vic2 = {v} eu4 = {s} }}" for v, s in INCLUDED]
    (OUT / "culture_map_included.txt").write_text("\n".join(lines) + "\n")
    lines = ["# Slaves of the cultures of the EU4 mod Divided Colonies. Used before culture_map_slaves.txt when the save has the mod.", "# Made by tools/make_divided_colonies.py", ""]
    for v, where, src in SLAVES:
        lines.append(f"link = {{ vic2 = {v} " + " ".join("eu4 = " + s for s in src.split()) + (" " + where if where else "") + " }")
    (OUT / "culture_map_slaves.txt").write_text("\n".join(lines) + "\n")

    # religions
    rel = {k: dict(v) for f in glob.glob(str(MOD / "common/religions/*.txt")) for g, b in tree(read(f)) for k, v in b if isinstance(v, list)}
    body = []
    for r, (_, icon) in RELIGIONS.items():
        c = " ".join(f"{int(x) / 255:.2f}" for _, x in rel[r]["color"])
        if r != "mormon":
            body += [f"\t{r} = {{", f"\t\ticon = {icon}", f"\t\tcolor = {{ {c} }}", "\t}"]
    put_block(CONF / "religion_definitions.txt", "\n".join(body), "utf-8", before="\torthodox = {\n")
    p = CONF / "religion_definitions.txt"  # the converter's Mormons borrow the icon of Lollards
    p.write_bytes(re.sub(rb"(mormon = \{[^}]*?icon = )\d+", rb"\g<1>88", p.read_bytes()))
    put_block(CONF / "religion_map.txt", "\n".join(f"link = {{ v2 = {r} eu4 = {r} }}" for r in RELIGIONS), "utf-8")
    put_block(BLANK / "localisation/0_Religions.csv", "\n".join(
        [csv(r, n) for r, (n, _) in RELIGIONS.items()] +
        [csv("zzz_religion_" + r, "\xa7HReligion\xa7!: " + n) for r, (n, _) in RELIGIONS.items() if r != "mormon"]), "cp1252")

    # countries
    tagset = {}
    for m in (MOD, *ADDONS):
        for f in glob.glob(str(m / "common/country_tags/*.txt")):
            for t, n in re.findall(r'^\s*([A-Z0-9]{3})\s*=\s*"countries/([^"]+)\.txt"', read(f), re.M):
                tagset[t] = loc.get(t, n)
    lines = ["# Nations of the EU4 mod Divided Colonies which exist in Vic2. All others added by the mod get a new Vic2 tag, with their name, colors and flag.",
             "# Rules in ../country_mappings.txt aren't used for tags the mod adds. Made by tools/make_divided_colonies.py", ""]
    for t, v in COUNTRIES.items():
        lines.append(f"link = {{ eu4 = {t} v2 = {v} }} # {tagset[t]}")
    (OUT / "country_mappings.txt").write_text("\n".join(lines) + "\n")

    # subjects
    p = CONF / "agreement_types.txt"
    t = p.read_bytes().decode("utf-8")
    if "dc_confederated_state" not in t:
        p.write_bytes(t.replace("vassals = { ", "vassals = { dc_confederated_state ", 1).encode("utf-8"))

    # icons
    from PIL import Image
    icons = Image.open(MOD / "gfx/interface/icon_religion.dds").convert("RGBA")
    strip_ = BLANK / "gfx/interface/icon_religion.dds"
    old = Image.open(strip_).convert("RGBA")
    base = old.crop((0, 0, 83 * 32, 32))
    new = Image.new("RGBA", (88 * 32, 32))
    new.paste(base, (0, 0))
    for r, (_, frame) in RELIGIONS.items():
        i = int(rel[r]["icon"])
        new.paste(icons.crop(((i - 1) * 64, 0, i * 64, 64)).resize((32, 32), Image.LANCZOS), ((frame - 1) * 32, 0))
    new.save(strip_)
    gfx = BLANK / "interface/general_gfx.gfx"
    t = gfx.read_bytes()
    gfx.write_bytes(re.sub(rb"noOfFrames = 8[38]\b", b"noOfFrames = 88", t))


main()
