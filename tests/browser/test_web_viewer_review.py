"""Viewer behaviours from the 4.65 bug review: a basemap that cannot load is
tried again only when chosen (and then really), a filter a search record
knows nothing of hides nothing, the legend of a layer drawn as an image
zoomed out, a drawing that is full keeps the unfinished line."""

import json
import os
import subprocess
import sys

import pytest

from publishing.controller import export_local
from publishing.preview_server import PreviewServer
from publishing.provenance import layer_logical_id

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "integration"))
    from publishing_fixtures import protomaps_planet  # pylint: disable=import-outside-toplevel
    from q2vt_fixtures import reset_project  # pylint: disable=import-outside-toplevel
    from test_publishing_pipeline import EXTENT, _parcels, _profile  # pylint: disable=import-outside-toplevel
    base = tmp_path_factory.mktemp("review")
    project = reset_project()
    parcels = _parcels(str(base / "parcels.gpkg"))
    project.addMapLayer(parcels)
    profile = _profile(parcels, base)
    layer = profile.layers[0]
    layer.initially_visible = layer.deep_links = True
    layer.zoomed_out, layer.zoomed_out_below = "image", 13
    profile.interaction.drawing, profile.locale = True, "en"
    profile.basemap.kind, profile.basemap.source = "protomaps", protomaps_planet(str(base / "planet.pmtiles"))
    profile.basemap.flavors, profile.basemap.initial = ["light", "dark"], "light"
    result = export_local(project, profile, EXTENT)
    with PreviewServer(os.path.dirname(result.publication_dir)) as server:
        yield {"url": server.url(f"{profile.slug}/index.html"), "layer": layer_logical_id(parcels.id()),
               "release": result.release.release_dir}


def _run(url, actions, tmp_path):
    path = tmp_path / "actions.json"
    path.write_text(json.dumps(actions))
    run = subprocess.run(["node", "interact.mjs", url, str(path), "1000", "700"],
                         capture_output=True, text=True, cwd=HERE, timeout=300)
    assert run.returncode == 0, run.stderr[-3000:]
    out = json.loads(run.stdout.strip().splitlines()[-1])
    assert not out["pageErrors"], out
    return out["results"]


STATE = """const v = q2vtViewer, s = v.controls.state, wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const lid = "%s";
  const now = () => ({ active: v.basemap.active, warnings: document.querySelectorAll(".q2vt-warning-item").length,
    background: v.map.getStyle().layers.filter((l) => l.type === "background" && !l.id.startsWith("q2vt-bm-"))
      .map((l) => l.layout?.visibility ?? "visible") });
"""


def test_a_basemap_that_cannot_load_is_tried_again_only_when_chosen(site, tmp_path):
    state = STATE % site["layer"]
    flavor = _run(site["url"], [{"eval": state + """
      const real = window.fetch; let blocked = true, asked = 0;
      window.fetch = (url, ...rest) => {
        if (!String(url).includes("dark")) return real(url, ...rest);
        asked++;
        return blocked ? Promise.resolve(new Response("", { status: 404 })) : real(url, ...rest);
      };
      const out = {};
      s.set({ basemap: "dark" }, "basemap"); await wait(500); out.failed = now();
      for (const o of [0.9, 0.8, 0.7]) { s.setIn("opacity", lid, o); await wait(100); }
      out.other = now(); out.asked = asked;
      blocked = false;
      s.set({ basemap: "dark" }, "basemap"); await wait(800); out.again = now();
      return out;"""}], tmp_path)[0]
    assert flavor["failed"]["active"] == "light" and flavor["failed"]["warnings"] == 1
    assert flavor["other"] == flavor["failed"] and flavor["asked"] == 1
    assert flavor["again"]["active"] == "dark"

    # The archive itself cannot be opened when the page loads.
    archives = [os.path.join(folder, name) for folder, _dirs, names in os.walk(site["release"]) for name in names
                if name.endswith(".pmtiles") and "basemap" in os.path.join(folder, name)]
    assert len(archives) == 1
    os.rename(archives[0], archives[0] + ".away")
    try:
        gone = _run(site["url"], [{"eval": state + """
          const out = { start: now() };
          s.setIn("opacity", lid, 0.5); await wait(500); out.other = now();
          return out;"""}], tmp_path)[0]
    finally:
        os.rename(archives[0] + ".away", archives[0])
    assert gone["start"]["active"] == "none" and gone["start"]["background"] == ["visible"]
    assert gone["other"] == gone["start"]


