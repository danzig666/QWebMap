"""Local export without versions (the default): the site goes straight into
<folder>/<slug>/, the next export replaces it (removing only files the
previous export wrote), and "keep versions" still builds releases/<id>/."""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_publishing_pipeline import EXTENT, _parcels, _profile  # noqa: E402  pylint: disable=wrong-import-position


def test_local_export_is_one_site_replaced_each_time(tmp_path):
    from publishing.controller import FLAT_STATE, export_local
    from q2vt_fixtures import reset_project
    project = reset_project()
    parcels = _parcels(str(tmp_path / "parcels.gpkg"))
    project.addMapLayer(parcels)
    profile = _profile(parcels, tmp_path)
    assert not profile.output.local_versions  # the default
    first = export_local(project, profile, EXTENT)
    folder = first.publication_dir
    assert first.release.release_dir == folder and first.entry_path == os.path.join(folder, "index.html")
    assert not os.path.exists(os.path.join(folder, "releases"))
    assert not [n for n in os.listdir(folder) if n.startswith("bootstrap.")]
    manifest = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
    assert manifest["releaseId"] == first.release.release_id
    listed = json.load(open(os.path.join(folder, FLAT_STATE), encoding="utf-8"))["files"]
    assert "index.html" in listed and "data/map.pmtiles" in listed
    # A file of the previous export that the next one does not write is
    # removed; the user's own file stays.
    stale = os.path.join(folder, "assets", "old-export-file.js")
    open(stale, "w", encoding="utf-8").write("x")
    state = json.load(open(os.path.join(folder, FLAT_STATE), encoding="utf-8"))
    state["files"].append("assets/old-export-file.js")
    json.dump(state, open(os.path.join(folder, FLAT_STATE), "w", encoding="utf-8"))
    mine = os.path.join(folder, "notes.txt")
    open(mine, "w", encoding="utf-8").write("mine")
    second = export_local(project, profile, EXTENT)
    assert second.release.release_id != first.release.release_id
    assert not os.path.exists(stale) and os.path.exists(mine)
    manifest = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
    assert manifest["releaseId"] == second.release.release_id


def test_keep_versions_builds_releases(tmp_path):
    from publishing.controller import export_local
    from q2vt_fixtures import reset_project
    project = reset_project()
    parcels = _parcels(str(tmp_path / "parcels.gpkg"))
    project.addMapLayer(parcels)
    profile = _profile(parcels, tmp_path)
    profile.output.local_versions = True
    result = export_local(project, profile, EXTENT)
    assert os.path.isdir(os.path.join(result.publication_dir, "releases", result.release.release_id))
    assert os.path.exists(os.path.join(result.publication_dir, "current.json"))


def test_mbtiles_and_zip_are_one_file_each_next_to_the_site(tmp_path):
    """"MBTiles only" writes an MBTiles (and the site, for the preview); each
    export replaces the MBTiles and the ZIP instead of adding new ones."""
    from publishing.controller import export_local
    from q2vt_fixtures import reset_project
    project = reset_project()
    parcels = _parcels(str(tmp_path / "parcels.gpkg"))
    project.addMapLayer(parcels)
    profile = _profile(parcels, tmp_path)
    profile.output.archive, profile.output.zip = "mbtiles", True
    profile.description = "Data source:\nCity survey 2024"  # no "C:\\n" path in manifest.json
    first = export_local(project, profile, EXTENT)
    base = os.path.dirname(first.publication_dir)
    assert first.mbtiles_copy == os.path.join(base, "arlo-teszt.mbtiles") and os.path.isfile(first.mbtiles_copy)
    assert first.zip_path == os.path.join(base, "arlo-teszt.zip") and os.path.isfile(first.zip_path)
    profile.output.archive = "both"
    export_local(project, profile, EXTENT)
    assert sorted(n for n in os.listdir(base) if n.endswith((".mbtiles", ".zip"))) == \
        ["arlo-teszt.mbtiles", "arlo-teszt.zip"]


