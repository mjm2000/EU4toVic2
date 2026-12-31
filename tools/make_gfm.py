#!/usr/bin/env python3
"""Builds configurables/GFM - everything the converter needs to convert onto the map of the Greater Flavor Mod.

Input: an installed GFM (mod/GFM), Victoria 2, EU4, and the converter's own data for vanilla and HPM.
Run it after GFM was updated or any of the converter's data was changed (after make_divided_colonies.py).

GFM comes from HPM, and provinces HPM had are mostly still there, so our hand-made HPM province mappings are the base.
Provinces GFM has added or moved get their EU4 provinces from where they are on the map.
"""
import shutil, sys
import numpy as np
from pdx import *

OUT = CONF / "GFM"
OVER = OUT / "output"          # copied over the finished mod
HPM = CONF / "HPM"
NOTE = "# Made by tools/make_gfm.py - change that, or the file this was made from, instead.\n"
report = collections.OrderedDict()


def same_name(a, b):
    a, b = norm(a or ""), norm(b or "")
    return bool(a and b and (a[:5] == b[:5]))


def write(path, text, enc="utf-8"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode(enc, errors="replace"))


# ---------------------------------------------------------------- provinces
class Provinces:
    def __init__(self):
        self.V, self.G, self.E = ProvMap(VIC2 / "map"), ProvMap(GFM / "map"), ProvMap(EU4 / "map")
        V, G = self.V, self.G
        self.ov = overlap(G, V)
        self.gname = csv_loc(sorted(glob.glob(str(GFM / "localisation/*.csv"))))
        self.vname = csv_loc(sorted(glob.glob(str(VIC2 / "localisation/*.csv"))))
        self.parent = {g: max(o, key=o.get) for g, o in self.ov.items() if g}
        # best successor of every vanilla province, and how well it matches (share of common area)
        self.succ = {}
        rev = collections.defaultdict(dict)
        for g, o in self.ov.items():
            for v, n in o.items():
                rev[v][g] = n
        for v, o in rev.items():
            o = {g: n for g, n in o.items() if g and (g in G.sea) == (v in V.sea)}
            if v and o:
                g = max(o, key=o.get)
                self.succ[v] = (g, o[g] / (V.size[v] + G.size[g] - o[g]))
        self.load_links()

    def name(self, g):
        return self.gname.get(f"PROV{g}") or self.G.name.get(g, "?")

    @staticmethod
    def read_links(path, block=None):
        t = read(path, "cp1252")
        t = t[:t.find("\n}")]     # only the newest version
        out = []
        for l in t.splitlines():
            code, _, comment = l.partition("#")
            if "link" in code and "comment" not in code:
                out.append(([int(x) for x in re.findall(r"eu4\s*=\s*(\d+)", code)], [int(x) for x in re.findall(r"v2\s*=\s*(\d+)", code)],
                            comment.split("->")[-1].strip()))
        return out

    def load_links(self):
        V, G, E = self.V, self.G, self.E
        hpm = self.read_links(HPM / "province_mappings.txt")
        base = self.read_links(CONF / "province_mappings.txt")
        # only the first link of a province counts
        def dedup(links):
            se, sv, out = set(), set(), []
            for e, v, c in links:
                e2, v2 = [x for x in e if x not in se], [x for x in v if x not in sv]
                se |= set(e2); sv |= set(v2)
                out.append((e2, v2, c, v))
            return out
        hpm, base = dedup(hpm), dedup(base)
        dropped = {x for e, v, *_ in base if not v for x in e}

        def trusted(g, name):
            if g not in G.name or not G.size[g]: return False
            if g in V.sea or g in G.sea: return g in V.sea and g in G.sea
            o = self.ov[g]
            if o.get(g, 0) / sum(o.values()) > .5: return True
            if g in (5, 2244, 2336): return True  # the Aleutians, the Cocos Islands and Easter Island were only moved a bit
            # definition.csv keeps the old name when GFM reuses a number elsewhere: 468 is Avignon there, but lies in Greenland
            if g in V.name and V.size[g] and np.hypot(V.cx[g] - G.cx[g], V.cy[g] - G.cy[g]) > 150: return same_name(name, self.name(g))
            return same_name(name, self.name(g)) or same_name(name, G.name[g])

        links, moved = [], {}
        for e, v, c, allv in hpm:
            ns = [x.strip() for x in c.split(",")]
            keep = []
            for x in v:
                n = ns[allv.index(x)] if len(ns) == len(allv) else c
                if trusted(x, n): keep.append(x)
                else: moved[x] = e
            links.append([list(e), keep])
        # EU4 provinces which HPM's mappings, being older, don't know
        have = {x for e, _ in links for x in e}
        extra = [x for x in range(1, len(E.size)) if E.size[x] and x in E.name and x not in have and x not in dropped]

        # where would an EU4 province be on Vic2's map? A local fit through the links we have.
        ctl = [(np.mean([[E.cx[x], E.cy[x]] for x in e], 0), np.mean([[G.cx[x], G.cy[x]] for x in v], 0), any(x in E.sea for x in e))
               for e, v in links if 0 < len(e) <= 3 and 0 < len(v) <= 3 and all(E.size[x] for x in e if x < len(E.size)) and max(e) < len(E.size)]
        ctl = [c for c in ctl if not c[2]]
        src, dst = np.array([c[0] for c in ctl]), np.array([c[1] for c in ctl])

        def est(x):
            p = np.array([E.cx[x], E.cy[x]])
            d = np.linalg.norm(src - p, axis=1)
            i = np.argsort(d)[:14]
            w = np.sqrt(1 / (d[i] + 8))[:, None]
            A = np.hstack([src[i] - p, np.ones((len(i), 1))])
            sol = np.linalg.lstsq(np.vstack([A * w, [[.05, 0, 0], [0, .05, 0]]]), np.vstack([dst[i] * w, [[.05, 0], [0, .05]]]), rcond=None)[0]
            return sol[2]
        self.est = {x: est(x) for x in range(1, len(E.size)) if E.size[x] and x in E.name and x not in E.sea}
        res = [np.linalg.norm(self.est[e[0]] - [G.cx[v[0]], G.cy[v[0]]]) for e, v in links if len(e) == 1 and len(v) == 1 and e[0] in self.est]
        report["map fit"] = f"{np.median(res):.0f} px median error on {len(res)} known provinces, 90% within {np.percentile(res, 90):.0f}"

        owner_e = {x: i for i, (e, _) in enumerate(links) for x in e}
        owner_v = {x: i for i, (_, v) in enumerate(links) for x in v}
        for x in extra:
            if x in E.sea or x not in self.est: continue
            cand = min((i for i, (e, v) in enumerate(links) if e and v and v[0] not in G.sea),
                       key=lambda i: min(np.hypot(*(self.est[x] - [G.cx[g], G.cy[g]])) for g in links[i][1]))
            links[cand][0].append(x); owner_e[x] = cand
        report["EU4 provinces unknown to HPM mappings"] = [(x, E.name[x]) for x in extra if x not in E.sea]

        # new provinces of GFM
        region = {p for _, b in tree(read(GFM / "map/region.txt", "cp1252")) for p in [int(x) for _, x in b if x.isdigit()]}
        kids = collections.defaultdict(list)
        for g, p in self.parent.items(): kids[p].append(g)
        base_e = {v: e for e, vs, *_ in base for v in vs}
        touched, lost = set(), []
        # wastelands nobody lives in stay out
        people = {int(k) for f in glob.glob(str(GFM / "history/pops/1836.1.1/*.txt")) for k, b in tree(read(f, "cp1252")) if k and k.isdigit() and b}
        for l in links: l[1] = [g for g in l[1] if g in G.sea or g in people]
        new = [g for g in sorted(G.land | G.sea) if g not in owner_v and (g in G.sea or (g in region and g in people))]
        for g in new:
            p = self.parent.get(g)
            if g in G.sea:
                i = owner_v.get(p)
                if i is None: lost.append(g); continue
                links[i][1].append(g); owner_v[g] = i
                continue
            here = np.array([G.cx[g], G.cy[g]])
            # links of neighbours carved from the same vanilla province, and of EU4 provinces that one stood for
            cand = {owner_v[k] for k in kids[p] if k in owner_v and k not in new} | {owner_e[x] for x in base_e.get(p, []) if x in owner_e}
            # and links of EU4 provinces which should be right here
            near = sorted(self.est, key=lambda x: np.hypot(*(self.est[x] - here)))[:2]
            if near and np.hypot(*(self.est[near[0]] - here)) < 25: cand |= {owner_e[x] for x in near if x in owner_e}
            cand = [i for i in cand if links[i][0] and not any(x in E.sea for x in links[i][0])]
            if not cand: lost.append(g); continue
            i = min(cand, key=lambda i: min(np.hypot(*(self.est[x] - here)) for x in links[i][0] if x in self.est))
            links[i][1].append(g); owner_v[g] = i; touched.add(i)
        # EU4 provinces whose place was taken away entirely: join the closest
        for i, (e, v) in enumerate(links):
            if e and not v and hpm[i][1]:
                e2 = [x for x in e if x in self.est]
                for x in e2:
                    g = min((g for g in owner_v if g in G.land), key=lambda g: np.hypot(*(self.est[x] - [G.cx[g], G.cy[g]])))
                    links[owner_v[g]][0].append(x); touched.add(owner_v[g])
                links[i][0] = [x for x in e if x not in e2]

        def split(e, v):
            if len(e) < 2 or len(v) < 2 or any(x not in self.est for x in e): return [(e, v)]
            pe = {x: self.est[x] for x in e}
            pv = {g: np.array([G.cx[g], G.cy[g]]) for g in v}
            # remove what the fit gets wrong for the group as a whole
            off = np.mean(list(pv.values()), 0) - np.mean(list(pe.values()), 0)
            edges = [(x, min(v, key=lambda g: np.hypot(*(pe[x] + off - pv[g])))) for x in e]
            edges += [(min(e, key=lambda x: np.hypot(*(pe[x] + off - pv[g]))), g) for g in v]
            comp = {("e", x): ("e", x) for x in e} | {("v", g): ("v", g) for g in v}
            def find(a):
                while comp[a] != a: a = comp[a]
                return a
            for x, g in edges: comp[find(("e", x))] = find(("v", g))
            out = collections.defaultdict(lambda: ([], []))
            for k in comp: out[find(k)][0 if k[0] == "e" else 1].append(k[1])
            return list(out.values())

        self.links = []
        for i, (e, v) in enumerate(links):
            self.links += split(e, v) if i in touched else [(e, v)]
        self.e_of = {g: e for e, v in self.links for g in v}
        self.moved = moved
        report["GFM provinces"] = f"{len(G.land)} land, {sum(1 for g in G.land if self.e_of.get(g))} of them mapped, {len(new)} not in HPM's mappings"
        report["left without EU4 provinces"] = [(g, self.name(g)) for g in sorted(G.land) if not self.e_of.get(g) and g in region]
        report["moved HPM ids"] = len(moved)

    def from_vanilla(self, v, good=0.0):
        g, q = self.succ.get(v, (None, 0))
        return g if q >= good else None

    def from_hpm(self, h):
        if h not in self.moved: return h if h in self.G.name else None
        es = [self.est[x] for x in self.moved[h] if x in self.est]
        if not es: return self.from_vanilla(h)
        c = np.mean(es, 0)
        return min(self.G.land, key=lambda g: np.hypot(*(c - [self.G.cx[g], self.G.cy[g]])))

    def write(self):
        o = [NOTE + "1.31.0.0 = {"]
        E, G = self.E, self.G
        for e, v in sorted(self.links, key=lambda l: (min(l[1] or [9999]), l[0])):
            if not e and not v: continue
            names = ", ".join(E.name.get(x, "?") for x in e) + " -> " + (", ".join(self.name(g) for g in v) or "DROPPED")
            o.append("\tlink = { " + "".join(f"eu4 = {x} " for x in e) + "".join(f"v2 = {g} " for g in v) + "} # " + names)
        write(OUT / "province_mappings.txt", "\n".join(o) + "\n}\n", "cp1252")


