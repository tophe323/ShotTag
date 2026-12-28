"""Keywords go next to the ones already in a file, never in their place, and what 0.6 left in the search index (the
text Windows read in a picture, the keywords its picture model gave) is still found by 0.7."""
import json
import sqlite3
from helpers.media import EXIFTOOL, exiftool_json, make_photo, run, sha256
from shottag import index, journal, proposals as P, scan, tools, writer
from shottag.exif import ExifTool


def test_keywords_are_written_next_to_yours(tmp_path):
    f = make_photo(tmp_path / "IMG_1.jpg")
    assert run([EXIFTOOL, "-overwrite_original", "-codedcharacterset=utf8", "-IPTC:Keywords=Mes vacances",
                "-XMP-dc:Subject=Mes vacances", str(f)]).returncode == 0
    before = sha256(f)
    with ExifTool() as et:
        items = scan.read_items([f], tmp_path, et)
        plans = writer.plan([P.Proposal(str(f), P.WORDS, ["cat", "beach"], status="accepted")], {str(i.path): i for i in items}, "infile")
        j = journal.Journal()
        batch = writer.apply(plans, j, et, root=tmp_path)
    assert plans[0].message == "Written in the file.", plans[0].message
    m = exiftool_json(f, "IPTC:Keywords", "XMP-dc:Subject", extra=("-G1",))
    assert m["XMP-dc:Subject"] == m["IPTC:Keywords"] == ["Mes vacances", "cat", "beach"]
    assert all(r == "Restored." for _p, r in writer.undo(batch, j))
    assert sha256(f) == before


def test_what_an_older_version_read_in_a_picture_is_still_found(qapp_instance, tmp_path):
    from shottag.ui import MainWindow
    sign = make_photo(tmp_path / "lib" / "sign.jpg")
    db = sqlite3.connect(tools.app_data() / "index.sqlite")          # as 0.6.2 made it
    db.executescript("""CREATE TABLE pictures (path TEXT PRIMARY KEY, stamp TEXT, vec BLOB, keywords TEXT, text TEXT);
                        CREATE TABLE looks (path TEXT PRIMARY KEY, body TEXT);
                        CREATE VIRTUAL TABLE search USING fts5(path UNINDEXED, body);""")
    db.execute("INSERT INTO pictures VALUES (?,?,?,?,?)", (str(sign), "1:1", b"", json.dumps(["Shop"]), "Boulangerie 1-ABC-234"))
    db.execute("INSERT INTO search VALUES (?,?)", (str(sign), "sign shop boulangerie 1 abc 234"))
    db.commit()
    db.close()
    w = MainWindow()
    w.load_folder(tmp_path / "lib", show_progress=False)
    for text in ("boulangerie", "abc 234", "1-ABC-234", "shop", "shop boulangerie"):
        assert w.run_search(text) == [str(sign)], text
    assert w.run_search("bakery") == []
    w.close()
    db = sqlite3.connect(tools.app_data() / "index.sqlite")          # and 0.6.2 still finds its own
    assert db.execute("SELECT text FROM pictures").fetchall() == [("Boulangerie 1-ABC-234",)]
    assert db.execute("SELECT count(*) FROM search WHERE body MATCH 'boulangerie'").fetchone() == (1,)
    db.close()


def test_accents_capitals_and_punctuation_do_not_matter():
    assert index.normalise("Été à la PLAGE, 1-ABC-234!") == index.normalise("ete a la plage 1 abc 234l")
    assert index.normalise(None) == ""
