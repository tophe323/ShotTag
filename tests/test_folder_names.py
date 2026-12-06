"""Folder-name parsing on real-style names, bad ones included. Expected values are written by
hand here, not computed by the app."""
import datetime as dt
import pytest
from shottag import folderdate

D = dt.date
# name -> (start, end, place) ; None means "no date in this name"
CASES = {
    "2022-05 - Malaga & Barcelona": (D(2022, 5, 1), D(2022, 5, 31), "Malaga & Barcelona"),
    "2022-05-13 Mariage Julie": (D(2022, 5, 13), D(2022, 5, 13), "Mariage Julie"),
    "2019_07_14 Feu d'artifice": (D(2019, 7, 14), D(2019, 7, 14), "Feu d'artifice"),
    "20180623 Kermesse": (D(2018, 6, 23), D(2018, 6, 23), "Kermesse"),
    "2018.06.23": (D(2018, 6, 23), D(2018, 6, 23), ""),
    "23-06-2018 Anniversaire": (D(2018, 6, 23), D(2018, 6, 23), "Anniversaire"),
    "3.8.2011 Brugge": (D(2011, 8, 3), D(2011, 8, 3), "Brugge"),
    "2015-08-01 - 2015-08-15 Corse": (D(2015, 8, 1), D(2015, 8, 15), "Corse"),
    "2015-08-01 au 15 Corse": (D(2015, 8, 1), D(2015, 8, 15), "Corse"),
    "13-20 juillet 2019 Ardèche": (D(2019, 7, 13), D(2019, 7, 20), "Ardèche"),
    "1er mai 2008 Liège": (D(2008, 5, 1), D(2008, 5, 1), "Liège"),
    "mai 2022": (D(2022, 5, 1), D(2022, 5, 31), ""),
    "Mai 2022 Rome": (D(2022, 5, 1), D(2022, 5, 31), "Rome"),
    "May 2014 - London": (D(2014, 5, 1), D(2014, 5, 31), "London"),
    "Augustus 2016 Texel": (D(2016, 8, 1), D(2016, 8, 31), "Texel"),
    "2009 Septembre Lisbonne": (D(2009, 9, 1), D(2009, 9, 30), "Lisbonne"),
    "Fév 2012 ski Tignes": (D(2012, 2, 1), D(2012, 2, 29), "ski Tignes"),
    "juillet-août 2019 Bretagne": (D(2019, 7, 1), D(2019, 8, 31), "Bretagne"),
    "05-2022 Porto": (D(2022, 5, 1), D(2022, 5, 31), "Porto"),
    "2021_03": (D(2021, 3, 1), D(2021, 3, 31), ""),
    "Été 2015 - Grèce": (D(2015, 6, 1), D(2015, 9, 30), "Grèce"),
    "Zomer 2017 Zeeland": (D(2017, 6, 1), D(2017, 9, 30), "Zeeland"),
    "Summer 2010 Croatia": (D(2010, 6, 1), D(2010, 9, 30), "Croatia"),
    "Printemps 2004": (D(2004, 3, 1), D(2004, 5, 31), ""),
    "Hiver 2013 Chamonix": (D(2013, 1, 1), D(2013, 12, 31), "Chamonix"),
    "Noël 2018": (D(2018, 12, 18), D(2019, 1, 2), ""),
    "Kerstmis 2011 Gent": (D(2011, 12, 18), D(2012, 1, 2), "Gent"),
    "Christmas 2020": (D(2020, 12, 18), D(2021, 1, 2), ""),
    "Pâques 2019 Mamie": (D(2019, 4, 12), D(2019, 4, 30), "Mamie"),
    "Nouvel an 2000": (D(1999, 12, 30), D(2000, 1, 2), ""),
    "1998": (D(1998, 1, 1), D(1998, 12, 31), ""),
    "1987 - Vacances Espagne": (D(1987, 1, 1), D(1987, 12, 31), "Vacances Espagne"),
    "Vacances 1992 Italie": (D(1992, 1, 1), D(1992, 12, 31), "Vacances Italie"),
    "Scans 1980s": (D(1980, 1, 1), D(1989, 12, 31), ""),
    "Années 70 album grand-mère": (D(1970, 1, 1), D(1979, 12, 31), "album grand-mère"),
    "2003-2005 Erasmus Madrid": (D(2003, 1, 1), D(2005, 12, 31), "Erasmus Madrid"),
    "Paris 2011": (D(2011, 1, 1), D(2011, 12, 31), "Paris"),
    "New York (2016)": (D(2016, 1, 1), D(2016, 12, 31), "New York"),
    "[2007] Tenerife": (D(2007, 1, 1), D(2007, 12, 31), "Tenerife"),
    "Photos 2001 Maison": (D(2001, 1, 1), D(2001, 12, 31), "Maison"),
    "2024-02-30 bad day": (D(2024, 2, 1), D(2024, 2, 29), "30 bad day"),
    # Bad ones: no date must come out
    "IMG_2045": None,
    "IMG_1998": None,
    "DSC_2010": None,
    "100CANON": None,
    "101GOPRO": None,
    "DCIM": None,
    "Wallpapers 1920x1080": None,
    "Videos 1080p": None,
    "Canon EOS 2000D": None,
    "Photos 3000": None,
    "2099 future": None,
    "Famille": None,
    "Divers": None,
    "Camera Roll": None,
    "WhatsApp Images": None,
    "Room 1234": None,
    "Batch 0815": None,
    "N° 1999": None,
}
assert len(CASES) >= 50


@pytest.mark.parametrize("name", list(CASES))
def test_folder_name(name):
    fd, place = folderdate.parse(name)
    want = CASES[name]
    if want is None:
        assert fd is None, f"{name!r} should give no date, got {fd}"
        return
    assert fd is not None, f"{name!r} should give a date"
    assert (fd.start, fd.end) == want[:2], name
    assert place == want[2], name


def test_nested_month_inside_year():
    fd, place, _ = folderdate.for_path(["2022", "05 - Malaga & Barcelona"])
    assert (fd.start, fd.end) == (D(2022, 5, 1), D(2022, 5, 31))
    assert place == "Malaga & Barcelona"
    fd, place, _ = folderdate.for_path(["2019", "Juillet", "Plage"])
    assert (fd.start, fd.end) == (D(2019, 7, 1), D(2019, 7, 31))
    assert place == "Plage"


def test_places_split():
    assert folderdate.places_in("Malaga & Barcelona") == ["Malaga", "Barcelona"]
    assert folderdate.places_in("Paris, Lyon et Nice") == ["Paris", "Lyon", "Nice"]
    assert folderdate.places_in("Gent en Brugge") == ["Gent", "Brugge"]