def test_a_filter_on_a_field_the_popup_does_not_show(site, tmp_path):
    found = _run(site["url"], [{"eval": (STATE % site["layer"]) + """
      s.set({ filters: { [lid]: { zone: { values: ["K1"], nulls: false } } } });
      await v.controls.identify.open(lid, "00123/4", v.map.getCenter());
      await wait(600);
      return { popup: !!document.querySelector(".q2vt-popup"),
        notes: [...document.querySelectorAll(".q2vt-popup .q2vt-note")].map((n) => n.textContent) };"""}], tmp_path)[0]
    assert found["popup"] and not any("filter" in note for note in found["notes"]), found


def test_the_legend_of_a_layer_drawn_as_an_image_zoomed_out(site, tmp_path):
    legend = """const l = v.controls.legend;
      return { print: l.printList().querySelectorAll(".q2vt-legend-item").length,
        shown: l.body.querySelectorAll(".q2vt-legend-item").length,
        muted: l.body.querySelectorAll(".q2vt-muted").length };"""
    state = STATE % site["layer"]
    out = [r for r in _run(site["url"], [
        {"eval": state + "v.map.jumpTo({ zoom: 12.4 }); return 1;"}, {"idle": True}, {"eval": state + legend},
        {"eval": state + "v.map.jumpTo({ zoom: 13.6 }); return 1;"}, {"idle": True}, {"eval": state + legend},
    ], tmp_path) if isinstance(r, dict)]
    assert out[0]["print"] == 3 and out[0]["shown"] == 3 and out[0]["muted"] == 0, out
    assert out[1]["shown"] == 3 and out[1]["muted"] == 0, out


def test_a_full_drawing_keeps_the_unfinished_line(site, tmp_path):
    out = _run(site["url"], [{"eval": (STATE % site["layer"]) + """
      const d = v.draw, c = v.map.getCenter();
      for (let i = 0; i < 200; i++) d.add({ kind: "point", coords: [[c.lng + i * 1e-5, c.lat]], color: "#e11d48", text: "" });
      d.start("line");
      d.points = [[c.lng, c.lat], [c.lng + 0.001, c.lat]];
      d.finish();
      const full = { count: d.features.length, points: d.points.length, hint: d.hint.textContent };
      d.features.pop(); d.finish();
      return { full, after: { count: d.features.length, points: d.points.length } };"""}], tmp_path)[0]
    assert out["full"]["count"] == 200 and out["full"]["points"] == 2 and out["full"]["hint"], out
    assert out["after"] == {"count": 200, "points": 0}, out


def test_text_in_braces_is_text_in_the_preview_popups():
    """A QGIS uuid() ("{3f2b…}") is no "key: value" list: it showed blank."""
    root = os.path.dirname(os.path.dirname(HERE))
    for name in ("resources/ml_viewer/viewer.html", "resources/ol_viewer/viewer.js"):
        with open(os.path.join(root, *name.split("/")), encoding="utf-8") as handle:
            text = handle.read()
        start = text.index("function parsePseudoDict")
        code = text[start:text.index("\n}", start) + 2]
        run = subprocess.run(["node", "-e", code + """
          console.log(JSON.stringify([parsePseudoDict("{3f2b8c1e-1111-4a5b-9c9c-0123456789ab}"),
            parsePseudoDict("{a, b:1}"), parsePseudoDict("{a: 1, b: x:y}")]))"""],
                             capture_output=True, text=True, check=True)
        assert json.loads(run.stdout) == [None, None, {"a": "1", "b": "x:y"}], name