# ---------------------------------------------------------------- regions
class Regions:
    def __init__(self, prov):
        load = lambda p: {k: [int(x) for _, x in b if x.isdigit()] for k, b in tree(read(p, "cp1252")) if isinstance(b, list)}
        self.g, self.v = load(GFM / "map/region.txt"), load(VIC2 / "map/region.txt")
        self.of = {}
        for k, ps in self.g.items():
            for p in ps: self.of.setdefault(p, k)
        self.prov, self.unknown = prov, set()

    def new(self, r):
        """GFM regions covering what the region of vanilla or HPM did"""
        if r in self.g: return [r]
        if r not in self.v:
            m = re.fullmatch(r"[A-Z]{3}_(\d+)", r)  # regions carry the number of one of their provinces
            if m and self.prov.from_hpm(int(m[1])) in self.of: return [self.of[self.prov.from_hpm(int(m[1]))]]
            self.unknown.add(r); return []
        c = collections.Counter(self.of.get(self.prov.from_vanilla(p)) for p in self.v[r])
        c.pop(None, None)
        # those which are mostly inside; or at least the main one
        inside = [k for k, n in c.items() if n * 2 >= len(self.g[k])]
        return inside or [k for k, _ in c.most_common(1)]


# ---------------------------------------------------------------- countries
# converter tag -> GFM tag of the same nation
RENAMED = {"KER": "CRN", "NAP": "NPL", "NJR": "NJN", "TGT": "TUG", "KAT": "KUT", "YAT": "JTN", "HWH": "HAW", "LOU": "ULA",
           "TAB": "TBA", "SOO": "SOC", "LUZ": "LUS"}