def test_a_running_export_of_the_folder_stops_the_next_at_plan(tmp_path, monkeypatch):
    """The folder is locked from PLAN: a second export fails before tiling;
    a lock left by a QGIS that has ended does not block."""
    import platform
    import subprocess
    from publishing import controller
    from publishing.errors import PublishingError
    from q2vt_fixtures import reset_project
    project = reset_project()
    parcels = _parcels(str(tmp_path / "parcels.gpkg"))
    project.addMapLayer(parcels)
    profile = _profile(parcels, tmp_path)
    folder, _ = controller.publication_dirs(profile)
    os.makedirs(folder)
    lock = os.path.join(folder, ".q2vt-lock")
    with open(lock, "w", encoding="utf-8") as handle:
        handle.write(f"{os.getppid()} 0 {platform.node()}")  # a live process
    tiled = []
    monkeypatch.setattr(controller, "_plan_rasters", lambda *a: tiled.append(1) or [])
    try:
        controller.export_local(project, profile, EXTENT)
        raise AssertionError("not locked")
    except PublishingError as error:
        assert error.code == "Q2VT_PUB_DESTINATION" and lock in error.detail
    assert not tiled and os.path.exists(lock)
    monkeypatch.undo()
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    with open(lock, "w", encoding="utf-8") as handle:
        handle.write(f"{ended.pid} 0 {platform.node()}")  # QGIS closed during an export
    result = controller.export_local(project, profile, EXTENT)
    assert os.path.isfile(result.entry_path) and not os.path.exists(lock)


def test_a_site_move_that_fails_part_way_is_repaired_by_the_next_export(tmp_path, monkeypatch):
    """Unversioned output: the files are listed before they are moved, the
    release left behind (without its release.json) is removed by recover()."""
    from publishing import controller
    from publishing.models import PublicationProfile
    from publishing.web_builder import build_release, recover
    from publishing_fixtures import fixture_bundle
    bundle = fixture_bundle(str(tmp_path / "export"))
    profile = PublicationProfile(title="Teszt", slug="teszt")
    pub = str(tmp_path / "web" / "teszt")
    first = build_release(bundle, profile, pub, activate=False, stable_entry=False)
    controller.flatten_release(first, pub)
    old = set(controller._flat_state(os.path.join(pub, controller.FLAT_STATE)))  # pylint: disable=protected-access
    second = build_release(bundle, profile, pub, activate=False, stable_entry=False)
    moves = []
    real = controller._replace  # pylint: disable=protected-access

    def failing(source, target):
        moves.append(source)
        if len(moves) == 3:
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(controller, "_replace", failing)
    with pytest.raises(PermissionError):
        controller.flatten_release(second, pub)
    assert os.path.basename(moves[0]) == "release.json"
    listed = controller._flat_state(os.path.join(pub, controller.FLAT_STATE))  # pylint: disable=protected-access
    assert old <= listed and "index.html" in listed
    assert recover(pub) == [f"releases/{second.release_id}"]
    monkeypatch.undo()
    third = build_release(bundle, profile, pub, activate=False, stable_entry=False)
    controller.flatten_release(third, pub)
    assert not os.path.exists(os.path.join(pub, "releases"))
    assert json.load(open(os.path.join(pub, "manifest.json"), encoding="utf-8"))["releaseId"] == third.release_id


def test_a_release_whose_first_move_failed_is_removed_by_the_next_export(tmp_path, monkeypatch):
    """The move of release.json fails: the release keeps it (recover() keeps
    it as finished); the next export removes it by the state file's id."""
    from publishing import controller
    from publishing.models import PublicationProfile
    from publishing.web_builder import build_release, recover
    from publishing_fixtures import fixture_bundle
    bundle = fixture_bundle(str(tmp_path / "export"))
    profile = PublicationProfile(title="Teszt", slug="teszt")
    pub = str(tmp_path / "web" / "teszt")
    first = build_release(bundle, profile, pub, activate=False, stable_entry=False)

    def failing(source, target):
        raise PermissionError("in use")

    monkeypatch.setattr(controller, "_replace", failing)
    with pytest.raises(PermissionError):
        controller.flatten_release(first, pub)
    monkeypatch.undo()
    assert recover(pub) == [] and os.path.isdir(first.release_dir)
    second = build_release(bundle, profile, pub, activate=False, stable_entry=False)
    controller.flatten_release(second, pub)
    assert not os.path.exists(os.path.join(pub, "releases"))


def test_a_file_in_use_is_replaced_when_it_is_free_again(tmp_path, monkeypatch):
    from publishing import controller
    calls = []
    real = os.replace

    def busy(source, target):
        calls.append(source)
        if len(calls) < 3:
            raise PermissionError("in use")
        real(source, target)

    (tmp_path / "a").write_text("x")
    monkeypatch.setattr(controller.os, "replace", busy)
    controller._replace(str(tmp_path / "a"), str(tmp_path / "b"), waits=(0, 0, 0))  # pylint: disable=protected-access
    monkeypatch.undo()
    assert len(calls) == 3 and (tmp_path / "b").read_text() == "x"


