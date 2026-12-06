"""Every string the app shows exists in English, French and Dutch, with the same placeholders."""
import re
import pytest
from i18n_keys import keys
from shottag.locales import fr, nl

CATALOGUES = {"fr": fr, "nl": nl}
PH = re.compile(r"\{(\w*)\}")


def test_keys_found():
    m, p = keys()
    assert len(m) > 40 and len(p) > 5


@pytest.mark.parametrize("code", list(CATALOGUES))
def test_every_message_translated(code):
    cat = CATALOGUES[code]
    m, p = keys()
    missing = sorted(k for k in m if k not in cat.MESSAGES)
    assert not missing, f"{code}: {len(missing)} missing: {missing[:10]}"
    missing = sorted(one for one, _ in p if one not in cat.PLURALS)
    assert not missing, f"{code}: plurals missing: {missing}"


@pytest.mark.parametrize("code", list(CATALOGUES))
def test_placeholders_match(code):
    cat = CATALOGUES[code]
    for en, t in cat.MESSAGES.items():
        assert sorted(PH.findall(en)) == sorted(PH.findall(t)), (code, en)
        assert t.strip(), (code, en)
    for en, forms in cat.PLURALS.items():
        assert len(forms) == 2
        for f in forms:
            assert sorted(PH.findall(en)) == sorted(PH.findall(f)), (code, en)


@pytest.mark.parametrize("code", list(CATALOGUES))
def test_no_stale_translations(code):
    """A translation for text the app no longer shows hides that the new text is untranslated."""
    m, p = keys()
    cat = CATALOGUES[code]
    assert not sorted(set(cat.MESSAGES) - m)
    assert not sorted(set(cat.PLURALS) - {one for one, _ in p})
