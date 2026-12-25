#!/usr/bin/env python3
"""check_output.py MOD_FOLDER [gfm] - looks for references to things that don't exist in a converted mod."""
import sys
from pdx import *

M = Path(sys.argv[1]); BASE = GFM if len(sys.argv) > 2 else VIC2
bad = collections.defaultdict(collections.Counter)
first = lambda *ps: next((p for p in ps if p.exists()), None)
R = lambda p: read(p, "cp1252")
f = lambda rel: first(M / rel, BASE / rel, VIC2 / rel)
allf = lambda rel, ext="*.txt": {Path(p).name: p for b in (VIC2, BASE, M) for p in sorted(glob.glob(str(b / rel / ext)))}.values()
flat = lambda items: [(a, b) for a, b in items if isinstance(b, str)]
def walk(items):
    for a, b in items:
        yield a, b
        if isinstance(b, list): yield from walk(b)

t = R(M / "common/countries.txt")
TAG = tags(M / "common/countries.txt"); dyn = set(re.findall(r"^([A-Z0-9]{3})\s*=", t[t.find("dynamic_tags"):], re.M))
raw = re.findall(r"^([A-Z0-9]{3})\s*=", t, re.M)
for x, n in collections.Counter(raw).items():
    if n > 1: bad["tag twice"][x] += 1
low = collections.Counter(v.lower() for v in TAG.values())
bad["country file shared"].update({k: n for k, n in low.items() if n > 1})
CULT = {}; 
for g, b in tree(R(M / "common/cultures.txt")):
    for k, v in b:
        if isinstance(v, list):
            if k in CULT: bad["culture in two groups"][k] += 1
            CULT[k] = g
            pt = dict(flat(v)).get("primary")
            if pt and pt not in TAG: bad["culture primary tag"][pt] += 1
        elif k == "union" and v not in TAG: bad["culture union tag"][v] += 1
        elif k in ("leader",) and v == "": bad["culture leader"][g] += 1
CGR = set(CULT.values())
REL, icons = {}, {}
for g, b in tree(R(M / "common/religion.txt")):
    for k, v in b:
        if isinstance(v, list):
            if k in REL: bad["religion twice"][k] += 1
            REL[k] = g; icons[k] = int(dict(flat(v))["icon"])
fr = int(re.search(r'icon_religion\.\w+"\s*noOfFrames\s*=\s*(\d+)', R(f("interface/general_gfx.gfx")))[1])
bad["religion icon out of strip"].update(k for k, i in icons.items() if i > fr)
RGRP = set(REL.values())
GOV = {k for k, _ in tree(R(f("common/governments.txt")))}
NV = {k for k, _ in tree(R(f("common/nationalvalues.txt")))} if f("common/nationalvalues.txt") else set()
ISS = {k: {a for a, x in v if isinstance(x, list)} for _, b in tree(R(f("common/issues.txt"))) for k, v in b if isinstance(v, list)}
IDEO = {k for _, b in tree(R(f("common/ideologies.txt"))) for k, v in b if isinstance(v, list)}
TECH = {k for p in allf("technologies") for k, _ in tree(R(p))} | {k for p in allf("inventions") for k, _ in tree(R(p))}
GOODS = {k for _, b in tree(R(f("common/goods.txt"))) for k, v in b if isinstance(v, list)}
POPT = {Path(p).stem for p in allf("poptypes")}
UNIT = {k for p in allf("units") for k, _ in tree(R(p))}
defs = {int(l.split(";")[0]): l for l in R(f("map/definition.csv")).splitlines() if l.split(";")[0].isdigit()}
sea = set(map(int, re.search(r"sea_starts\s*=\s*\{([^}]*)\}", strip(R(f("map/default.map"))))[1].split()))
REG = {k: [int(x) for _, x in b if x.isdigit()] for k, b in tree(R(f("map/region.txt"))) if isinstance(b, list)}
inreg = {p for v in REG.values() for p in v} - sea
LOC = csv_loc([str(p) for b in ((M, BASE, VIC2) if BASE != VIC2 else (M, VIC2)) for p in sorted((b / "localisation").glob("*.csv"))])

# a line without enough semicolons shifts all texts after it
for p in sorted((M / "localisation").glob("*.csv")):
    orig = BASE / "localisation" / p.name
    if orig.exists() and orig.read_bytes() == p.read_bytes(): continue
    if p.name.startswith("0_z_GFM_"): continue
    for n, l in enumerate(p.read_bytes().rstrip(b"\n").split(b"\n"), 1):
        if l.count(b";") < 13: bad["broken localisation line"][f"{p.name}:{n}"] += 1

