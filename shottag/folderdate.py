"""Reads a date, or a span of dates, and place names out of a folder name, such as
"2022-05 - Malaga & Barcelona", "Été 2015", "13-20 juillet 2019" or "Scans 1980s".

Names with no date give None. Camera folder names (IMG_2045, 100CANON), screen
sizes (1920x1080) and future years are not dates."""
import calendar, datetime as dt, re
from dataclasses import dataclass

MONTHS = {}
for i, names in enumerate([
        "january janvier januari enero januar gennaio jan janv",
        "february fevrier février februari febrero februar febbraio feb fev fév févr fevr",
        "march mars maart marzo märz marz mar mrt",
        "april avril abril apr avr",
        "may mai mei mayo maggio",
        "june juin juni junio giugno jun",
        "july juillet juli julio luglio jul juil",
        "august aout août augustus agosto aug",
        "september septembre septiembre settembre sep sept",
        "october octobre oktober octubre ottobre oct okt",
        "november novembre noviembre nov",
        "december decembre décembre dezember diciembre dicembre dec déc dez"], start=1):
    for n in names.split():
        MONTHS[n] = i

SEASONS = {  # month span
    "spring": (3, 5), "printemps": (3, 5), "lente": (3, 5), "voorjaar": (3, 5), "primavera": (3, 5), "frühling": (3, 5),
    "summer": (6, 9), "été": (6, 9), "ete": (6, 9), "zomer": (6, 9), "verano": (6, 9), "sommer": (6, 9),
    "autumn": (9, 11), "fall": (9, 11), "automne": (9, 11), "herfst": (9, 11), "otoño": (9, 11), "herbst": (9, 11),
    "winter": (1, 12), "hiver": (1, 12), "invierno": (1, 12),
}
CHRISTMAS = {"noël", "noel", "christmas", "xmas", "kerst", "kerstmis", "navidad", "weihnachten"}
EASTER = {"pâques", "paques", "easter", "pasen", "pascua", "ostern"}
NEWYEAR = {"nouvel an", "réveillon", "reveillon", "new year", "nieuwjaar", "oud en nieuw", "silvester", "nochevieja"}

CAMERA_PREFIX = re.compile(r"(?i)^(img|dsc|dscn|dscf|dji|gopr|gp|mvi|mov|vid|pxl|p|sam|imag|wp|_dsc|dcim)[ _-]?\d")


@dataclass
class FolderDate:
    start: dt.date
    end: dt.date
    precision: str      # day, days, month, months, season, year, years, decade
    text: str           # the part of the name that gave the date

    def contains(self, d):
        return self.start <= d <= self.end


def _today():
    return dt.date.today()


def _valid_year(y):
    return 1826 <= y <= _today().year


def _month_end(y, m):
    return dt.date(y, m, calendar.monthrange(y, m)[1])


def _date(y, m, d):
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    day = (h + l_ - 7 * m + 114) % 31 + 1
    return dt.date(y, month, day)


SEP = r"[-_. ]"
Y = r"(?P<y>(?:18|19|20)\d\d)"
NB = r"(?<![\dA-Za-z])"          # not glued to a letter or digit before
NA = r"(?![\d])(?!x\d)(?!p\b)(?![A-Za-z]{0,1}\d)"   # not followed by a digit, "x1080", "p"
MONTH_WORD = "|".join(sorted((re.escape(k) for k in MONTHS), key=len, reverse=True))


def _fold(s):
    return s.lower()


def parse(name, parent=None):
    """(FolderDate or None, place text). parent: the FolderDate of the enclosing folder, used
    when this name has only a month or a day ("05 - Malaga" inside "2022")."""
    raw = name.strip()
    if not raw or CAMERA_PREFIX.match(raw) or re.fullmatch(r"(?i)\d{3}[A-Z_]{5}|\d{3}GOPRO|\d{3}MEDIA|DCIM", raw):
        return None, ""
    low = _fold(raw)
    for fn in (_full_range, _full_date, _day_range_month_word, _day_month_word, _year_month_range,
               _year_month, _month_word, _holiday, _season, _decade, _year_range, _year, _month_only):
        r = fn(raw, low, parent)
        if r:
            fd, span = r
            if fd.start > _today() or fd.end < fd.start:
                continue
            place = _place_text(raw[:span[0]] + " " + raw[span[1]:])
            return fd, place
    return None, _place_text(raw)


def _place_text(s):
    s = re.sub(r"(?i)\b(scans?|photos?|pictures?|vid[eé]os?|foto'?s|films?|img|dcim|backup|export|new folder|nouveau dossier)\b", " ", s)
    s = re.sub(r"[\[\](){}#~]+", " ", s)
    s = s.replace("_", " ")
    s = re.sub(r"\s+[-–—]+\s*|\s*[-–—]+\s+|\s*[–—]+\s*", " - ", s)
    s = re.sub(r"\s+", " ", s).strip(" -_.,;&+")
    return s


