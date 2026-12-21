"""The library layout: where an album goes under the pictures root and how its folder is named.

A layout is a path pattern with {range} and {name}, plus one pattern per kind of date range, so
any user can describe their own structure. Variables: {YYYY} {MM} {DD} for the first day, {YYYY2}
{MM2} {DD2} for the last day; every other character is the user's own text ("au", "to", " - ").

  one day          {YYYY}-{MM}-{DD}                        2025-03-29
  same month       {YYYY}-{MM}-{DD} au {DD2}               2025-01-12 au 14
  other month      {YYYY}-{MM}-{DD} au {MM2}-{DD2}         2025-01-31 au 02-04
  other year       {YYYY}-{MM}-{DD} au {YYYY2}-{MM2}-{DD2} 2024-12-30 au 2025-01-02

Folders named by hand are read leniently: "au 9" without its zero, "27 & 28" for two days,
a missing " - " before the name."""
import datetime as dt
import re
from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path

CASES = ("one_day", "same_month", "other_month", "other_year")
TOKENS = {"{YYYY}": r"(?P<y>\d{4})", "{MM}": r"(?P<m>\d{1,2})", "{DD}": r"(?P<d>\d{1,2})",
          "{YYYY2}": r"(?P<y2>\d{4})", "{MM2}": r"(?P<m2>\d{1,2})", "{DD2}": r"(?P<d2>\d{1,2})"}
BAD = '<>:"/\\|?*'
RANGE_WORDS = {"en": "to", "fr": "au", "nl": "tot"}


@dataclass(frozen=True)
class Layout:
    path: str
    one_day: str
    same_month: str
    other_month: str
    other_year: str

    def as_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        try:
            return cls(**{k: str(d[k]) for k in ("path",) + CASES})
        except (KeyError, TypeError):
            return None


def default_layout(language="en"):
    w = RANGE_WORDS.get(language, "to")
    return Layout(path="{YYYY}\\{range} - {name}", one_day="{YYYY}-{MM}-{DD}",
                  same_month=f"{{YYYY}}-{{MM}}-{{DD}} {w} {{DD2}}",
                  other_month=f"{{YYYY}}-{{MM}}-{{DD}} {w} {{MM2}}-{{DD2}}",
                  other_year=f"{{YYYY}}-{{MM}}-{{DD}} {w} {{YYYY2}}-{{MM2}}-{{DD2}}")


@dataclass
class Album:
    start: dt.date
    end: dt.date
    name: str
    folder: Path = None


def case_of(start, end):
    if start == end:
        return "one_day"
    if (start.year, start.month) == (end.year, end.month):
        return "same_month"
    return "other_month" if start.year == end.year else "other_year"


def clean_name(name):
    """A folder name Windows accepts: no : * ? " < > |, slashes become dashes, no dot at the end."""
    s = str(name).replace("/", "-").replace("\\", "-").replace("|", "-")
    s = "".join(c for c in s if c not in BAD and ord(c) >= 32)
    s = re.sub(r"\s+", " ", s).strip().rstrip(". ")
    return s or "Album"


def _fill(template, start, end):
    values = {"{YYYY}": f"{start.year:04d}", "{MM}": f"{start.month:02d}", "{DD}": f"{start.day:02d}",
              "{YYYY2}": f"{end.year:04d}", "{MM2}": f"{end.month:02d}", "{DD2}": f"{end.day:02d}"}
    for k in sorted(values, key=len, reverse=True):
        template = template.replace(k, values[k])
    return template


def render(layout, start, end, name):
    """The album's folder, relative to the pictures root, with the layout's own separators."""
    rng = _fill(getattr(layout, case_of(start, end)), start, end)
    return _fill(layout.path.replace("{range}", rng).replace("{name}", clean_name(name)), start, end)


def preview(layout, name="Event"):
    """One example of every case, for the live preview in Settings."""
    D = dt.date
    return [render(layout, s, e, name) for s, e in ((D(2025, 3, 29), D(2025, 3, 29)), (D(2025, 1, 12), D(2025, 1, 14)),
                                                    (D(2025, 1, 31), D(2025, 2, 4)), (D(2024, 12, 30), D(2025, 1, 2)))]


def _album_template(layout):
    """The last folder of the path pattern: the part an album folder's name follows."""
    return re.split(r"[\\/]", layout.path)[-1]


def _regex(template, rng):
    out, i = "", 0
    pieces = re.split(r"(\{range\}|\{name\}|\{YYYY2?\}|\{MM2?\}|\{DD2?\})", template.replace("{range}", "\0" + rng + "\0"))
    for p in pieces:
        if p in TOKENS:
            # the same variable may appear twice (a year in the path and in the range): later ones just repeat it
            g = TOKENS[p]
            name = re.match(r"\(\?P<(\w+)>", g).group(1)
            out += g if f"(?P<{name}>" not in out else f"(?P={name})"
        elif p == "{name}":
            out += r"(?P<name>.*?\S)"
        else:
            lit = re.escape(p.replace("\0", ""))
            out += re.sub(r"(\\ )+", r"\\s*", lit)
    return "^" + out + "$"


def _date(y, m, d):
    try:
        return dt.date(int(y), int(m), int(d))
    except (TypeError, ValueError):
        return None


def _album_from(g):
    y = int(g["y"])
    start = _date(y, g["m"], g["d"])
    if not start:
        return None
    y2 = int(g.get("y2") or y)
    m2 = g.get("m2") or g["m"]
    d2 = g.get("d2") or g["d"]
    end = _date(y2, m2, d2)
    if not end or end < start or (end - start).days > 366:
        return None
    return start, end