# EU4 nations to link differently than for vanilla
EU4_LINKS = {"AUH": "KUK", "KRK": "KRN", "KBU": "GBU", "JOL": "WOL"}
# EU4 nations whose tag in our mod is that of another nation in GFM (Badibu, Inner Mongolia, Guyana...)
WRONG = {"BTL": "BTL", "MKU": "MKU", "IMG": "IMG", "KUB": "KUB", "ANG": "AMA"}
# EU4 names which only by chance are those of GFM nations
NOT_ALIKE = {"FRA", "SPA", "HES", "UKR"}
# tags which stand for another nation in GFM than in our mod
CLASH = {"ALN", "ANT", "FRK", "KHA", "MOS", "SHD", "SRN"}
# checked to be the same nation in spite of the names
SAME_NATION = {"ALS", "BSQ", "CAR", "CRB", "KAZ", "QNG", "SIB", "SMI", "SRI", "WES", "YAK"}


def countries():
    gt, bt = tags(GFM / "common/countries.txt"), tags(BLANK / "common/countries.txt")
    gl = csv_loc(sorted(glob.glob(str(GFM / "localisation/*.csv"))) + sorted(glob.glob(str(VIC2 / "localisation/*.csv"))))
    bl = csv_loc(sorted(glob.glob(str(BLANK / "localisation/*.csv"))) + sorted(glob.glob(str(VIC2 / "localisation/*.csv"))))
    el = yml_loc(glob.glob(str(EU4 / "localisation/*l_english.yml")))
    def close(a, b):
        a, b = norm(a), norm(b)
        return bool(a and b and (a[:4] == b[:4] or a in b or b in a))
    clash = CLASH & set(gt) & set(bt)
    doubtful = {t for t in set(gt) & set(bt) if norm(bl.get(t, bt[t])) != norm(gl.get(t, gt[t])) and norm(bt[t]) != norm(gt[t])} - CLASH - SAME_NATION
    if doubtful: print("CHECK THESE, and add them to CLASH or SAME_NATION:", {t: (bt[t], gt[t]) for t in sorted(doubtful)})
    report["tags with another meaning in GFM"] = {t: f"{bl.get(t, bt[t])} / {gl.get(t, gt[t])}" for t in sorted(clash)}
    byname = collections.defaultdict(set)
    for t, n in gt.items():
        byname[norm(n)].add(t); byname[norm(gl.get(t, n))].add(t)
    # nations of ours whose tag means another nation there: move to the GFM tag of that name, or to a new one
    flags = {Path(f).name[:3] for f in glob.glob(str(DATA / "flags/???.tga"))}
    free = (x for x in (f"Q{a}{b}" for a in "ZYXW" for b in "ABCDEFGHIJKLMNOPQRSTUVWXYZ") if x not in flags)
    move = {k: v for k, v in RENAMED.items() if v in gt}
    # same country file, so the same nation under another tag (Alawites, Indochina...)
    files = {n.lower(): t for t, n in gt.items()}
    for t, n in bt.items():
        if t not in gt and t not in move and n.lower() in files: move[t] = files[n.lower()]
    for t in sorted(clash):
        hit = [x for x in byname.get(norm(bl.get(t, bt[t])), []) if x != t] or [x for x in byname.get(norm(bt[t]), []) if x != t]
        move[t] = hit[0] if hit else next(x for x in free if x not in gt and x not in bt)
    report["our nations moved to other tags"] = {t: v for t, v in move.items()}

    out, targets, n = [], {}, 0
    for l in read(CONF / "country_mappings.txt").splitlines():
        code, _, note = l.partition("#")
        m = re.search(r"link\s*=\s*\{(.*)\}", code)
        if m:
            d = dict(re.findall(r"(eu4|v2|hpm)\s*=\s*(\S+)", m[1]))
            t = d.get("hpm") or d.get("v2")
            x, new = d.get("eu4", ""), t
            named = el.get(x, "")
            if x in EU4_LINKS and EU4_LINKS[x] in gt: new = EU4_LINKS[x]
            elif t in clash and not (named and close(named, gl.get(t, gt[t]))): new = move[t]
            elif t in move and t not in clash: new = move[t]
            elif t in gt and (WRONG.get(x) == t or t not in bt and named and not close(named, gt[t]) and not close(named, gl.get(t, ""))):
                # tag made up on the fly for vanilla, which is somebody else in GFM
                hit = byname.get(norm(named))
                if len(x) == 3 or not x.startswith(("k_", "e_", "d_", "c_")):
                    if t not in targets: targets[t] = sorted(hit)[0] if hit else next(q for q in free if q not in gt and q not in bt)
                    new = targets[t]
            if new != t: n += 1
            code = re.sub(r"\s*hpm\s*=\s*\S+", "", code).replace(f"v2 = {d['v2']}", f"v2 = {new}", 1)
        out.append((code + ("#" + note if _ else "")).rstrip())
    # nations of EU4 which only GFM has
    linked = set(re.findall(r"eu4 = (\w+)", strip("\n".join(out))))
    et = {t: el.get(t, "") for f in glob.glob(str(EU4 / "common/country_tags/*.txt")) for t in re.findall(r"^\s*([A-Z0-9]{3})\s*=", read(f), re.M)}
    used = set(re.findall(r"v2 = (\w+)", strip("\n".join(out))))
    first = ["# nations only GFM has"]
    for t, name in sorted(et.items()):
        hit = [x for x in byname.get(norm(name), []) if x not in used] if name and t not in NOT_ALIKE else []
        if hit: first.append(f"link = {{ eu4 = {t} v2 = {hit[0]} }} # {name}")
    report["nations linked to GFM-only tags"] = first[1:]
    report["links changed"] = n
    write(OUT / "country_mappings.txt", NOTE + "\n".join(first + out) + "\n")

    # nations of Divided Colonies
    extra = {"PMN": "MGR", "PMR": "MAR", "PMT": "MGO"}
    o = []
    for l in read(CONF / "DividedColonies/country_mappings.txt").splitlines():
        m = re.search(r"v2 = (\w+)", l)
        if m and m[1] in move: l = l.replace("v2 = " + m[1], "v2 = " + move[m[1]])
        # GFM's GUY is Suriname and its SUR is Surakarta
        for t, v in {"GYA": "AMA", "NGY": "GUY"}.items():
            if re.search(rf"eu4 = {t}\b", l): l = re.sub(r"v2 = \w+", "v2 = " + v, l, count=1)
        o.append(l)
    write(OUT / "DividedColonies/country_mappings.txt", NOTE + "\n".join(o) + "\n")
    # nations of ours that got a tag GFM hasn't: they need the name and files our tag had
    fresh = {v: t for t, v in move.items() if v not in gt}
    o, seen = [NOTE], set(gt)
    for l in read(BLANK / "common/countries.txt", "cp1252").splitlines():
        if l.startswith("dynamic_tags"): o.append(l)
        m = re.match(r'([A-Z0-9]{3})(\s*=\s*"countries/.*)', l)
        if not m: continue
        x = move.get(m[1], m[1])
        if x not in seen:
            seen.add(x); o.append(x + m[2])
    write(OUT / "common/countries.txt", "\n".join(o) + "\n", "cp1252")
    for new, old in list(fresh.items()) + [(v, k) for k, v in targets.items() if v not in gt]:
        (OVER / "gfx/flags").mkdir(parents=True, exist_ok=True)
        for f in sorted(glob.glob(str(DATA / f"flags/{old}[._]*"))):
            shutil.copyfile(f, OVER / "gfx/flags" / (new + Path(f).name[3:]))
        for i in "1234":
            if (DATA / f"flags/{old}.tga").exists(): shutil.copyfile(DATA / f"flags/{old}.tga", OVER / "gfx/flags" / f"{new}_slot{i}.tga")
    names = []
    for v, t in fresh.items():
        for l in read(BLANK / "localisation/0_Names.csv", "cp1252").splitlines():
            if l.startswith((t + ";", t + "_")): names.append(v + l[3:])
    return gt, bt, move, clash, fresh, names