def places_in(text):
    """Splits "Malaga & Barcelona" into ["Malaga", "Barcelona"]."""
    parts = re.split(r"\s*(?:&|,|\+|/|;| - | et | and | en | y | und | e | met | avec | with )\s*", text, flags=re.I)
    return [p.strip(" -.") for p in parts if p.strip(" -.") and not p.strip().isdigit()]


# --- Each finder returns (FolderDate, (start, end) of the match) or None.

def _full_range(raw, low, parent):
    # 2022-05-13 - 2022-05-20 ; 2022-05-13 to 20 ; 20220513-20220520
    m = re.search(NB + Y + r"(?P<s1>" + SEP + r"?)(?P<m>0[1-9]|1[0-2])(?P=s1)(?P<d>0[1-9]|[12]\d|3[01])"
                  r"\s*(?:-|–|to|au|à|tot|bis|>)\s*"
                  r"(?:(?P<y2>(?:18|19|20)\d\d)" + SEP + r"?(?P<m2>0[1-9]|1[0-2])" + SEP + r"?)?(?P<d2>0[1-9]|[12]\d|3[01])" + NA, raw)
    if not m:
        return None
    y = int(m["y"])
    a = _date(y, int(m["m"]), int(m["d"]))
    b = _date(int(m["y2"] or y), int(m["m2"] or m["m"]), int(m["d2"]))
    if a and b and _valid_year(y) and a < b and (b - a).days < 400:
        return FolderDate(a, b, "days", m.group(0)), m.span()


def _full_date(raw, low, parent):
    m = re.search(NB + Y + r"(?P<s>" + SEP + r"?)(?P<m>0[1-9]|1[0-2])(?P=s)(?P<d>0[1-9]|[12]\d|3[01])" + NA, raw)
    if m and _valid_year(int(m["y"])):
        d = _date(int(m["y"]), int(m["m"]), int(m["d"]))
        if d:
            return FolderDate(d, d, "day", m.group(0)), m.span()
    m = re.search(NB + r"(?P<d>0?[1-9]|[12]\d|3[01])(?P<s>[-_.])(?P<m>0?[1-9]|1[0-2])(?P=s)" + Y + NA, raw)
    if m and _valid_year(int(m["y"])):
        d = _date(int(m["y"]), int(m["m"]), int(m["d"]))
        if d:
            return FolderDate(d, d, "day", m.group(0)), m.span()


def _day_range_month_word(raw, low, parent):
    m = re.search(NB + r"(?P<d1>[12]?\d|3[01])(?:er)?\s*(?:-|–|au|to|tot|bis)\s*(?P<d2>[12]?\d|3[01])\s+(?P<mw>" + MONTH_WORD +
                  r")\.?\s+" + Y + NA, low)
    if m and _valid_year(int(m["y"])):
        y, mo = int(m["y"]), MONTHS[m["mw"]]
        a, b = _date(y, mo, int(m["d1"])), _date(y, mo, int(m["d2"]))
        if a and b and a <= b:
            return FolderDate(a, b, "days", raw[m.start():m.end()]), m.span()


def _day_month_word(raw, low, parent):
    m = re.search(NB + r"(?P<d>[12]?\d|3[01])(?:er|st|nd|rd|th)?\s+(?P<mw>" + MONTH_WORD + r")\.?\s+" + Y + NA, low)
    if m and _valid_year(int(m["y"])):
        d = _date(int(m["y"]), MONTHS[m["mw"]], int(m["d"]))
        if d:
            return FolderDate(d, d, "day", raw[m.start():m.end()]), m.span()


def _year_month_range(raw, low, parent):
    # juillet-août 2019 ; 2019 juillet-août
    m = re.search(r"(?<![a-zà-ü])(?P<m1>" + MONTH_WORD + r")\.?\s*(?:-|–|/|&|et|and|en|y)\s*(?P<m2>" + MONTH_WORD +
                  r")\.?\s+" + Y + NA, low)
    if m and _valid_year(int(m["y"])):
        y, a, b = int(m["y"]), MONTHS[m["m1"]], MONTHS[m["m2"]]
        if a < b:
            return FolderDate(dt.date(y, a, 1), _month_end(y, b), "months", raw[m.start():m.end()]), m.span()


def _year_month(raw, low, parent):
    m = re.search(NB + Y + r"(?P<s>" + SEP + r"?)(?P<m>0[1-9]|1[0-2])" + NA, raw)
    if m and _valid_year(int(m["y"])) and (m["s"] or not re.match(r"\d", raw[m.end():m.end() + 1] or "")):
        y, mo = int(m["y"]), int(m["m"])
        return FolderDate(dt.date(y, mo, 1), _month_end(y, mo), "month", m.group(0)), m.span()
    m = re.search(NB + r"(?P<m>0?[1-9]|1[0-2])[-_./]" + Y + NA, raw)
    if m and _valid_year(int(m["y"])):
        y, mo = int(m["y"]), int(m["m"])
        return FolderDate(dt.date(y, mo, 1), _month_end(y, mo), "month", m.group(0)), m.span()


