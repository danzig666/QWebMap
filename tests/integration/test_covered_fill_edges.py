"""A fill whose edges a solid outline covers is drawn without MapLibre's
smoothed-edge pass (fill-antialias false): fewer draw calls. Only where the
outline really covers the edge."""

import copy

import pytest


@pytest.fixture
def covered(plugin):
    from q2vt_plugin.src.core.maplibre_converter import covered_fill_edges  # pylint: disable=import-error
    return covered_fill_edges


def _pair(**line_paint):
    fill = {"id": "f", "type": "fill", "source": "t", "source-layer": "a", "filter": ["==", "k", 1],
            "minzoom": 5, "maxzoom": 12, "paint": {"fill-color": "#ff0000"}}
    line = {"id": "l", "type": "line", "source": "t", "source-layer": "a", "filter": ["==", "k", 1],
            "minzoom": 5, "maxzoom": 12, "paint": {"line-color": "#000000", "line-width": 0.98, **line_paint}}
    return [fill, line]


def test_an_opaque_outline_covers_the_fill_edge(covered):
    layers = _pair()
    assert covered(layers) == 1 and layers[0]["paint"]["fill-antialias"] is False
    layers = _pair(**{"line-color": "rgba(0, 0, 0, 1.0)"})
    assert covered(layers) == 1


@pytest.mark.parametrize("change", [
    {"line-width": 0.5}, {"line-color": "rgba(0, 0, 0, 0.5)"}, {"line-opacity": 0.8}, {"line-layer-opacity": 0.8},
    {"line-dasharray": [2, 2]}, {"line-offset": 1}, {"line-width": ["interpolate", ["linear"], ["zoom"], 5, 1, 12, 3]},
    {"line-color": ["get", "c"]}, {"line-blur": 1}])
def test_an_outline_that_does_not_cover_it_keeps_the_smoothing(covered, change):
    layers = _pair(**change)
    assert covered(layers) == 0 and "fill-antialias" not in layers[0]["paint"]


def test_other_features_zooms_or_tile_layers_keep_the_smoothing(covered):
    for key, value in (("filter", ["==", "k", 2]), ("minzoom", 6), ("source-layer", "b")):
        layers = _pair()
        layers[1][key] = value
        assert covered(copy.deepcopy(layers)) == 0, key
    layers = _pair()
    layers[0]["paint"]["fill-outline-color"] = "#00ff00"  # (drawn by the smoothing pass)
    assert covered(layers) == 0
    # A fill of the same tile layer between them: the outline is not the next layer.
    layers = _pair()
    layers.insert(1, dict(copy.deepcopy(layers[0]), id="f2"))
    assert covered(layers) == 1 and "fill-antialias" not in layers[0]["paint"]