# ---------------------------------------------------------------- cultures
# converter culture -> what GFM calls these people
CULTURES = {"english": "british", "nanfaren": "han_chinese", "beifaren": "han_chinese", "xiyeren": "han_chinese", "min": "min_culture", "edo": "edo_culture",
            "copts": "copt", "bornean": "dayak", "afro_antillean": "afro_french", "afro_caribeno": "afro_latino", "tupi": "tupinamba",
            "macedonian": "bulgarian", "maghreb_arabic": "maghrebi"}


def cultures(rel):
    g = tree(read(GFM / "common/cultures.txt", "cp1252"))
    b = tree(read(CONF / "culture_definitions.txt", "cp1252"))
    sample = dict(next(grp for k, grp in b if k == "zzz_religions"))["zzz_religion_protestant"]
    known = {k for _, grp in g for k, v in grp if isinstance(v, list)}
    ren = {k: v for k, v in CULTURES.items() if v in known}
    # religions double as cultures for some decisions
    for r in rel:
        if "zzz_religion_" + r not in {a for k, grp in b for a, _ in grp}:
            next(grp for k, grp in b if k == "zzz_religions").append(("zzz_religion_" + r, sample))
    q = lambda v: "{ " + " ".join(f'"{x}"' for _, x in v) + " }"
    merged = collections.OrderedDict()
    for k, grp in g:
        head = {a: v for a, v in grp if isinstance(v, str)}
        head.setdefault("unit", {"levantine": "EuropeanGC", "oceanic": "AfricanGC", "native_american": "SouthAmericanGC", "american_cultures": "UsGC"}.get(k, "BritishGC"))
        merged[k] = (head, collections.OrderedDict((a, dict(v)) for a, v in grp if isinstance(v, list)))
    seen = set(known)
    for k, grp in b:
        head = {a: v for a, v in grp if isinstance(v, str)}
        h = head.pop("hpm", "")
        if h == "no": continue
        if h and h != "yes": k = h
        head["unit"] = head.pop("hpm_unit", head.get("unit"))
        hu = head.pop("hpm_union", None)
        if hu: head["union"] = hu
        if hu == "none": head.pop("union")
        for a, v in grp:
            if not isinstance(v, list): continue
            v = dict(v)
            h = v.pop("hpm", "")
            if h == "no": continue
            if h and h != "yes": a = h
            if a in seen or a in ren: continue
            if "hpm_last_names" in v: v["last_names"] = v.pop("hpm_last_names")
            if "first_names" not in v: v["first_names"] = v.pop("male_names", [])
            seen.add(a)
            merged.setdefault(k, (head, collections.OrderedDict()))[1][a] = v
    o = [NOTE]
    for k, (head, cs) in merged.items():
        if not cs: continue
        o.append(k + " = {")
        o += [f"\t{a} = {v}" for a, v in head.items()]
        for a, v in cs.items():
            o.append(f"\t{a} = {{")
            o.append("\t\tcolor = { " + " ".join(x for _, x in v["color"]) + " }")
            for x in ("radicalism", "primary"):
                if isinstance(v.get(x), str): o.append(f"\t\t{x} = {v[x]}")
            o += [f"\t\tfirst_names = {q(v['first_names'])}", f"\t\tlast_names = {q(v['last_names'])}", "\t}"]
        o.append("}\n")
    write(OUT / "culture_definitions.txt", "\n".join(o), "cp1252")
    for f in ("culture_map.txt", "culture_map_slaves.txt", "DividedColonies/culture_map.txt", "DividedColonies/culture_map_included.txt", "DividedColonies/culture_map_slaves.txt"):
        t = re.sub(r"\b(vic2|v2|hpm)( = )(\w+)", lambda m: m[1] + m[2] + ren.get(m[3], m[3]), read(CONF / f))
        lost = {x for l in strip(t).splitlines() if "link" in l for x in (re.findall(r"hpm = (\w+)", l) or re.findall(r"vic2 = (\w+)", l))} - seen
        report["culture targets nobody defines in " + f] = sorted(lost)
        write(OUT / f, NOTE + t)
    names = []
    for k, grp in b:
        pass
    return seen, ren, set(merged)


