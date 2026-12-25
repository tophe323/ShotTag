"""Starts ShotTag. `ShotTag.exe --selftest out.json` checks the bundled parts and exits."""
import json, sys


def write_and_undo():
    """A photo score and a date written into a generated picture, read back, then undone byte for byte."""
    import os, tempfile
    from pathlib import Path
    from PIL import Image
    from shottag import exif, journal, proposals as P, scan, writer
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["SHOTTAG_DATA"] = tmp            # its own journal, not the user's
        photo = Path(tmp) / "test.jpg"
        Image.new("RGB", (64, 48), (200, 120, 40)).save(photo)
        before = photo.read_bytes()
        score = dict(score=80, technique=20, composition=20, people=20, emotion=20, by="test", top=1, top_by="test")
        date = "2024:11:05 10:00:00"
        with exif.ExifTool() as et:
            item = scan.read_items([photo], Path(tmp), et)[0]
            plans = writer.plan([P.Proposal(str(photo), P.SCORE, score, status="accepted"),
                                 P.Proposal(str(photo), P.DATE, date, status="accepted")], {str(photo): item}, "infile")
            j = journal.Journal()
            batch = writer.apply(plans, j, et)
            again = scan.read_items([photo], Path(tmp), et)[0]
        if again.score != score or again.date != date:
            raise RuntimeError(f"read back {again.score} {again.date}: {plans[0].message}")
        writer.undo(batch, j)
        if photo.read_bytes() != before:
            raise RuntimeError("undo did not give the picture back")
    return True


def selftest(out):
    result = {}
    try:
        from shottag import exif, geocode, faces
        with exif.ExifTool() as et:
            result["exiftool"] = et.version()
        g = geocode.Gazetteer()
        result["malaga"] = [g.find("Malaga")[0].name, g.find("Malaga")[0].country]
        result["address"] = g.address(36.69, 27.37)     # needs the bundled country borders
        from PySide6.QtWidgets import QApplication
        from shottag import theme, ui, config
        app = QApplication.instance() or QApplication([])
        theme.apply_theme(app)
        w = ui.MainWindow()                                          # the window builds: Qt, theme, languages
        result["window"] = [w.windowTitle(), w.page_titles()]
        w.et.close()
        result["version"] = config.VERSION
        m = faces.FaceModel()
        result["face_providers"] = m.det.get_providers()
        result["gpu"] = m.gpu
        from shottag import tagger
        t = tagger.Tagger()
        result["tags"] = [list(t.text_vectors(["a cat"]).shape), t.vision.get_providers()]
        result["written_and_undone"] = write_and_undo()
        result["ok"] = True
    except Exception as e:
        result["ok"] = False
        result["error"] = f"{type(e).__name__}: {e}"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(sys.argv[2]))
    from shottag.ui import main
    sys.exit(main())
