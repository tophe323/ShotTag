"""Place names to positions, offline: GeoNames' list of every town of 1000 people or more
(cities1000), with their names in many languages ("Lisbonne", "Brussel", "Londres"),
plus country names in English, French, Dutch, Spanish, German and Italian (CLDR, via Babel)
to pick the right town when two share a name.

Only towns become positions. A country or region alone is too vague to write as GPS."""
import re, unicodedata
from dataclasses import dataclass
from pathlib import Path
from . import tools

# Words that are not places, even when some village somewhere has that name
STOP = set("""
vacances vacance holiday holidays vakantie trip voyage reis weekend week-end wk mariage wedding huwelijk trouw
anniversaire birthday verjaardag noel noël christmas kerst fete fête feest party soiree soirée famille family familie
plage beach strand ski montagne mountain mountains bergen mer sea zee lac lake meer camping hotel maison house huis
photos photo foto fotos pictures album scans scan divers misc various autres other andere best of
amis friends vrienden ecole école school bapteme baptême doop communion julie papa maman mamie papy oma opa
bebe bébé baby enfants kids kinderen jardin garden tuin chien dog hond chat cat kat travail work werk
the de la le les du des et and en het een van in a au aux sur on with avec met chez bij
centre center centrum ville city stad old new nouveau nouvelle summer winter ete été hiver zomer printemps
""".split())

COMPANY = re.compile(r"(?i)\b(?:chez|avec|with|met|bij)\s+(?:(?!\s-\s)[^&,+/;@])+")      # "chez Luna": a person's name follows

COUNTRY_LANGS = ("en", "fr", "nl", "es", "de", "it")
SMALL_TOWN = 5000
BIG_TOWN = 100_000
ADDRESS_KM = 40     # no town within this distance: no address is proposed (open sea, wilderness)


def fold(s):
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


@dataclass
class Place:
    name: str
    country: str        # ISO code
    lat: float
    lon: float
    population: int
    admin1: str = ""    # GeoNames first-level division code (province, state, region)
    gid: str = ""       # GeoNames id

    def label(self, countries=None):
        c = (countries or {}).get(self.country, self.country)
        return f"{self.name} ({c})"