# ---------------------------------------------------------------- religions
RELIGION_MAP = {"reformed": "reformed", "anglican": "anglican", "reformed_heresy": "reformed", "anglican_heresy": "anglican", "coptic": "miaphysite",
                "confucianism": "confucian", "tengri_pagan": "tengri", "tengri_pagan_reformed": "tengri", "west_african_pagan_reformed": "fetishist",
                "west_african_pagan": "fetishist"}
RELIGION_SAME = {"coptic": "miaphysite", "tengri_pagan_reformed": "tengri", "west_african_pagan_reformed": "fetishist"}


def religions():
    from PIL import Image
    g = tree(read(GFM / "common/religion.txt", "cp1252"))
    b = tree(read(CONF / "religion_definitions.txt"))
    base = {}
    for k, grp in b:
        for a, v in grp:
            if isinstance(v, list): base.setdefault(a, dict((x, y) for x, y in v))
    # one strip of icons: ours, then those only GFM has
    ours = Image.open(BLANK / "gfx/interface/icon_religion.dds").convert("RGBA")
    theirs = Image.open(GFM / "gfx/interface/icon_religion.dds").convert("RGBA")
    frames = [ours.crop((i * 32, 0, i * 32 + 32, 32)) for i in range(ours.width // 32)]
    known, o = set(), [NOTE]
    block = lambda r, icon, color, pagan: [f"\t{r} = {{", f"\t\ticon = {icon}", "\t\tcolor = { " + " ".join(color) + " }"] + (["\t\tpagan = yes"] if pagan else []) + ["\t}"]
    groups = collections.OrderedDict()
    for k, grp in g:
        body = groups.setdefault(k, [])
        for a, v in grp:
            if not isinstance(v, list): continue
            d = dict(v)
            if a in base: icon = base[a]["icon"]
            else:
                i = int(d["icon"]) - 1
                frames.append(theirs.crop((i * 32, 0, i * 32 + 32, 32))); icon = len(frames)
            body += block(a, icon, [x for _, x in d["color"]], "pagan" in d)
            known.add(a)
    for k, grp in b:
        h = dict((a, v) for a, v in grp if isinstance(v, str)).get("hpm", "")
        if h == "no": continue
        if h and h != "yes": k = h
        for a, v in grp:
            if not isinstance(v, list): continue
            d = dict(v)
            if a in known or a in RELIGION_SAME or d.get("hpm") == "no": continue
            home = {"gnostic_g": k, "zoroastrian_g": "zoroastrian_group"}.get(k, k)
            groups.setdefault(home, []).extend(block(a, d["icon"], [x for _, x in d.get("hpm_color", d["color"])], "pagan" in d))
            known.add(a)
    for k, body in groups.items():
        if body: o += [k + " = {"] + body + ["}\n"]
    write(OUT / "religion_definitions.txt", "\n".join(o))
    m = read(CONF / "religion_map.txt")
    for eu4 in RELIGION_MAP: m = re.sub(rf" eu4 = {eu4}\b", "", m)
    head = "".join(f"link = {{ v2 = {v} eu4 = {k} }}\n" for k, v in RELIGION_MAP.items())
    m = re.sub(r"v2 = (\w+)", lambda x: "v2 = " + RELIGION_SAME.get(x[1], x[1]), m)
    write(OUT / "religion_map.txt", NOTE + head + m)
    strip_ = Image.new("RGBA", (32 * len(frames), 32))
    for i, f in enumerate(frames): strip_.paste(f, (i * 32, 0))
    d = OVER / "gfx/interface"
    d.mkdir(parents=True, exist_ok=True)
    strip_.save(d / "icon_religion.dds")
    small = Image.open(GFM / "gfx/interface/icon_religion_small.dds")
    h = small.height
    strip_.resize((h * len(frames), h), Image.LANCZOS).save(d / "icon_religion_small.dds")
    for f in sorted((GFM / "interface").glob("*.gfx")):
        t = read(f, "cp1252")
        n = re.sub(r'(icon_religion(?:_small)?\.(?:tga|dds)"\s*noOfFrames\s*=\s*)\d+', rf"\g<1>{len(frames)}", t)
        if n != t:
            write(OVER / "interface" / f.name, n, "cp1252")
            report.setdefault("icon strips resized in", []).append(f.name)
    report["religions"] = f"{len(known)}, {len(frames)} icons"
    return known


def religion_names(rel):
    ours = csv_loc([BLANK / "localisation/0_Religions.csv"])
    gl = csv_loc(sorted(glob.glob(str(GFM / "localisation/*.csv"))) + sorted(glob.glob(str(VIC2 / "localisation/*.csv"))))
    out = []
    for r in sorted(rel):
        n = ours.get(r) or gl.get(r) or r.replace("_", " ").title()
        if r not in ours and r not in gl: out.append(r + (";" + n) * 13 + ";x")
        if "zzz_religion_" + r not in ours: out.append("zzz_religion_" + r + (";\xa7HReligion\xa7!: " + n) * 13 + ";x")
    return out


# ---------------------------------------------------------------- files with province numbers
def positions():
    """provinces with a place for a port"""
    out, cur, depth = set(), None, 0
    for l in strip(read(GFM / "map/positions.txt", "cp1252")).splitlines():
        m = re.match(r"\s*(\d+)\s*=\s*\{?", l)
        if depth == 0 and m: cur = int(m[1])
        if "naval_base" in l and "{" in l and cur: out.add(cur)
        depth += l.count("{") - l.count("}")
    return out


def data_files(P, R, gt, bt, move, clash, fresh, seen, ren, rel):
    G = P.G
    # ports
    coast, pos = G.coastal(), positions()
    ports = coast & pos
    old = {k: set(map(int, re.findall(r"\d+", b))) for k, b in re.findall(r"(\w+list)\s*=\s*\{([^}]*)\}", strip(read(CONF / "port_provinces.txt")))}
    unchanged = {g for g in G.land if P.from_vanilla(g, .95) == g}
    report["ports"] = (f"{len(ports)}; of {len(old['allowlist'] & unchanged)} known vanilla ports {len(old['allowlist'] & unchanged & ports)} found, "
                       f"of {len(old['denylist'] & unchanged)} known false ones {len(old['denylist'] & unchanged & ports)}")
    ports -= old["denylist"] & unchanged
    write(OUT / "port_provinces.txt", NOTE + "denylist = {\n" + "\n".join(map(str, sorted(G.land - ports))) + "\n}\nallowlist = {\n" + "\n".join(map(str, sorted(ports))) + "\n}\n")

    # names provinces get from the culture of their owners
    out = []
    for l in read(CONF / "province_renamings.txt").splitlines():
        m = re.search(r"province = (\d+)", l)
        if m:
            g = P.from_vanilla(int(m[1]), .5)
            if not g: continue
            l = l.replace(m[0], f"province = {g}")
            l = re.sub(r"culture = (\w+)", lambda x: "culture = " + ren.get(x[1], x[1]), l)
        out.append(l)
    write(OUT / "province_renamings.txt", NOTE + "\n".join(out) + "\n")

    # nations not on the map. GFM knows its own better, history files are complete there.
    def dead(path, pr):
        for l in read(path).splitlines():
            code = l.split("#")[0]
            m = re.search(r"tag = (\w+)", code)
            if not m: continue
            t = m[1]
            if t in clash or (t in move and move[t] not in gt): t = move[t]
            if t in gt or t in done: continue
            done.add(t)
            code = code.replace("tag = " + m[1], "tag = " + t)
            code = re.sub(r"capital = (\d+)", lambda x: f"capital = {pr(int(x[1]))}" if pr(int(x[1])) else "", code)
            code = re.sub(r"(primary_culture|add_accepted_culture) = (\w+)", lambda x: f"{x[1]} = {ren.get(x[2], x[2])}", code)
            code = re.sub(r"religion = (\w+)", lambda x: "religion = " + RELIGION_SAME.get(x[1], x[1]), code)
            res.append(code.rstrip())
    done, res = set(), []
    dead(HPM / "dead_definitions.txt", P.from_hpm)
    dead(CONF / "dead_definitions.txt", P.from_vanilla)
    write(OUT / "dead_definitions.txt", NOTE + "\n".join(res) + "\n")

    # colonies
    out = []
    for l in read(CONF / "colonial_tags.txt").splitlines():
        code, _, note = l.partition("#")
        m = re.search(r"\btag = (\w+)", code)
        if not m: out.append(l); continue
        t = m[1]
        t = move.get(t, t)
        code = code.replace("tag = " + m[1], "tag = " + t)
        h, v = re.search(r"\s*hpm_region = (\w+)", code), re.search(r"v2region = (\w+)", code)
        if h: code = code.replace(h[0], "")
        r = (h or v)
        if v and r:
            for x in R.new(r[1]) or (R.new(v[1]) if h else []):
                out.append(code.replace(v[0], "v2region = " + x) + (_ + note))
        else: out.append(code + _ + note)
    write(OUT / "colonial_tags.txt", NOTE + "\n".join(out) + "\n")

    # population: every GFM province like the vanilla one it lies in
    t = strip(read(CONF / "pop_shaping.txt"))
    shape = {}
    for k, b in tree(t):
        if k == "HPM":
            for _, r in b:
                d = dict(r)
                for _, p in d["provinces"]: shape[int(p)] = d["pop_shaping"]
    byp = collections.defaultdict(list)
    for g in sorted(G.land):
        byp[shape.get(P.parent.get(g)) or shape.get(g) or "absolute"].append(g)
    write(OUT / "pop_shaping.txt", NOTE + "HPM = {\n" + "".join(f"\t{k} = {{\n\t\tpop_shaping = {k}\n\t\tprovinces = {{ {' '.join(map(str, v))} }}\n\t}}\n" for k, v in byp.items()) + "}\n")

    for f in ("unions.txt", "nationals.txt"):
        out = []
        for l in read(CONF / f).splitlines():
            m = re.search(r"\btag = (\w+)", l.split("#")[0])
            if m:
                h = re.search(r"\s*hpm = (\w+)", l)
                t = h[1] if h else m[1]
                if h: l = l.replace(h[0], "")
                l = l.replace("tag = " + m[1], "tag = " + move.get(t, t), 1)
                l = re.sub(r"culture = (\w+)", lambda x: "culture = " + ren.get(x[1], x[1]), l)
            out.append(l)
        if f == "nationals.txt":
            # national tags of cultures only GFM has, from its own history
            have = {(a) for a in re.findall(r"culture = (\w+)", strip("\n".join(out)))}
            for h in sorted(glob.glob(str(GFM / "history/countries/*.txt"))):
                c = dict((a, b) for a, b in tree(read(h, "cp1252")) if isinstance(b, str)).get("primary_culture")
                if c and c not in have and Path(h).name[:3] in gt:
                    have.add(c); out.append(f"link = {{ tag = {Path(h).name[:3]} culture = {c} }}")
        write(OUT / f, NOTE + "\n".join(out) + "\n")


# ---------------------------------------------------------------- events and decisions of the converter
def scripts(P, R, gt, bt, move, clash, fresh, ren):
    files = [("events", HPM, f, P.from_hpm) for f in ("converterEvents.txt", "postColonial.txt", "Noculture.txt")]
    files += [("decisions", HPM, f, P.from_hpm) for f in ("converterPostCol.txt", "converterUnions.txt", "convAfricanPostColonial.txt", "SyrianQuestion.txt")]
    files += [("decisions", BLANK, "converterProvinceRenaming.txt", P.from_vanilla), ("decisions", BLANK, "converterOptions.txt", P.from_vanilla),
              ("decisions", BLANK, "secondaryTags.txt", P.from_vanilla), ("events", BLANK, "nationalconverter.txt", P.from_vanilla)]
    gev = {m for f in glob.glob(str(GFM / "events/*.txt")) for m in re.findall(r"\bid\s*=\s*(\d+)", strip(read(f, "cp1252")))}
    gdec = {k for f in glob.glob(str(GFM / "decisions/*.txt")) for a, b in tree(read(f, "cp1252")) if isinstance(b, list) for k, _ in b}
    regions = {r for r in set(R.v) | set(R.g)}
    issues = {}
    for kind, src, name, pr in files:
        t = strip(read(src / kind / name, "cp1252"))
        out, i = [], 0
        # split in blocks: top level for events, one level down for decisions
        top = tree(t)
        def conv(items):
            res = []
            for k, v in items:
                if isinstance(v, list): v = conv(v)
                if k and k.isdigit():
                    n = pr(int(k))
                    if not n: issues.setdefault(name, []).append(k); continue
                    res.append((str(n), v)); continue
                if k in regions or (k and re.fullmatch(r"[A-Z]{3}_\d+", k)):
                    for n in R.new(k): res.append((n, v))
                    continue
                if k in ("owns", "controls", "province_id", "capital", "move_capital", "secede_province_id", "change_controller_id") and isinstance(v, str) and v.isdigit():
                    n = pr(int(v))
                    if not n: issues.setdefault(name, []).append(v); continue
                    res.append((k, str(n))); continue
                if k in ("region", "state_id") and isinstance(v, str) and v.isdigit():
                    if pr(int(v)): res.append((k, str(pr(int(v)))))
                    continue
                if k in ("region", "state_id") and isinstance(v, str):
                    for n in R.new(v): res.append((k, n))
                    continue
                if isinstance(v, str):
                    w = v
                    if k and re.search("culture", k): w = ren.get(v, v)
                    elif k in ("religion", "has_pop_religion"): w = RELIGION_SAME.get(v, v)
                    elif v == "anarcho_liberal": w = "radical"
                    elif v == "bourgeois_dictatorship": w = "presidential_dictatorship"
                    elif re.fullmatch("[A-Z]{3}", v) and k != "tag_name": w = move.get(v, v)
                    v = w
                if k == "anarcho_liberal": k = "radical"
                if k and re.fullmatch("[A-Z]{3}", k) and k in move and k not in ("AND", "NOT"): k = move[k]
                res.append((k, v))
            return res
        def emit(items, ind=0):
            for k, v in items:
                pad = "\t" * ind
                if isinstance(v, list):
                    out.append(pad + (f"{k} = " if k else "") + "{"); emit(v, ind + 1); out.append(pad + "}")
                else:
                    if not re.fullmatch(r"[\w.\-$]+", v): v = f'"{v}"'
                    out.append(pad + (f"{k} = {v}" if k else v))
        top = conv(top)
        if kind == "events":
            keep = [(k, v) for k, v in top if dict((a, b) for a, b in v if isinstance(b, str)).get("id") not in gev]
        else:
            keep = [(k, [(a, b) for a, b in v if a not in gdec]) for k, v in top]
        n = sum(len(v) for _, v in top) - sum(len(v) for _, v in keep) if kind == "decisions" else len(top) - len(keep)
        if n: issues.setdefault(name + " already in GFM", []).append(n)
        emit(keep)
        write(OVER / kind / name, "\n".join(out) + "\n", "cp1252")
    report["scripts"] = issues


# ---------------------------------------------------------------- the rest
def static_files(gt, bt, names, move, fresh):
    d = read(GFM / "common/defines.lua", "cp1252")
    d, n = re.subn(r"(start_date\s*=\s*)'[^']*'", r"\1'<STARTDATE>'", d)
    assert n == 1 and "GREAT_NATIONS_COUNT = 8" in d
    write(OUT / "common/defines.lua", d, "cp1252")

    # technologies may be researched from the years our starts need, as in our copy for vanilla
    ours = {k: int(dict((a, b) for a, b in v if isinstance(b, str)).get("year", 0)) for f in (BLANK / "technologies").glob("*.txt") for k, v in tree(read(f, "cp1252"))}
    for f in sorted((GFM / "technologies").glob("*.txt")):
        t, cur, res = read(f, "cp1252"), None, []
        for l in t.splitlines():
            m = re.match(r"(\w+)\s*=\s*\{", l)
            if m: cur = m[1]
            m = re.match(r"(\s*year\s*=\s*)(\d+)(.*)", l)
            if m and int(m[2]) <= 1830: l = m[1] + str(min(ours.get(cur) or 1815, 1825)) + m[3]
            res.append(l)
        write(OVER / "technologies" / f.name, "\n".join(res) + "\n", "cp1252")

    # colors of uniforms for nations GFM hasn't
    cc = read(GFM / "common/country_colors.txt", "cp1252")
    have = {k for k, _ in tree(cc)}
    add = []
    for k, v in tree(read(BLANK / "common/country_colors.txt", "cp1252")):
        k = {b: a for a, b in fresh.items()}.get(k, k)
        if k in have or not isinstance(v, list) or k in gt: continue
        have.add(k)
        add.append(k + " = {\n" + "".join(f"    {a} = {{ {' '.join(x for _, x in c)} }}\n" for a, c in v) + "}\n")
    write(OVER / "common/country_colors.txt", cc.rstrip() + "\n\n" + "\n".join(add), "cp1252")
    write(OVER / "localisation/0_GFM_converter.csv", "\n".join(names) + "\n", "cp1252")


def main():
    if OUT.exists(): shutil.rmtree(OUT)
    P = Provinces(); P.write()
    R = Regions(P)
    gt, bt, move, clash, fresh, names = countries()
    rel = religions()
    seen, ren, groups = cultures(rel)
    names += religion_names(rel)
    data_files(P, R, gt, bt, move, clash, fresh, seen, ren, rel)
    scripts(P, R, gt, bt, move, clash, fresh, ren)
    static_files(gt, bt, names, move, fresh)
    report["regions unknown to both maps"] = sorted(R.unknown)
    import make_american_republic
    make_american_republic.submod()
    make_american_republic.converter()
    for k, v in report.items():
        s = str(v)
        print(f"{k}: {s if '-v' in sys.argv or len(s) < 700 else s[:700] + ' ...'}")


main()
