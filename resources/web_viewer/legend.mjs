// Zoom-aware legend of what is switched on: QGIS-rendered swatches of the
// original rules (UI images), layers in tree order. Used on screen and in
// print. Rules not drawn at the current zoom are listed as out of scale.
// Optionally (publisher default + a switch for the visitor) only the
// entries actually drawn in the current view are listed.
import { t } from "./i18n.mjs";
import { el, icon, toggle } from "./icons.mjs";
import { canZoomToLayer, zoomToLayerButton } from "./layer_controls.mjs";
import { hiddenAt } from "./style_control.mjs";

const QUERY_ROLES = new Set(["geometry", "decoration"]);

export class Legend {
  constructor({ map, manifest, state, control, container, releaseBase }) {
    Object.assign(this, { map, manifest, state, control, container, releaseBase });
    this.visibleOnly = manifest.interaction?.legendVisibleOnly === true;
    this.render = this.render.bind(this);
    // In "visible only" mode the map must draw the change first: re-list on idle.
    this.unsubscribe = state.onChange(() => {
      if (this.visibleOnly) { this.dirty = true; this.map.triggerRepaint(); } else this.render();
    });
    this.onZoom = () => { if (!this.visibleOnly) this.render(); };
    // Not while the legend is out of sight (another tab, the panel closed):
    // a query of every feature drawn after each move, for nothing. Listed
    // once it shows again (the observer).
    this.onIdle = () => {
      if (this.visibleOnly && this.dirty && this.shown()) { this.dirty = false; this.render(); }
    };
    if (typeof ResizeObserver !== "undefined") {
      this.observer = new ResizeObserver(() => this.onIdle());
      this.observer.observe(container);
    }
    this.onMove = () => { this.dirty = true; };
    map.on("zoomend", this.onZoom);
    map.on("moveend", this.onMove);
    map.on("idle", this.onIdle);
    this.head = el("div", "q2vt-pane-head");
    const row = el("div", "q2vt-row q2vt-row-labels");
    const { wrap, input } = toggle(t("legend.visibleOnly"), (checked) => { this.visibleOnly = checked; this.render(); });
    input.checked = this.visibleOnly;
    const name = el("span", "q2vt-name");
    name.append(icon("eye", 18), el("span", "q2vt-title", t("legend.visibleOnly")));
    row.append(wrap, name);
    this.head.append(row);
    this.body = el("div");
    container.append(this.head, this.body);
    this.render();
  }

  shown() {
    return this.container.isConnected && !this.container.closest("[hidden]");
  }

  // {layers: Set, rules: Set} drawn in the current view (rendered features).
  drawn(state) {
    const layers = new Set();
    const rules = new Set();
    const styleIds = [];
    for (const [styleId, component] of this.control.owner) {
      if (!QUERY_ROLES.has(component.role) || !this.map.getLayer(styleId)) continue;
      if (this.map.getLayoutProperty(styleId, "visibility") === "none" || hiddenAt(this.map, styleId)) continue;
      styleIds.push(styleId);
    }
    if (styleIds.length) {
      for (const feature of this.map.queryRenderedFeatures({ layers: styleIds, validate: false })) {
        const component = this.control.owner.get(feature.layer.id);
        if (!component) continue;
        layers.add(component.layerId);
        for (const rule of component.ruleIds || []) rules.add(rule);
      }
    }
    // Raster layers: drawn when switched on and inside their area and zooms.
    const bounds = this.map.getBounds();
    const zoom = this.map.getZoom();
    const rasters = [...(this.manifest.sources || []).filter((s) => s.role === "raster"),
                     ...(this.manifest.liveRasters || [])];  // (live ones: from their own server)
    for (const source of rasters) {
      if (!source.layerId || !this.control.layerEnabled(source.layerId, state)) continue;
      const [w, s, e, n] = source.bounds || [-180, -90, 180, 90];
      const overlaps = !(e < bounds.getWest() || w > bounds.getEast() || n < bounds.getSouth() || s > bounds.getNorth());
      const layer = this.control.layers.get(source.layerId);
      if (overlaps && zoom >= (layer?.minZoom ?? 0) && zoom < (layer?.maxZoom ?? 99)) {
        const image = layer?.geometry !== "raster" && this.manifest.components.some((c) => c.layerId === source.layerId && c.role === "image");
        if (image && !this.control.imageAt(source.layerId, zoom)) continue;  // its features are drawn here
        layers.add(source.layerId);
        // A vector layer drawn as an image zoomed out: any of its rules may be in it.
        if (image) for (const rule of this.manifest.rules) if (rule.layerId === source.layerId) rules.add(rule.id);
      }
    }
    return { layers, rules };
  }

  render() {
    const state = this.state.value;
    const drawn = this.visibleOnly ? this.drawn(state) : null;
    const { node, shown } = this.list(state, drawn, false);
    this.body.replaceChildren(node);
    if (!shown) this.body.append(el("p", "q2vt-empty", t(this.visibleOnly ? "legend.noneVisible" : "legend.empty")));
  }

  // The legend of what the map draws now (print: the printed area).
  printList() {
    const state = this.state.value;
    return this.list(state, this.drawn(state), true).node;
  }