party = {}
for x, n in TAG.items():
    p = first(M / f"common/countries/{n}.txt", BASE / f"common/countries/{n}.txt", VIC2 / f"common/countries/{n}.txt")
    if not p: bad["no country file"][x] += 1; continue
    b = tree(R(p)); party[x] = set()
    if not any(k == "color" for k, _ in b): bad["no color"][x] += 1
    for k, v in b:
        if k != "party": continue
        d = dict(flat(v)); party[x].add(d.get("name"))
        if d.get("ideology") not in IDEO: bad["party ideology"][d.get("ideology")] += 1
        for a, y in d.items():
            if a in ISS and y not in ISS[a]: bad["party issue"][f"{a}={y}"] += 1
    for s in ["", "_communist", "_fascist", "_monarchy", "_republic"] + ([f"_slot{i}" for i in "1234"] if BASE == GFM else []):
        if not (M / f"gfx/flags/{x}{s}.tga").exists() and not (VIC2 / f"gfx/flags/{x}{s}.tga").exists(): bad["no flag " + s][x] += 1
    if x not in LOC: bad["no name"][x] += 1

PD, owner = {}, {}
for p in glob.glob(str(M / "history/provinces/**/*.txt"), recursive=True):
    i = int(re.match(r"\d+", os.path.basename(p))[0] if (os := __import__("os")) else 0)
    b = tree(R(p))
    if i in PD and PD[i] != b: bad["two different province files"][i] += 1
    PD[i] = b
    if i not in defs or i in sea: bad["province file for no land"][i] += 1
    for k, v in b:
        if k in ("owner", "controller", "add_core") and v not in TAG: bad["province tag"][v] += 1
        if k == "owner": owner[i] = v
        if k == "trade_goods" and v not in GOODS: bad["trade goods"][v] += 1
for i, b in PD.items():
    if i not in owner:
        for k in ("is_slave", "state_building", "party_loyalty"):  # these mean nothing without an owner
            if any(a == k for a, _ in b): bad[k + " without owner"][i] += 1
import re
_names = (M / "localisation/0_Names.csv").read_text("cp1252", errors="replace")
for t, n in re.findall(r"(?m)^([A-Z][A-Z0-9]{2}(?:_ADJ)?);([^;]*)", _names):
    if "_" in n: bad["raw or damaged name"][t + "=" + n] += 1
# vanilla history gets read along with ours unless we have the same path
low_paths = {str(p.relative_to(M)).lower() for p in (M / "history").rglob("*.txt")}
for sub in ("provinces", "wars"):
    for p in (VIC2 / "history" / sub).rglob("*.txt"):
        if str(p.relative_to(VIC2)).lower() not in low_paths: bad["vanilla history leaks in"][p.name] += 1
bad["region province without history"].update(inreg - set(PD))
pops, tot, cult, relg = {}, 0, collections.Counter(), collections.Counter()
for p in glob.glob(str(M / "history/pops/1836.1.1/*.txt")):
    for i, b in tree(R(p)):
        i = int(i)
        if i in pops: bad["pops twice"][i] += 1
        pops[i] = 1
        if i not in inreg: bad["pops outside of regions"][i] += 1
        for k, v in b:
            d = dict(flat(v)); n = int(d.get("size", 0)); tot += n
            cult[d["culture"]] += n; relg[d["religion"]] += n
            if k not in POPT: bad["pop type"][k] += 1
            if d["culture"] not in CULT: bad["pop culture"][d["culture"]] += 1
            if d["religion"] not in REL: bad["pop religion"][d["religion"]] += 1
            if n < 0: bad["pop negative"][i] += 1
bad["owned without pops"].update(set(owner) - set(pops))

for p in sorted(glob.glob(str(M / "history/countries/*.txt"))):
    x = Path(p).name[:3]; b = tree(R(p)); d = dict(flat(b))
    if x not in TAG: bad["history of no country"][x] += 1; continue
    if "capital" in d and (int(d["capital"]) not in PD): bad["capital"][f"{x} {d['capital']}"] += 1
    if x in owner.values() and "capital" not in d: bad["living without capital"][x] += 1
    for k, v in flat(b):
        if k in ("primary_culture", "culture") and v not in CULT: bad["country culture"][v] += 1
        elif k == "religion" and v not in REL: bad["country religion"][v] += 1
        elif k == "government" and v not in GOV: bad["government"][v] += 1
        elif k == "nationalvalue" and v not in NV: bad["national value"][v] += 1
        elif k in ISS and v not in ISS[k]: bad["reform"][f"{k}={v}"] += 1
        elif k == "ruling_party" and v not in party.get(x, ()): bad["ruling party"][f"{x} {v}"] += 1
        elif v == "1" and k not in TECH and k not in ISS and k not in ("capital", "consciousness", "nonstate_consciousness", "plurality", "literacy", "prestige"): bad["technology"][k] += 1
    for k, v in b:
        if k == "upper_house":
            for a, _ in v:
                if a not in IDEO: bad["upper house"][a] += 1
for x in TAG:
    if x not in dyn and not list((M / "history/countries").glob(x + "*.txt")): bad["no history"][x] += 1
port = set()
cur = None
for l in strip(R(f("map/positions.txt"))).splitlines():
    m = re.match(r"\s{0,1}(\d+)\s*=", l)
    if m: cur = int(m[1])
    if "naval_base" in l and "{" in l: port.add(cur)
