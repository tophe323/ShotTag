"""The Highlights step: score the photos of an album, see its top 5 or top 10, review the scores
before they are written. The engine is chosen in Settings; score.py does the scoring."""
from pathlib import Path
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QProgressDialog, QPushButton)
from . import ai, keys, proposals as P, score
from .i18n import N_, ntr, tr
from .sortui import THUMB, thumbnail
from .ui import ReviewPage

ENGINE_NAMES = {"claude": N_("Anthropic Claude: Haiku scores, Sonnet picks the top"),
                "gemini": N_("Google Gemini"), "local": N_("This computer: free, nothing is sent")}


class HighlightsPage(ReviewPage):
    """Scores to review, as in the other steps, under the album's best photos."""

    def __init__(self, win, fields, grouping, title=""):
        self.albums = QComboBox()
        self.albums.setObjectName("album_choice")
        self.size = QComboBox()
        self.size.setObjectName("top_size")
        self.size.addItem("", 5)
        self.size.addItem("", 10)
        self.size.setCurrentIndex(1)
        self.top = QListWidget()
        self.top.setObjectName("top")
        self.result = QLabel()
        super().__init__(win, fields, grouping, title)
        self.score_button = QPushButton()
        self.score_button.setObjectName("primary")
        self.score_button.clicked.connect(lambda: self.win.score_photos())
        bar = QHBoxLayout()
        bar.addWidget(self.albums, 1)
        bar.addWidget(self.size)
        bar.addWidget(self.score_button)
        self.by = QLabel()
        self.by.setObjectName("hint")
        self.result.setObjectName("hint")
        self.result.setWordWrap(True)
        self.result.hide()
        self.top.setViewMode(QListWidget.IconMode)
        self.top.setIconSize(THUMB)
        self.top.setGridSize(QSize(THUMB.width() + 16, THUMB.height() + 30))
        self.top.setMovement(QListWidget.Static)
        self.top.setWrapping(False)
        self.top.setFixedHeight(THUMB.height() + 58)
        self.top.itemDoubleClicked.connect(self.show_in_folder)
        lay = self.layout()
        lay.insertLayout(2, bar)
        lay.insertWidget(3, self.result)
        lay.insertWidget(4, self.by)
        lay.insertWidget(5, self.top)
        lay.addStretch(0)                       # everything written: the top stays at the top of the page
        self.table.setColumnHidden(3, True)     # who scored is said above the top; the reason is in the tooltip
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.preview.setMinimumHeight(120)
        self._split.widget(1).layout().setStretch(0, 5)
        self._thumbs, self._shown = {}, None
        self.albums.currentIndexChanged.connect(self.album_chosen)
        self.groups.currentRowChanged.connect(self.group_chosen)
        self.size.currentIndexChanged.connect(self.show_top)
        self.retranslate()

    # --- the albums of the folder that was read
    def members(self):
        """{album folder: its photos}"""
        out = {}
        for i in self.win.items:
            if i.kind == "photo":
                out.setdefault(score.album_of(i), []).append(i)
        return out

    def current_album(self):
        """The album chosen, or None for all of them."""
        return self.albums.currentData()

    def album_chosen(self, *_):
        """The scores to review follow the album above..."""
        for row in range(self.groups.count()):
            if self.groups.item(row).data(Qt.UserRole) == self.current_album():
                self.groups.setCurrentRow(row)
        self.show_top()

    def group_chosen(self, *_):
        """...and the other way round, unless you chose all the albums."""
        i = self.albums.findData(self.current_key())
        if i >= 0 and self.current_album() is not None:
            self.albums.setCurrentIndex(i)

    def values(self, items):
        """{path: score}: what you have not rejected here, else what the file holds."""
        new = {p.path: p.new for p in self.mine() if p.status != "rejected"}
        return {str(i.path): new.get(str(i.path)) or i.score for i in items if new.get(str(i.path)) or i.score}

    def top_paths(self):
        members = self.members().get(self.current_album(), [])
        placed = sorted((v["top"], p) for p, v in self.values(members).items() if v["top"])
        return [p for _n, p in placed][:self.size.currentData()]

    # --- on screen
    def retranslate(self):
        super().retranslate()
        if not hasattr(self, "score_button"):
            return
        self.hint.setText(tr("Each photo gets up to 25 for technique, composition, people, and emotion and memory. The best "
                             "ones make the album's top. Accept the scores, then press Write to keep them in the files."))
        self.score_button.setText(tr("Score the photos…"))
        for i, n in enumerate((5, 10)):
            self.size.setItemText(i, tr("Top {n}").format(n=n))
        last = self.albums.count() - 1
        if last > 0 and self.albums.itemData(last) is None:
            self.albums.setItemText(last, tr("All albums"))
        self._shown = None
        self.show_top()

    def reload(self):
        super().reload()
        folders = sorted(self.members())
        if [self.albums.itemData(i) for i in range(self.albums.count())] != folders + [None] * (len(folders) > 1):
            keep = self.current_album()
            self.albums.blockSignals(True)
            self.albums.clear()
            for f in folders:
                self.albums.addItem(Path(f).name or f, f)
            if len(folders) > 1:
                self.albums.addItem(tr("All albums"), None)
            self.albums.setCurrentIndex(folders.index(keep) if keep in folders else 0 if folders else -1)
            self.albums.blockSignals(False)
        self._shown = None
        self.show_top()

    def update_counts(self):
        super().update_counts()
        self.show_top()

    def show_top(self, *_):
        if not hasattr(self, "score_button"):
            return
        self.score_button.setEnabled(bool(self.members()))
        paths = self.top_paths()
        # the empty step's text only when there is nothing at all to see here
        self.empty.setVisible(not paths and not self.group_rows)
        self.top.setVisible(bool(paths))
        values = self.values(self.members().get(self.current_album(), []))
        by = values[paths[0]]["top_by"] if paths else None
        self.by.setVisible(bool(paths))
        if paths:
            compared = by != values[paths[0]]["by"]
            self.by.setText((tr("Top set by {ai}, which compared the album's best photos side by side.") if compared
                             else tr("Top set by the scores of {ai}.")).format(ai=by))
        if self._shown == paths:
            return
        self._shown = paths
        self.top.clear()
        for p in paths:
            # its own place, as in the list and in the file, even when you rejected one before it;
            # no score here: a comparison can place a photo above one with a higher score
            it = QListWidgetItem(thumbnail(p, self._thumbs), str(values[p]["top"]))
            it.setToolTip(Path(p).name)
            it.setData(Qt.UserRole, p)
            it.setTextAlignment(Qt.AlignHCenter)
            self.top.addItem(it)

    def show_preview(self, current, previous=None):
        super().show_preview(current, previous)
        picture, room = self.preview.pixmap(), self.preview.contentsRect().height()
        if not picture.isNull() and picture.height() > room:        # the whole photo, however low the page
            self.preview.setPixmap(picture.scaledToHeight(room, Qt.SmoothTransformation))

    def show_in_folder(self, item):
        import subprocess
        subprocess.Popen(["explorer", "/select,", item.data(Qt.UserRole)])


