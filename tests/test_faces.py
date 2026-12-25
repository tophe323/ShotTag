"""Faces: the model scores at least 99% on the LFW verification pairs, on this computer's GPU,
at the threshold the app uses. Naming one face finds the same person in other photos.
No network connection is opened while faces are read."""
import shutil, socket
import numpy as np
import pytest
from helpers import lfw
from helpers.gpu import NEED_GPU
from helpers.media import exiftool_json, exiv2_values, tree_hashes
from shottag import faces as F, people, scan, writer, journal
from shottag.exif import ExifTool


@pytest.fixture(scope="module")
def model():
    return F.FaceModel(require_gpu=NEED_GPU)


@pytest.fixture
def no_network(monkeypatch):
    calls = []

    def refuse(self, *a, **k):
        calls.append(a)
        raise OSError("network blocked by the test")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: refuse(None, *a))
    return calls


def central_embedding(model, path):
    img = F.load_image(path)
    dets, embs = model.faces_in(img)
    if not dets:
        return None
    c = np.array(img.size) / 2
    j = min(range(len(dets)), key=lambda j: np.linalg.norm((dets[j][0][:2] + dets[j][0][2:]) / 2 - c))
    return embs[j]


def test_runs_on_the_gpu(model):
    assert model.gpu
    assert model.det.get_providers()[0] == "CUDAExecutionProvider"
    assert model.rec.get_providers()[0] == "CUDAExecutionProvider"


def test_lfw_verification_at_least_99_percent_on_gpu(model, no_network):
    pairs = lfw.pairs()
    assert len(pairs) == 6000 and sum(s for _, _, s in pairs) == 3000
    cache = {}

    def emb(p):
        if p not in cache:
            cache[p] = central_embedding(model, p)
        return cache[p]
    right = 0
    for a, b, same in pairs:
        x, y = emb(a), emb(b)
        sim = -1.0 if x is None or y is None else float(x @ y)
        right += (sim >= F.MATCH) == same
    acc = right / len(pairs)
    print(f"LFW accuracy at threshold {F.MATCH}: {acc:.4f} ({right}/6000)")
    assert acc >= 0.99
    assert not no_network


def lfw_library(tmp_path, persons, per_person, distractors):
    lib = tmp_path / "lib"
    for i, name in enumerate(persons):
        for n in range(1, per_person + 1):
            dst = lib / f"200{i}-0{i + 1} Trip" / f"{name}_{n}.jpg"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(lfw.image(name, n), dst)
    others = [p for p in lfw.people_with(1) if p not in persons][::97][:distractors]
    for name in others:
        dst = lib / "Divers" / f"{name}_1.jpg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(lfw.image(name, 1), dst)
    return lib


def test_name_once_and_find_everywhere(model, tmp_path, no_network):
    persons = ["Colin_Powell", "Tony_Blair", "Hugo_Chavez"]
    lib = lfw_library(tmp_path, persons, 10, 40)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
    idx = people.FaceIndex()
    assert idx.index(items, model) >= 70
    meta, embs = idx.all()
    # name the central face of the first Colin Powell photo
    first = [m for m in meta if m["path"].endswith("Colin_Powell_1.jpg")]
    target = min(first, key=lambda m: abs(m["x"] - 0.5) + abs(m["y"] - 0.5))
    idx.name([target["id"]], "Colin Powell")
    props = people.propose(idx, items)
    found = {p.path for p in props if p.person == "Colin Powell"}
    powell = {str(i.path) for i in items if "Colin_Powell" in i.path.name} - {target["path"]}
    wrong = {f for f in found if "Colin_Powell" not in f}
    print(f"found {len(found & powell)}/{len(powell)}, wrong {len(wrong)}")
    assert len(found & powell) >= 8
    assert not wrong
    assert not no_network
    # accept and write: the region and the name read back through ExifTool and Exiv2
    for p in props:
        p.status = "accepted"
    before = tree_hashes(lib)
    with ExifTool() as et:
        plans = writer.plan(props, {str(i.path): i for i in items}, writer.SIDECAR)
        writer.apply(plans, journal.Journal(), et, size_of=lambda path: (250, 250))
    after = tree_hashes(lib)
    assert all(after[k] == v for k, v in before.items())
    for p in props:
        car = p.path + ".xmp"
        m = exiftool_json(car, "RegionInfo", "PersonInImage")
        assert [r["Name"] for r in m["RegionInfo"]["RegionList"]] == ["Colin Powell"]
        assert m["PersonInImage"] in ("Colin Powell", ["Colin Powell"])
        assert exiv2_values(car)["regions"] == ["Colin Powell"]


def test_unknown_groups_gather_the_same_person(model, tmp_path):
    lib = lfw_library(tmp_path, ["Gerhard_Schroeder", "Ariel_Sharon"], 8, 10)
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
    idx = people.FaceIndex()
    idx.index(items, model)
    groups = idx.unknown_groups()
    top = groups[:2]
    for g in top:
        names = {m["path"].split("\\")[-1].rsplit("_", 1)[0] for m in g}
        assert len(g) >= 6 and len(names) == 1, names