def test_a_local_path_in_the_description_stops_the_export_at_plan(tmp_path):
    from publishing.controller import export_local
    from publishing.errors import PublishingError
    from q2vt_fixtures import reset_project
    project = reset_project()
    parcels = _parcels(str(tmp_path / "parcels.gpkg"))
    project.addMapLayer(parcels)
    profile = _profile(parcels, tmp_path)
    profile.description = "Source: D:/GIS/plan.qgz"
    with pytest.raises(PublishingError) as error:
        export_local(project, profile, EXTENT)
    assert error.value.code == "Q2VT_PUB_SECRET_LEAK" and "Description" in error.value.message
    assert not os.path.exists(os.path.join(profile.output.local_directory, "arlo-teszt"))


def test_a_long_output_path_is_reported_at_plan_on_windows(tmp_path):
    """Windows' 260-character paths: said before the export, not as a
    traceback after it."""
    from publishing.controller import long_path_warning
    long = os.path.join(str(tmp_path), "OneDrive - Municipality", "Documents" * 8, "web_maps", "arlo-teszt")
    assert "260-character" in long_path_warning(long, windows=True)
    assert long_path_warning(long, windows=False) == ""
    assert long_path_warning(os.path.join("C:\\", "web", "arlo"), windows=True) == ""


def _flat_export(tmp_path, number, extra):
    """One unversioned export of the fixture site into <tmp>/web/teszt with
    ``extra`` release paths (a small file each); returns its warnings."""
    from publishing import controller
    from publishing.models import PublicationProfile
    from publishing.web_builder import build_release
    from publishing_fixtures import fixture_bundle
    source = tmp_path / f"payload{number}.txt"
    source.write_text(f"exported {number}")
    bundle = fixture_bundle(str(tmp_path / f"export{number}"))
    pub = str(tmp_path / "web" / "teszt")
    release = build_release(bundle, PublicationProfile(title="Teszt", slug="teszt"), pub, activate=False,
                            stable_entry=False, extra_files={rel: str(source) for rel in extra})
    return controller.flatten_release(release, pub)


@pytest.mark.parametrize("fail_at", [1, 2, 3])
def test_a_file_qwebmap_never_wrote_survives_a_failed_move_and_a_changed_retry(tmp_path, monkeypatch, fail_at):
    """Audit: the state file listed every planned path before the moves, so
    after a move that failed, a retry without that path deleted the user's
    own file of the same name (never overwritten by QWebMap)."""
    from publishing import controller
    _flat_export(tmp_path, 1, ["previous.json"])
    pub = tmp_path / "web" / "teszt"
    mine = pub / "zz-other.json"   # moved after release.json, manifest, assets...
    mine.write_text("mine")
    moves = []
    real = controller._replace  # pylint: disable=protected-access

    def failing(source, target):
        moves.append(source)
        if len(moves) == fail_at:
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(controller, "_replace", failing)
    with pytest.raises(PermissionError):
        _flat_export(tmp_path, 2, ["zz-other.json", "previous.json"])
    monkeypatch.undo()
    assert mine.read_text() == "mine"
    _flat_export(tmp_path, 3, ["next.json"])
    assert mine.read_text() == "mine"
    assert not (pub / "previous.json").exists() and (pub / "next.json").read_text() == "exported 3"
    assert not (pub / "releases").exists()


def test_a_user_file_replaced_by_an_export_is_reported(tmp_path):
    pub = tmp_path / "web" / "teszt"
    pub.mkdir(parents=True)
    (pub / "other.json").write_text("mine")
    warnings = _flat_export(tmp_path, 1, ["other.json"])
    assert (pub / "other.json").read_text() == "exported 1"
    assert any("other.json" in w and "had not written" in w for w in warnings), warnings
    _flat_export(tmp_path, 2, [])   # QWebMap's now: removed with the export that no longer has it
    assert not (pub / "other.json").exists()