def question(win, est, already):
    """What the user says yes or no to: how many photos, to whom, what is visible on them, the cost."""
    label = ai.PROVIDERS[est.engine]["label"]
    lines = [ntr("Send {n} photo to {ai} ({model}) to be scored?", "Send {n} photos to {ai} ({model}) to be scored?",
                 len(est.paths)).format(n=len(est.paths), ai=label, model=est.model)]
    if est.compared:
        lines.append(tr("Then {model} compares each album's best photos ({n} in all) and sets its top.").format(
            model=score.SONNET, n=est.compared))
    if already:
        lines.append(ntr("{n} photo already scored: not scored again.", "{n} photos already scored: not scored again.",
                         already).format(n=already))
    lines += ["", tr("Estimated cost: about {usd} US dollars, {most} if every answer were as long as allowed.").format(
        usd=f"{est.usd:.2f}", most=f"{est.usd_max:.2f}"), "",
        tr("Photos of people go to {ai} with their faces visible: the score needs them. Each photo is sent at most {side} "
           "pixels wide, without its metadata, its file name or anyone's name. The face recognition data stays on this "
           "computer.").format(ai=label, side=score.SIDE)]
    return "\n".join(lines)


def run(win, page, confirm=None, transport=None, compare=None):
    """Scores the chosen album (or all of them), after a yes when something is sent. The scores
    become proposals. Returns how many photos were scored, or None when nothing was started."""
    members = page.members()
    chosen = page.current_album()
    albums = {k: v for k, v in members.items() if chosen is None or k == chosen}
    if not albums:
        return None
    engine = win.settings["score_ai"]
    model = score.model_of(engine, win.settings["gemini_model"])
    fresh = {p.path for p in page.mine() if p.status in ("pending", "accepted") and p.new["by"] == model}
    todo = {k: [i for i in v if score.needs(i, model) and str(i.path) not in fresh] for k, v in albums.items()}
    albums = {k: v for k, v in albums.items() if todo[k]}
    n = sum(map(len, todo.values()))
    page.result.setVisible(not n)
    page.result.setText(tr("Every photo here already has its score. Nothing was sent."))
    if not n:
        return 0
    key, yes = "", {}
    if engine != "local":
        key = keys.get(engine)
        if not key:
            QMessageBox.warning(win, tr("Highlights"),
                                tr("Add your {ai} key in Settings first.").format(ai=ai.PROVIDERS[engine]["label"]))
            return None
        yes = {k: score.estimate(todo[k], albums[k], engine, model) for k in albums}
        whole = score.Estimate(engine, model, [p for e in yes.values() for p in e.paths], [],
                               sum(e.compared for e in yes.values()), sum(e.usd for e in yes.values()),
                               sum(e.usd_max for e in yes.values()))
        text = question(win, whole, sum(map(len, albums.values())) - n)
        if not (confirm(text) if confirm else QMessageBox.question(win, tr("Highlights"), text) == QMessageBox.Yes):
            return None
        yes = {k: ai.approve(e) for k, e in yes.items()}
    dlg = QProgressDialog(tr("Scoring your photos…"), tr("Stop"), 0, n, win)
    dlg.setWindowModality(Qt.WindowModal)
    dlg.setMinimumDuration(0)
    dlg.show()
    QApplication.processEvents()
    done, scored, errors, new, trouble = 0, 0, {}, [], None

    def progress(i, _total):
        dlg.setValue(done + i)
        QApplication.processEvents()
    for album, items in albums.items():
        if engine == "local":
            got, bad = score.score_local(todo[album], win.tagger(), progress, dlg.wasCanceled)
        else:
            got, bad = score.score(todo[album], yes[album], key, transport, progress, dlg.wasCanceled)
        done += len(todo[album])
        scored += len(got)
        errors.update(bad)
        values = {p: v for p, v in page.values(items).items() if v["by"] == model}
        values.update(got)
        stopped = dlg.wasCanceled() or len(bad) >= score.GIVE_UP and len(got) + len(bad) < len(todo[album])
        if got:
            order, by = score.by_score(values), model
            if engine == "claude" and len(values) > 1 and not stopped:
                dlg.setLabelText(tr("Comparing the best photos…"))
                QApplication.processEvents()
                try:
                    order, by = score.compare(items, values, yes[album], key, compare), score.SONNET
                except Exception as e:
                    trouble = f"{type(e).__name__}: {e}"
                dlg.setLabelText(tr("Scoring your photos…"))
            values = score.with_places(values, order, by)
            old = {str(i.path): i.score for i in items}
            new += [proposal(p, v, old[p], album) for p, v in values.items() if v != old[p]]
        if stopped:
            break
    dlg.close()
    replaced = {p.path for p in new}
    win.set_proposals([p for p in win.proposals if p.field != P.SCORE or p.path not in replaced] + new)
    said = [ntr("{n} photo scored.", "{n} photos scored.", scored).format(n=scored)]
    if errors:
        said.append(ntr("{n} photo could not be scored: {error}", "{n} photos could not be scored: {error}",
                        len(errors)).format(n=len(errors), error=next(iter(errors.values()))))
    if trouble:
        said.append(tr("The comparison failed, so the top follows the scores: {error}").format(error=trouble))
    page.result.setText("  ".join(said))
    page.result.show()
    return scored


def proposal(path, value, old, album):
    why = "score" if not value["top"] else "score_place" if value["top_by"] == value["by"] else "score_compared"
    return P.Proposal(path, P.SCORE, value, old, why, dict(by=value["by"], top=value["top"], top_by=value["top_by"]),
                      group=album)