def test_names_already_in_the_file_are_kept(model, tmp_path):
    """A face named by another program (an MWG region) counts as named."""
    lib = tmp_path / "lib"
    dst = lib / "a" / "x.jpg"
    dst.parent.mkdir(parents=True)
    shutil.copyfile(lfw.image("Tony_Blair", 1), dst)
    from helpers.media import EXIFTOOL, run
    run([EXIFTOOL, "-overwrite_original", "-XMP-mwg-rs:RegionInfo={AppliedToDimensions={W=250,H=250,Unit=pixel},"
         "RegionList=[{Area={X=0.5,Y=0.47,W=0.3,H=0.4,Unit=normalized},Name=Tony Blair,Type=Face}]}", dst])
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
    idx = people.FaceIndex()
    idx.index(items, model)
    assert idx.names() == ["Tony Blair"]


def test_interface_name_a_group_then_review_by_person(model, tmp_path, qapp_instance, no_network):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from shottag.ui import MainWindow
    from shottag import i18n
    lib = lfw_library(tmp_path, ["Jean_Chretien", "John_Ashcroft"], 8, 10)
    w = MainWindow()
    w.lang_box.setCurrentIndex(0)
    w._face_model = model
    w.show()
    w.load_folder(lib, show_progress=False)
    w.go(1)                                  # Next: the dates (reading stays on step 1)
    page = w.pages[2]
    page.find_faces()
    assert page.unknown.count() >= 2
    page.unknown.setCurrentRow(0)
    ids = page.unknown.currentItem().data(Qt.UserRole)
    named_path = w.face_index().all()[0][[m["id"] for m in w.face_index().all()[0]].index(ids[0])]["path"]
    person = named_path.split("\\")[-1].rsplit("_", 1)[0]
    page.name_edit.setFocus()
    QTest.keyClicks(page.name_edit, "Someone")
    QTest.keyClick(page.name_edit, Qt.Key_Return)
    assert "Someone" in w.face_index().names()
    groups = [page.groups.item(i).data(Qt.UserRole) for i in range(page.groups.count())]
    assert groups == ["Someone"] or not groups     # all faces of the group are named: may leave none to propose
    # name one single face of the other person: the rest of that person becomes proposals
    meta, _ = w.face_index().all()
    other = [m for m in meta if not m["name"]]
    w.face_index().name([other[0]["id"]], "Other")
    w.update_people()
    assert all(p.person in ("Someone", "Other") for p in w.proposals if p.field == "regions")
    w.close()
    i18n.set_language("en")


def test_regions_on_a_rotated_photo_describe_the_stored_pixels(model, tmp_path):
    """MWG regions do not depend on the Orientation tag. A face on the left of an upright photo
    stored turned a quarter (Orientation 6) must land at x=0.5, y=0.75 of the stored pixels."""
    from PIL import Image
    lib = tmp_path / "lib"
    (lib / "a").mkdir(parents=True)
    face = Image.open(lfw.image("Tony_Blair", 2)).convert("RGB")
    upright = Image.new("RGB", (500, 250), (90, 90, 90))
    upright.paste(face, (0, 0))                            # face centre near x=0.25, y=0.5
    upright.save(lib / "a" / "upright.jpg", quality=92)
    stored = upright.rotate(90, expand=True)               # turned left: shown right by Orientation 6
    ex = Image.Exif()
    ex[0x0112] = 6
    stored.save(lib / "a" / "turned.jpg", quality=92, exif=ex.tobytes())
    with ExifTool() as et:
        items = scan.scan(lib, et=et)
    idx = people.FaceIndex()
    idx.index(items, model)
    meta, _ = idx.all()
    up = [m for m in meta if m["path"].endswith("upright.jpg")][0]
    assert abs(up["x"] - 0.25) < 0.05 and abs(up["y"] - 0.5) < 0.08
    idx.name([up["id"]], "Tony Blair")
    props = [p for p in people.propose(idx, items) if p.path.endswith("turned.jpg")]
    assert len(props) == 1
    props[0].status = "accepted"
    by = {str(i.path): i for i in items}
    with ExifTool() as et:
        writer.apply(writer.plan(props, by, writer.SIDECAR), journal.Journal(), et,
                     size_of=lambda p: (by[str(p)].width, by[str(p)].height))
    r = exiftool_json(props[0].path + ".xmp", "RegionInfo")["RegionInfo"]
    area = r["RegionList"][0]["Area"]
    assert (r["AppliedToDimensions"]["W"], r["AppliedToDimensions"]["H"]) == (250, 500)
    assert abs(area["X"] - 0.5) < 0.08 and abs(area["Y"] - 0.75) < 0.05, area
