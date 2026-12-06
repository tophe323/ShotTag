"""The app's languages. English is written in the code. French and Dutch are modules in
locales/ that map the English text to its translation. Anything missing shows in English,
and the check fails when anything is missing."""
import contextlib, threading

LANGUAGES = {"en": "English", "fr": "Français", "nl": "Nederlands"}
QT_NAMES = {"fr": "fr", "nl": "nl"}

_ENGLISH = {"code": "en", "messages": {}, "plurals": {}}
_state = dict(_ENGLISH)
_local = threading.local()


def _now():
    return _ENGLISH if getattr(_local, "english", 0) else _state


def N_(text):
    """Marks English text that is translated where it is shown."""
    return text


def catalogue(code):
    from .locales import fr, nl
    mod = {"fr": fr, "nl": nl}.get(code)
    return (mod.MESSAGES, mod.PLURALS) if mod else ({}, {})


def set_language(code):
    code = code if code in LANGUAGES else "en"
    messages, plurals = catalogue(code)
    _state.update(code=code, messages=messages, plurals=plurals)
    return code


def language():
    return _now()["code"]


def tr(text):
    if not text:
        return text
    return _now()["messages"].get(text, text)


def plural_index(n, code=None):
    code = code or _now()["code"]
    if code == "fr":
        return 0 if abs(n) < 2 else 1
    return 0 if n == 1 else 1


def ntr(one, many, n):
    """The singular or plural English text, translated. Use {n} in both and .format(n=n)."""
    forms = _now()["plurals"].get(one)
    if forms:
        return forms[plural_index(n)]
    return one if n == 1 else many


def num(x, digits=1):
    s = f"{x:.{digits}f}"
    return s if _now()["code"] == "en" else s.replace(".", ",")


@contextlib.contextmanager
def english():
    _local.english = getattr(_local, "english", 0) + 1
    try:
        yield
    finally:
        _local.english -= 1