def _words(layout):
    """The user's own words between two dates ("au", "to"), for reading hand-typed folders."""
    out = set()
    for c in CASES[1:]:
        for w in re.findall(r"[^\W\d_]+", re.sub(r"\{\w+\}", " ", getattr(layout, c))):
            out.add(w)
    return out


def parse_album(layout, folder_name):
    """Album(start, end, name) from a folder's name, or None when it is not an album folder."""
    name = folder_name.strip()
    template = _album_template(layout)
    for case in ("other_year", "other_month", "same_month", "one_day"):
        m = re.match(_regex(template, getattr(layout, case)), name)
        if m:
            got = _album_from(m.groupdict())
            if got and (case == "one_day" or got[0] != got[1]):
                return Album(got[0], got[1], m.group("name").strip())
    # Typed by hand: dashes in the date, then a second day after "&", "-" or the layout's word
    words = "|".join(sorted({re.escape(w) for w in _words(layout)} | {"&", r"\+", "-", "–"}, key=len, reverse=True))
    ranged = (r"^(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})\s*(?:" + words + r")\s*"
              r"(?:(?P<y2>\d{4})-)?(?:(?P<m2>\d{1,2})-)?(?P<d2>\d{1,2})(?!\d)(?:\s*[-–]\s*|\s+)(?P<name>.*\S)$")
    # "29, 30 & 31" and "30, 31 & 02-01": a list of days, the last one is the end
    listed = (r"^(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})(?:\s*,\s*\d{1,2})*\s*(?:,|&|" + words + r")\s*"
              r"(?:(?P<m2>\d{1,2})-)?(?P<d2>\d{1,2})(?!\d)(?:\s*[-–]\s*|\s+)(?P<name>.*\S)$")
    single = r"^(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})(?!\d)(?:\s*[-–]\s*|\s+)(?P<name>.*\S)$"
    for rx in (listed, ranged, single):
        m = re.match(rx, name)
        if m:
            got = _album_from(m.groupdict())
            if got:
                return Album(got[0], got[1], m.group("name").strip())
    # "2008-11 - Moving house": a whole month
    m = re.match(r"^(?P<y>\d{4})-(?P<m>\d{1,2})(?![\d-])(?:\s*[-–]\s*|\s+)(?P<name>.*\S)$", name)
    if m:
        start = _date(m["y"], m["m"], 1)
        if start:
            nxt = dt.date(start.year + start.month // 12, start.month % 12 + 1, 1)
            return Album(start, nxt - dt.timedelta(days=1), m.group("name").strip())
    return None


def _year_folders(root):
    return sorted(p for p in Path(root).iterdir() if p.is_dir() and re.fullmatch(r"\d{4}", p.name))


def albums(layout, root):
    """Every album folder under the pictures root, in folder order."""
    root = Path(root)
    if not root.is_dir():
        return []
    has_years = "\\" in layout.path or "/" in layout.path
    parents = _year_folders(root) if has_years else [root]
    out = []
    for parent in parents:
        for f in sorted(p for p in parent.iterdir() if p.is_dir()):
            a = parse_album(layout, f.name)
            if a:
                a.folder = f
                out.append(a)
    return out


@dataclass
class Detected:
    layout: Layout
    albums: int          # folders that look like albums (a date first)
    matched: int         # ... that the found layout reads


def detect(root, language="en"):
    """The layout of an existing pictures root, from its folders' names."""
    root = Path(root)
    years = _year_folders(root) if root.is_dir() else []
    names = [f.name for y in years for f in y.iterdir() if f.is_dir()] if len(years) >= 1 else []
    if not names and root.is_dir():
        names = [p.name for p in root.iterdir() if p.is_dir()]
    dated = [n for n in names if re.match(r"^\d{4}-\d{1,2}(-\d{1,2})?(?!\d)", n)]
    if not dated:
        return Detected(default_layout(language), 0, 0)
    words = Counter()
    seps = Counter()
    for n in dated:
        m = re.match(r"^\d{4}-\d{1,2}-\d{1,2}\s+([^\W\d_]+)\s+\d", n)
        if m:
            words[m.group(1)] += 1
        rest = re.sub(r"^\d{4}-\d{1,2}-\d{1,2}(\s*(&|[^\W\d_]+)\s*(\d{4}-)?(\d{1,2}-)?\d{1,2}(?!\d))?", "", n)
        seps["dash" if re.match(r"^\s+[-–]\s+", rest) else "space"] += 1
    w = words.most_common(1)[0][0] if words else RANGE_WORDS.get(language, "to")
    sep = " - " if seps["dash"] >= seps["space"] else " "
    layout = Layout(path=("{YYYY}\\" if years else "") + "{range}" + sep + "{name}",
                    one_day="{YYYY}-{MM}-{DD}", same_month=f"{{YYYY}}-{{MM}}-{{DD}} {w} {{DD2}}",
                    other_month=f"{{YYYY}}-{{MM}}-{{DD}} {w} {{MM2}}-{{DD2}}",
                    other_year=f"{{YYYY}}-{{MM}}-{{DD}} {w} {{YYYY2}}-{{MM2}}-{{DD2}}")
    matched = sum(parse_album(layout, n) is not None for n in dated)
    return Detected(layout, len(dated), matched)