def _month_word(raw, low, parent):
    m = re.search(r"(?<![a-zà-ü])(?P<mw>" + MONTH_WORD + r")\.?\s*[-_ ]?\s*" + Y + NA, low) or \
        re.search(NB + Y + r"\s*[-_ ]?\s*(?P<mw>" + MONTH_WORD + r")(?![a-zà-ü])", low)
    if m and _valid_year(int(m["y"])):
        y, mo = int(m["y"]), MONTHS[m["mw"]]
        return FolderDate(dt.date(y, mo, 1), _month_end(y, mo), "month", raw[m.start():m.end()]), m.span()


def _holiday(raw, low, parent):
    for words, kind in ((CHRISTMAS, "xmas"), (EASTER, "easter"), (NEWYEAR, "newyear")):
        for w in words:
            m = re.search(r"(?<![a-zà-ü])" + re.escape(w) + r"(?![a-zà-ü])\s*[-_ ]?\s*" + Y + NA, low) or \
                re.search(NB + Y + r"\s*[-_ ]?\s*" + re.escape(w) + r"(?![a-zà-ü])", low)
            if m and _valid_year(int(m["y"])):
                y = int(m["y"])
                if kind == "xmas":
                    a, b = dt.date(y, 12, 18), dt.date(y + 1, 1, 2)
                elif kind == "easter":
                    e = easter(y)
                    a, b = e - dt.timedelta(days=9), e + dt.timedelta(days=9)
                else:
                    a, b = dt.date(y - 1, 12, 30), dt.date(y, 1, 2)
                return FolderDate(a, b, "days", raw[m.start():m.end()]), m.span()


def _season(raw, low, parent):
    for w, (a, b) in SEASONS.items():
        m = re.search(r"(?<![a-zà-ü])" + re.escape(w) + r"(?![a-zà-ü])\s*[-_ ]?\s*" + Y + NA, low) or \
            re.search(NB + Y + r"\s*[-_ ]?\s*" + re.escape(w) + r"(?![a-zà-ü])", low)
        if m and _valid_year(int(m["y"])):
            y = int(m["y"])
            return FolderDate(dt.date(y, a, 1), _month_end(y, b), "season", raw[m.start():m.end()]), m.span()


def _decade(raw, low, parent):
    m = re.search(NB + r"(?P<y>(?:18|19|20)\d0)'?s(?![a-z])", low) or \
        re.search(r"(?:années|annees|jaren|years)\s+(?P<y>(?:19)?[2-9]0)(?!\d)", low)
    if m:
        y = int(m["y"])
        y = y + 1900 if y < 100 else y
        if _valid_year(y):
            return FolderDate(dt.date(y, 1, 1), dt.date(min(y + 9, _today().year), 12, 31), "decade",
                              raw[m.start():m.end()]), m.span()


def _year_range(raw, low, parent):
    m = re.search(NB + r"(?P<a>(?:18|19|20)\d\d)\s*(?:-|–|à|to|tot|/)\s*(?P<b>(?:18|19|20)\d\d)" + NA, raw)
    if m:
        a, b = int(m["a"]), int(m["b"])
        if _valid_year(a) and _valid_year(b) and a < b <= a + 30:
            return FolderDate(dt.date(a, 1, 1), dt.date(b, 12, 31), "years", m.group(0)), m.span()


def _year(raw, low, parent):
    m = re.search(NB + Y + NA, raw)
    if m and _valid_year(int(m["y"])):
        before = raw[:m.start()]
        if re.search(r"(?i)(img|dsc|mvi|vid|gopr|pxl|canon|nikon|sony|eos|n°|no\.|#)\s*[_-]?$", before):
            return None
        y = int(m["y"])
        return FolderDate(dt.date(y, 1, 1), dt.date(y, 12, 31), "year", m.group(0)), m.span()


def _month_only(raw, low, parent):
    """"05 - Malaga" or "Mai" inside a folder that gave a year."""
    if not parent or parent.precision != "year":
        return None
    y = parent.start.year
    m = re.match(r"\s*(?P<m>0[1-9]|1[0-2])(?:\s*[-_. ]\s*(?P<d>0[1-9]|[12]\d|3[01]))?(?!\d)", raw)
    if m:
        mo = int(m["m"])
        if m["d"]:
            d = _date(y, mo, int(m["d"]))
            if d:
                return FolderDate(d, d, "day", m.group(0)), m.span()
        return FolderDate(dt.date(y, mo, 1), _month_end(y, mo), "month", m.group(0)), m.span()
    m = re.match(r"\s*(?P<mw>" + MONTH_WORD + r")(?![a-zà-ü])", low)
    if m:
        mo = MONTHS[m["mw"]]
        return FolderDate(dt.date(y, mo, 1), _month_end(y, mo), "month", raw[m.start():m.end()]), m.span()


def for_path(rel_parts):
    """The date and place of a file from its folders, innermost first. rel_parts: the folder
    names from the library root down to the file's folder. Returns (FolderDate, place, folder name)."""
    parent, best, place, where = None, None, "", ""
    for part in rel_parts:
        fd, pl = parse(part, parent)
        if fd:
            best, parent, where = fd, fd, part
        if pl:
            place = pl          # the innermost folder that names a place wins
    return best, place, where