class Gazetteer:
    def __init__(self, folder=None):
        self.folder = folder or tools.vendor("geonames")
        self.places = []
        self.by_name = {}
        self.countries = {}       # folded name in any language -> ISO code
        self.country_names = {}   # ISO -> English name
        self.admin1 = {}          # "TR.48" -> "Muğla"
        self._borders = None
        self._load()

    def _load(self):
        with open(self.folder / "cities1000.txt", encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) < 15 or c[6] != "P":
                    continue
                i = len(self.places)
                self.places.append(Place(c[1], c[8], float(c[4]), float(c[5]), int(c[14] or 0), c[10], c[0]))
                names = {fold(c[1]), fold(c[2])}
                for a in c[3].split(","):
                    if a and len(a) <= 40:
                        names.add(fold(a))
                for n in names:
                    if n and len(n) >= 3:
                        self.by_name.setdefault(n, []).append(i)
        with open(self.folder / "countryInfo.txt", encoding="utf-8") as f:
            for line in f:
                if line.startswith("#"):
                    continue
                c = line.split("\t")
                if len(c) > 4:
                    self.country_names[c[0]] = c[4]
                    self.countries[fold(c[4])] = c[0]
        try:
            with open(self.folder / "admin1CodesASCII.txt", encoding="utf-8") as f:
                for line in f:
                    c = line.rstrip("\n").split("\t")
                    if len(c) >= 2:
                        self.admin1[c[0]] = c[1]
        except OSError:
            pass
        try:
            from babel import Locale
            for lang in COUNTRY_LANGS:
                for code, name in Locale(lang).territories.items():
                    if len(code) == 2 and code.isalpha():
                        self.countries.setdefault(fold(name), code)
        except Exception:
            pass

    def country_in(self, text):
        """ISO codes of countries named anywhere in text."""
        f = " " + fold(text) + " "
        return {code for name, code in self.countries.items() if len(name) >= 4 and f" {name} " in f}

    def candidates(self, text, min_pop=0):
        return [self.places[i] for i in self.by_name.get(fold(text), []) if self.places[i].population >= min_pop]

    def lookup(self, text, hint=(), min_pop=0, library=()):
        """The best town for this exact name, or None. hint: countries named in the folder path
        (they decide). library: countries where the library's other photos were taken (they
        break ties between towns of similar size)."""
        cands = self.candidates(text, min_pop)
        if not cands:
            return None
        if hint:
            hinted = [p for p in cands if p.country in hint]
            if hinted:
                cands = hinted
        # A village is believed only when its country is named in the path or seen in the library:
        # "Corse" is Corsica for a French speaker, not the English hamlet called Corse.
        cands = [p for p in cands if p.population >= SMALL_TOWN or p.country in hint or p.country in library]
        if not cands:
            return None
        best = max(cands, key=lambda p: p.population)
        if library and best.country not in library:
            near = [p for p in cands if p.country in library and p.population * 20 >= best.population]
            if near:
                best = max(near, key=lambda p: p.population)
        return best

    def find(self, place_text, context="", library=()):
        """Towns named in a folder's place text, in order. context: the rest of the path, for
        country hints. Returns [Place]."""
        from .folderdate import places_in
        hint = self.country_in(place_text + " " + context)
        if "@" in place_text:               # "Ski club @ Aosta": the place is what follows
            place_text = place_text.split("@", 1)[1]
        place_text = COMPANY.sub(" ", place_text)
        out = []
        for part in places_in(place_text):
            f = fold(part)
            if not f or f in STOP or f in self.countries:
                continue
            p = self.lookup(part, hint, library=library)
            if not p:
                # "Erasmus Madrid", "ski Tignes": the longest run of words that is a town,
                # the biggest town when several runs of that length are
                words = f.split()
                for n in range(len(words) - 1, 0, -1):
                    found = []
                    for s in range(0, len(words) - n + 1):
                        chunk = words[s:s + n]
                        if any(w in STOP for w in chunk) or " ".join(chunk) in self.countries:
                            continue
                        if n == 1 and len(chunk[0]) < 4:
                            continue
                        q = self.lookup(" ".join(chunk), hint, min_pop=1000, library=library)
                        # "Night walk": one word of several is a town only when it is big or its country is known
                        if q and (q.population >= BIG_TOWN or q.country in hint or q.country in library):
                            found.append(q)
                    if found:
                        p = max(found, key=lambda q: q.population)
                        break
            if p and p not in out:
                out.append(p)
        return out

    def nearest(self, lat, lon):
        """The town closest to a position (for "where is the rest of the library")."""
        import math
        if not hasattr(self, "_arr"):
            import numpy as np
            self._arr = np.array([(p.lat, p.lon) for p in self.places], dtype=np.float32)
        import numpy as np
        d = (self._arr[:, 0] - lat) ** 2 + ((self._arr[:, 1] - lon) * math.cos(math.radians(lat))) ** 2
        return self.places[int(d.argmin())]


    # --- From a position to an address: city, province or state, country

    def english_name(self, place):
        """A town's name in English ("Bruges"), from GeoNames' names by language; its usual name when there is none."""
        return self.town_name(place, "en")

    def town_name(self, place, language):
        """The same, in English or French."""
        if not hasattr(self, "_names"):
            self._names = {}
            try:
                with open(Path(__file__).resolve().parent / "data" / "place_names.tsv", encoding="utf-8") as f:
                    for c in (line.rstrip("\n").split("\t") for line in f if not line.startswith("#")):
                        self._names[c[0]] = dict(en=c[1], fr=c[2])
            except OSError:
                pass
        return self._names.get(place.gid, {}).get(language) or place.name

    def country_name(self, cc):
        """The country's name in English, as photo programs write it (Türkiye, not Turkey)."""
        try:
            from babel import Locale
            return Locale("en").territories.get(cc) or self.country_names.get(cc, cc)
        except Exception:
            return self.country_names.get(cc, cc)

    def borders(self):
        if self._borders is None:
            self._borders = Borders(tools.vendor("borders") / "ne_10m_admin_0_countries.geojson")
        return self._borders

    def towns_near(self, lat, lon, km=ADDRESS_KM):
        """[(km, Place)] within km of a position, closest first."""
        import math
        import numpy as np
        if not hasattr(self, "_arr"):
            self._arr = np.array([(p.lat, p.lon) for p in self.places], dtype=np.float64)
        d = np.hypot(self._arr[:, 0] - lat, (self._arr[:, 1] - lon) * math.cos(math.radians(lat))) * 111.2
        idx = np.nonzero(d <= km)[0]
        return [(float(d[i]), self.places[i]) for i in idx[np.argsort(d[idx])]]

    def address(self, lat, lon):
        """{city, state, country, cc} for a position, or None when no town is within reach.
        The country comes from its borders first: a photo on the Datça peninsula is in Türkiye,
        even though the Greek island of Kos has the nearest town."""
        near = self.towns_near(lat, lon)
        if not near:
            return None
        b = self.borders()
        cc = b.country_at(lat, lon)
        if not cc:
            # Just off the coast, or on a border line the 1:10m map rounds away: the country
            # among the nearby towns whose border is closest.
            ccs = []
            for _, p in near:
                if p.country not in ccs:
                    ccs.append(p.country)
            cc = min(ccs, key=lambda c: b.distance_km(c, lat, lon))
        town = next((p for _, p in near if p.country == cc), None)
        if not town:
            return None
        return dict(city=town.name, state=self.admin1.get(f"{cc}.{town.admin1}", ""), country=self.country_name(cc), cc=cc)


