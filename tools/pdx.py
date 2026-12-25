"""Small helpers shared by the data generators: Paradox script reading and province maps."""
import collections, glob, re, unicodedata
from pathlib import Path

HOME = Path.home()
STEAM = HOME / ".local/share/Steam/steamapps/common"
VIC2 = STEAM / "Victoria 2"
GFM = VIC2 / "mod/GFM"
EU4 = STEAM / "Europa Universalis IV"
EU4MODS = HOME / ".local/share/Paradox Interactive/Europa Universalis IV/mod"
REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "EU4ToVic2/Data_Files"
CONF = DATA / "configurables"
BLANK = DATA / "blankMod/output"


def read(p, enc=None):
    b = Path(p).read_bytes()
    if enc:
        return b.decode(enc, errors="replace")
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("cp1252", errors="replace")


def strip(t):
    return re.sub(r"#[^\n]*", "", t)


def tree(t):
    """[(key or None, value or list)] of a script text."""
    tk = re.findall(r'"[^"]*"|[{}=]|[^\s{}="]+', strip(t))
    i, n = 0, len(tk)
    root = cur = []
    stack = []
    while i < n:
        if tk[i] == "}":
            if stack:
                cur = stack.pop()
            i += 1
        elif i + 2 < n and tk[i + 1] == "=":
            if tk[i + 2] == "{":
                new = []
                cur.append((tk[i], new)); stack.append(cur); cur = new
            else:
                cur.append((tk[i], tk[i + 2].strip('"')))
            i += 3
        elif tk[i] == "{":
            new = []
            cur.append((None, new)); stack.append(cur); cur = new
            i += 1
        else:
            cur.append((None, tk[i].strip('"'))); i += 1
    return root


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^the ", "", s.lower()))


def tags(p):
    return dict(re.findall(r'^\s*([A-Z0-9]{3})\s*=\s*"countries/([^"]+)\.txt"', read(p, "cp1252"), re.M))


def csv_loc(files):
    d = {}
    for f in files:
        for l in read(f, "cp1252").splitlines():
            q = l.split(";")
            if len(q) > 1:
                d.setdefault(q[0], q[1])
    return d


def yml_loc(files):
    d = {}
    for f in files:
        for m in re.finditer(r'^\s*([\w.\-]+):\d*\s*"(.*)"', read(f), re.M):
            d[m[1]] = m[2]
    return d


class ProvMap:
    def __init__(self, folder, bmp="provinces.bmp"):
        import numpy as np
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        self.dir = Path(folder)
        im = np.array(Image.open(self.dir / bmp).convert("RGB")).astype(np.int64)
        a = (im[..., 0] << 16) | (im[..., 1] << 8) | im[..., 2]
        ids, self.name = {}, {}
        for l in read(self.dir / "definition.csv", "cp1252").splitlines():
            q = l.split(";")
            if q[0].strip().isdigit() and len(q) > 4:
                try:
                    c = (int(float(q[1])) << 16) | (int(float(q[2])) << 8) | int(float(q[3]))
                except ValueError:
                    continue
                ids[c] = int(q[0]); self.name[int(q[0])] = q[4].strip()
        u, inv = np.unique(a, return_inverse=True)
        self.a = np.array([ids.get(int(x), 0) for x in u])[inv].reshape(a.shape)
        dm = strip(read(self.dir / "default.map", "cp1252"))
        self.sea = set()
        for k in ("sea_starts", "lakes"):
            m = re.search(k + r"\s*=\s*\{([^}]*)\}", dm)
            if m:
                self.sea |= set(map(int, m[1].split()))
        n = int(self.a.max()) + 1
        flat = self.a.ravel()
        self.size = np.bincount(flat, minlength=n)
        yy, xx = np.indices(self.a.shape)
        d = np.maximum(self.size, 1)
        self.cx = np.bincount(flat, xx.ravel(), minlength=n) / d
        self.cy = np.bincount(flat, yy.ravel(), minlength=n) / d
        self.land = {i for i in range(1, n) if self.size[i] and i not in self.sea and i in self.name}

    def coastal(self):
        """land provinces that touch a sea province"""
        import numpy as np
        a = self.a
        out = set()
        for x, y in ((a[:, 1:], a[:, :-1]), (a[1:], a[:-1])):
            m = x != y
            for p, q in set(zip(x[m].tolist(), y[m].tolist())):
                if p in self.land and q in self.sea: out.add(p)
                if q in self.land and p in self.sea: out.add(q)
        return out


def overlap(new, old):
    """{new province: {old province: pixels}}, both maps the same size"""
    import numpy as np
    u, c = np.unique(np.stack([new.a.ravel(), old.a.ravel()], 1), axis=0, return_counts=True)
    ov = collections.defaultdict(dict)
    for (p, q), k in zip(u.tolist(), c.tolist()):
        ov[p][q] = k
    return ov