def test_a_file_that_could_not_be_deleted_is_deleted_by_the_next_export(tmp_path, monkeypatch):
    """Audit: a removal that failed (file in use) was forgotten: the state
    file listed only the new release, so the withdrawn file stayed for good."""
    from publishing import controller
    pub = tmp_path / "web" / "teszt"
    _flat_export(tmp_path, 1, ["search/old.json"])
    old = pub / "search" / "old.json"
    real = os.remove
    tried = []

    def locked(path, *args, **kwargs):
        if os.path.abspath(str(path)) == str(old):
            tried.append(path)
            raise PermissionError("in use")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(controller.os, "remove", locked)
    warnings = _flat_export(tmp_path, 2, [])
    assert tried and old.exists()
    assert any("search/old.json" in w and "could not be deleted" in w for w in warnings), warnings
    warnings = _flat_export(tmp_path, 3, [])   # still locked: still listed, said again
    assert len(tried) == 2 and any("search/old.json" in w for w in warnings)
    monkeypatch.undo()
    assert _flat_export(tmp_path, 4, []) == []
    assert not old.exists() and not (pub / "search").exists()
    state = json.load(open(pub / controller.FLAT_STATE, encoding="utf-8"))
    assert "search/old.json" not in json.dumps(state)


def test_a_pending_deletion_replaced_by_a_person_is_kept(tmp_path, monkeypatch):
    """A file left by a failed removal that someone has since replaced (other
    size or time) is not QWebMap's any more: kept, and not listed again."""
    from publishing import controller
    pub = tmp_path / "web" / "teszt"
    _flat_export(tmp_path, 1, ["old.json"])
    old = pub / "old.json"
    real = os.remove
    monkeypatch.setattr(controller.os, "remove", lambda path, *a, **k: (_ for _ in ()).throw(
        PermissionError("in use")) if os.path.abspath(str(path)) == str(old) else real(path, *a, **k))
    _flat_export(tmp_path, 2, [])
    monkeypatch.undo()
    old.write_text("a person's new content")
    warnings = _flat_export(tmp_path, 3, [])
    assert old.read_text() == "a person's new content"
    assert any("old.json" in w and "changed" in w for w in warnings), warnings
    _flat_export(tmp_path, 4, [])
    assert old.exists()


def test_a_file_already_gone_is_not_a_failure(tmp_path):
    pub = tmp_path / "web" / "teszt"
    _flat_export(tmp_path, 1, ["old.json"])
    (pub / "old.json").unlink()
    assert _flat_export(tmp_path, 2, []) == []


def test_a_failed_site_move_leaves_the_zip_and_mbtiles_of_the_previous_export(tmp_path, monkeypatch):
    """Audit: the ZIP (and the MBTiles copy) were written before the site was
    moved into the folder: after a failed move the ZIP held the new release
    and the folder the old one."""
    import hashlib
    import zipfile
    from publishing import controller
    from q2vt_fixtures import reset_project
    project = reset_project()
    parcels = _parcels(str(tmp_path / "parcels.gpkg"))
    project.addMapLayer(parcels)
    profile = _profile(parcels, tmp_path)
    profile.output.archive, profile.output.zip = "both", True
    first = controller.export_local(project, profile, EXTENT)

    def released(zip_path):
        with zipfile.ZipFile(zip_path) as archive:
            return json.loads(archive.read("manifest.json"))["releaseId"]

    def site_release():
        return json.load(open(os.path.join(first.publication_dir, "manifest.json"), encoding="utf-8"))["releaseId"]

    def digest(path):
        return hashlib.sha256(open(path, "rb").read()).hexdigest()

    assert released(first.zip_path) == site_release() == first.release.release_id
    mbtiles = digest(first.mbtiles_copy)
    profile.title = "Teszt (új)"
    parcels.startEditing()
    feature = next(parcels.getFeatures())
    parcels.changeAttributeValue(feature.id(), parcels.fields().indexOf("hrsz"), "EDITED-9")
    assert parcels.commitChanges()

    def failing(source, target):
        raise PermissionError("in use")

    monkeypatch.setattr(controller, "_replace", failing)
    with pytest.raises(PermissionError):
        controller.export_local(project, profile, EXTENT)
    monkeypatch.undo()
    assert released(first.zip_path) == site_release() == first.release.release_id
    assert digest(first.mbtiles_copy) == mbtiles
    base = os.path.dirname(first.publication_dir)
    assert sorted(n for n in os.listdir(base) if n.startswith("arlo-teszt.")) == \
        ["arlo-teszt.mbtiles", "arlo-teszt.zip"]
    third = controller.export_local(project, profile, EXTENT)
    assert released(third.zip_path) == site_release() == third.release.release_id != first.release.release_id
    assert digest(third.mbtiles_copy) != mbtiles