class Borders:
    """Country borders (Natural Earth 1:10m, public domain): which country a position is in."""

    def __init__(self, path):
        import json
        import numpy as np
        self.shapes = {}      # ISO -> [(bbox, outer ring, [holes])]
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for feat in data["features"]:
            props = feat["properties"]
            cc = props.get("ISO_A2_EH") or props.get("ISO_A2")
            if not cc or len(cc) != 2 or not cc.isalpha() or not feat.get("geometry"):
                continue
            g = feat["geometry"]
            polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            for poly in polys:
                rings = [np.asarray(r, dtype=np.float64) for r in poly]
                o = rings[0]
                bbox = (o[:, 0].min(), o[:, 1].min(), o[:, 0].max(), o[:, 1].max())
                self.shapes.setdefault(cc, []).append((bbox, o, rings[1:]))

    @staticmethod
    def _inside(ring, lon, lat):
        import numpy as np
        x, y = ring[:, 0], ring[:, 1]
        x2, y2 = np.roll(x, -1), np.roll(y, -1)
        dy = np.where(y2 == y, 1e-12, y2 - y)
        cross = ((y > lat) != (y2 > lat)) & (lon < (x2 - x) * (lat - y) / dy + x)
        return bool(np.count_nonzero(cross) % 2)

    def country_at(self, lat, lon):
        for cc, polys in self.shapes.items():
            for (x0, y0, x1, y1), outer, holes in polys:
                if x0 <= lon <= x1 and y0 <= lat <= y1 and self._inside(outer, lon, lat)                         and not any(self._inside(h, lon, lat) for h in holes):
                    return cc
        return None

    def distance_km(self, cc, lat, lon):
        """Distance to the closest border point of a country (its corners), in km."""
        import math
        import numpy as np
        best = float("inf")
        k = math.cos(math.radians(lat))
        for _, outer, _ in self.shapes.get(cc, []):
            d = np.hypot(outer[:, 1] - lat, (outer[:, 0] - lon) * k).min() * 111.2
            best = min(best, float(d))
        return best


_shared = None


def shared():
    global _shared
    if _shared is None:
        _shared = Gazetteer()
    return _shared
