import os, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def own_data_folder(tmp_path, monkeypatch):
    """Each test gets its own journal, backups and settings, never the user's."""
    d = tmp_path / "appdata"
    d.mkdir()
    monkeypatch.setenv("SHOTTAG_DATA", str(d))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))      # where the chosen data folder is written down
    return d


@pytest.fixture(autouse=True)
def no_calendar(monkeypatch):
    """No test reads the calendar kept on this computer."""
    from shottag import calendars
    monkeypatch.setattr(calendars, "source", lambda: None)


@pytest.fixture(scope="session")
def qapp_instance():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
