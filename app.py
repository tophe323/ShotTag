"""Starts ShotTag. `ShotTag.exe --selftest out.json` checks the bundled parts and exits."""
import json, sys


def selftest(out):
    result = {}
    try:
        from shottag import exif, geocode, faces
        with exif.ExifTool() as et:
            result["exiftool"] = et.version()
        g = geocode.Gazetteer()
        result["malaga"] = [g.find("Malaga")[0].name, g.find("Malaga")[0].country]
        result["address"] = g.address(36.68604772, 27.37375108)     # needs the bundled country borders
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