for p in glob.glob(str(M / "history/units/*.txt")):
    for k, v in tree(R(p)):
        if k in ("army", "navy"):
            loc = dict(flat(v)).get("location")
            if k == "navy" and loc and int(loc) in sea: continue
            if not loc or int(loc) not in PD: bad[k + " location"][f"{Path(p).name[:3]} {loc}"] += 1
            elif k == "navy" and int(loc) not in port: bad["navy without port"][f"{Path(p).name[:3]} {loc}"] += 1
            for a, w in v:
                if a in ("regiment", "ship"):
                    q = dict(flat(w))
                    if q.get("type") not in UNIT: bad["unit"][q.get("type")] += 1
                    if a == "regiment" and int(q.get("home", 0)) not in PD: bad["regiment home"][q.get("home")] += 1
        elif k and re.fullmatch("[A-Z0-9]{3}", k) and k not in TAG: bad["relation"][k] += 1
for p in glob.glob(str(M / "history/diplomacy/*.txt")) + glob.glob(str(M / "history/wars/*.txt")):
    for k, v in walk(tree(R(p))):
        if k in ("first", "second", "add_attacker", "add_defender", "actor", "receiver") and v not in TAG: bad["diplomacy"][v] += 1

# scripts: ours only, unless "all"
skip = {"AND", "NOT", "FROM", "THIS"}
for kind in ("events", "decisions"):
    for p in sorted((M / kind).glob("*.txt")):
        orig = BASE / kind / p.name
        own = not orig.exists() or orig.read_bytes() != p.read_bytes()
        t = strip(R(p))
        if own and t.count("{") != t.count("}"): bad["braces"][p.name] += t.count("{") - t.count("}")
        for k, v in walk(tree(R(p))):
            w = "" if own else " (GFM's own files)"
            if k and k.isdigit() and isinstance(v, list) and int(k) > 0 and int(k) not in defs and int(k) > 100: bad["script province" + w][f"{p.name} {k}"] += 1
            if k in ("owns", "controls", "province_id") and isinstance(v, str) and v.isdigit() and (int(v) not in defs): bad["script province" + w][f"{p.name} {v}"] += 1
            if k and re.fullmatch(r"[A-Z]{3}_\d+", k) and k not in REG and isinstance(v, list): bad["script region" + w][f"{p.name} {k}"] += 1
            if k and re.fullmatch("[A-Z]{3}", k) and isinstance(v, list) and k not in TAG and k not in skip: bad["script tag" + w][f"{p.name} {k}"] += 1
            if k in ("tag", "exists", "owned_by", "controlled_by", "add_core", "remove_core", "is_core", "change_tag", "vassal_of", "is_vassal", "secede_province") and isinstance(v, str) and re.fullmatch("[A-Z0-9]{3}", v) and v not in TAG:
                bad["script tag" + w][f"{p.name} {v}"] += 1
            if k in ("primary_culture", "accepted_culture", "has_pop_culture", "add_accepted_culture", "remove_accepted_culture", "pop_majority_culture", "assimilate", "is_primary_culture", "is_accepted_culture", "culture") and isinstance(v, str) and v not in CULT and v not in ("THIS", "FROM", "yes", "no", "union") and not re.fullmatch("[A-Z]{3}", v):
                bad["script culture" + w][f"{p.name} {v}"] += 1
            if k in ("is_culture_group",) and v not in CGR and v not in ("THIS", "FROM") and not re.fullmatch("[A-Z]{3}", str(v)): bad["script culture group" + w][f"{p.name} {v}"] += 1
            if k in ("religion", "has_pop_religion") and isinstance(v, str) and v not in REL and v not in ("THIS", "FROM"): bad["script religion" + w][f"{p.name} {v}"] += 1
            if k in ("ruling_party_ideology", "ideology", "is_ideology_enabled") and isinstance(v, str) and v not in IDEO and v not in ("THIS", "FROM"): bad["script ideology" + w][f"{p.name} {v}"] += 1
for c in cult:
    if c not in LOC: bad["culture name"][c] += 1
for r in REL:
    if r not in LOC: bad["religion name"][r] += 1

print(f"{M.name}: {len(TAG)} tags, {len(set(owner.values()))} living, {len(PD)} provinces, {len(owner)} owned, {len(pops)} with pops, population {4 * tot / 1e6:.0f}M")
print("  religions:", ", ".join(f"{k} {4 * v / 1e6:.1f}M" for k, v in relg.most_common(14)))
new = "yankee dixie tejano californio nuevomexicano nordeste gaucho criollo french_creole english_creole new_lusitanian knickerbocker nydansk acadian brazilian north_andean south_andean".split()
print("  settlers:", ", ".join(f"{k} {4 * cult[k] / 1e6:.2f}M" for k in new if cult[k]))
print("  new faiths:", ", ".join(f"{k} {4 * relg[k] / 1e6:.2f}M" for k in ("baptist", "quaker", "methodist", "unitarian", "mormon", "reformed", "anglican") if relg[k]))
for k, c in bad.items():
    if c: print(f"  !! {k}: {len(c)}  " + ", ".join(f"{a}" + (f" x{n}" if n > 1 else "") for a, n in c.most_common(12 if '-v' not in sys.argv else 999)))