  list(state, drawn, print) {
    const zoom = this.map.getZoom();
    const node = el("div", print ? "q2vt-legend q2vt-legend-print" : "q2vt-legend");
    let shown = 0;
    const layers = [...this.manifest.layers].sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
    // Without the Layers tab the legend switches layers on and off (an
    // orthophoto or other background, ...): a layer switched off stays
    // listed - one row - so it can be switched on again.
    const switches = !print && this.manifest.interaction?.layersPanel === false;
    // (Its groups too: no group switches here, so on also switches on the
    // groups that are off.)
    const offGroups = (layer) => {
      const ids = [];
      for (let id = layer.groupId; id; id = this.control.groups.get(id)?.parentId || null) {
        if (state.groups[id] === false) ids.push(id);
      }
      return ids;
    };
    const layerSwitch = (layer) => {
      const { wrap, input } = toggle(layer.title, (checked) => {
        const now = this.state.value;
        const groups = { ...now.groups };
        if (checked) for (const id of offGroups(layer)) groups[id] = true;
        this.state.set({ layers: { ...now.layers, [layer.id]: checked }, groups }, "layers");
      });
      input.checked = state.layers[layer.id] !== false && !offGroups(layer).length;
      wrap.classList.add("q2vt-legend-switch");
      return wrap;
    };
    // Its zoom-to-layer button too (the Layers tab has it otherwise).
    const zoomTo = (layer) => {
      if (!switches || !canZoomToLayer(this.manifest, layer)) return [];
      const zoom = zoomToLayerButton(this.map, layer);
      zoom.classList.add("q2vt-legend-zoom");
      return [zoom];
    };
    for (const layer of layers) {
      if (layer.legend === false) continue;
      const canSwitch = switches && layer.toggleable !== false;
      if (!this.control.layerEnabled(layer.id, state)) {
        // (Off by its opacity only: not here.)
        if (!canSwitch || (state.layers[layer.id] !== false && !offGroups(layer).length)) continue;
        const block = el("section", "q2vt-legend-layer q2vt-legend-single q2vt-legend-off");
        const list = el("ul", "q2vt-legend-items");
        const item = el("li", "q2vt-legend-item");
        item.append(layerSwitch(layer), el("span", "", layer.title), ...zoomTo(layer));
        list.append(item);
        block.append(list);
        node.append(block);
        shown++;
        continue;
      }
      if (drawn && !drawn.layers.has(layer.id)) continue;
      let rules = this.manifest.rules.filter((r) => r.layerId === layer.id && this.control.ruleEnabled(r.id, state));
      if (drawn && rules.length) rules = rules.filter((r) => drawn.rules.has(r.id));
      const items = (rules.length ? rules : [{ title: layer.title, swatch: layer.swatch, componentIds: layer.componentIds }])
        .filter((rule) => rule.swatch || !rules.length);
      if (print && !items.length) continue;
      // One symbol: one row with the layer's name (no heading repeating it).
      const single = items.length === 1;
      const block = el("section", single ? "q2vt-legend-layer q2vt-legend-single" : "q2vt-legend-layer");
      if (!single) {
        const heading = el("h3", canSwitch ? "q2vt-legend-heading" : "");
        if (canSwitch) heading.append(layerSwitch(layer));
        heading.append(el("span", "", layer.title), ...(print ? [] : zoomTo(layer)));
        if (!canSwitch && heading.childElementCount > 1) heading.className = "q2vt-legend-heading";
        block.append(heading);
      }
      const list = el("ul", "q2vt-legend-items");
      for (const rule of items) {
        const item = el("li", "q2vt-legend-item");
        if (single && canSwitch) item.append(layerSwitch(layer));
        if (rule.swatch) {
          const img = document.createElement("img");
          img.alt = "";
          img.src = new URL(rule.swatch, this.releaseBase).href;
          item.append(img);
        } else if (layer.geometry === "raster") {
          item.append(icon("image", 22));
        } else {
          item.append(el("span", "q2vt-legend-blank"));  // labels only: aligned with the others
        }
        item.append(el("span", "", single ? layer.title : rule.title), ...(single ? zoomTo(layer) : []));
        if (!print && !(rule.id ? this.control.ruleAvailableAt(rule, zoom) : this.control.availableAt(rule.componentIds, zoom))) {
          item.classList.add("q2vt-muted");
          item.title = t("app.outOfScale");
        }
        list.append(item);
      }
      block.append(list);
      // A live WMS layer: the server's own legend image.
      if (typeof layer.legendUrl === "string" && layer.legendUrl.startsWith("https://")) {
        const img = document.createElement("img");
        img.className = "q2vt-legend-wms";
        img.alt = "";
        img.loading = "lazy";
        img.referrerPolicy = "strict-origin-when-cross-origin";
        img.addEventListener("error", () => img.remove());
        img.src = layer.legendUrl;
        block.append(img);
      }
      node.append(block);
      shown++;
    }
    return { node, shown };
  }

  destroy() {
    this.unsubscribe();
    if (this.observer) this.observer.disconnect();
    this.map.off("zoomend", this.onZoom);
    this.map.off("moveend", this.onMove);
    this.map.off("idle", this.onIdle);
  }
}
