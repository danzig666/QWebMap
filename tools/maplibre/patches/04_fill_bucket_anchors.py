"""Fill buckets of style layers flagged ``"q2vt:pattern-anchor": "feature"``
or ``"feature-clip"`` carry each feature's pattern anchor (its q2vt_pat_x /
q2vt_pat_y properties, EPSG:3857 metres) per vertex, in tile units, for the
fill pattern shaders (patch 03).

The bucket is built in the worker (FillBucketBuilder since MapLibre 6.23)
and uploaded on the main thread, which holds only the bucket's upload code.
"""

EDITS = [
    # The bucket's empty anchor array, made with the bucket (worker).
    ("worker", """
        this.indexArray2 = new LineIndexArray();
        this.programConfigurations = new ProgramConfigurationSet(options.layers, options.zoom);
        this.segments = new SegmentVector();
        this.segments2 = new SegmentVector();
        this.stateDependentLayerIds = this.layers.filter((l) => l.isStateDependent()).map((l) => l.id);
    }""", """
        this.indexArray2 = new LineIndexArray();
        this.programConfigurations = new ProgramConfigurationSet(options.layers, options.zoom);
        this.segments = new SegmentVector();
        this.segments2 = new SegmentVector();
        this.q2anchorArray = this.layers.some((l) => l.metadata && /^feature/.test(l.metadata["q2vt:pattern-anchor"] || "")) ? new StructArrayLayout2f8() : null;
        this.stateDependentLayerIds = this.layers.filter((l) => l.isStateDependent()).map((l) => l.id);
    }""", 1),
    ("main", """
            this.indexBuffer2 = context.createIndexBuffer(this.indexArray2);
        }
        this.programConfigurations.upload(context);""", """
            this.indexBuffer2 = context.createIndexBuffer(this.indexArray2);
            if (this.q2anchorArray && this.q2anchorArray.length) this.q2anchorBuffer = context.createVertexBuffer(this.q2anchorArray, [{
                name: "a_q2anchor",
                type: "Float32",
                components: 2,
                offset: 0
            }]);
        }
        this.programConfigurations.upload(context);""", 1),
    ("main", """
        this.indexBuffer2.destroy();
        this.programConfigurations.destroy();
        this.segments.destroy();
        this.segments2.destroy();
    }""", """
        this.indexBuffer2.destroy();
        this.programConfigurations.destroy();
        this.segments.destroy();
        this.segments2.destroy();
        if (this.q2anchorBuffer) this.q2anchorBuffer.destroy();
    }""", 1),
    # Each feature's anchor, once per vertex it adds (worker).
    ("worker", """
    addFeature(feature, geometry, index, canonical, imagePositions, subdivisionGranularity) {
        for (const polygon of classifyRings$2(geometry, EARCUT_MAX_RINGS)) {
            const subdivided = subdividePolygon(polygon, canonical, subdivisionGranularity.fill.getGranularityForZoomLevel(canonical.z));
            const vertexArray = this.bucket.layoutVertexArray;
            fillLargeMeshArrays((x, y) => {
                vertexArray.emplaceBack(x, y);
            }, this.bucket.segments,""", """
    q2anchor(feature, canonical) {
        const properties = feature.properties || {};
        const x = properties.q2vt_pat_x, y = properties.q2vt_pat_y;
        if (x == null || y == null || !isFinite(x) || !isFinite(y)) return [1e30, 1e30];
        const scale = Math.pow(2, canonical.z), circumference = 40075016.68557849;
        return [((x / circumference + .5) * scale - canonical.x) * 8192, ((.5 - y / circumference) * scale - canonical.y) * 8192];
    }
    addFeature(feature, geometry, index, canonical, imagePositions, subdivisionGranularity) {
        const anchors = this.bucket.q2anchorArray, anchor = anchors ? this.q2anchor(feature, canonical) : null;
        for (const polygon of classifyRings$2(geometry, EARCUT_MAX_RINGS)) {
            const subdivided = subdividePolygon(polygon, canonical, subdivisionGranularity.fill.getGranularityForZoomLevel(canonical.z));
            const vertexArray = this.bucket.layoutVertexArray;
            fillLargeMeshArrays((x, y) => {
                vertexArray.emplaceBack(x, y);
                if (anchors) anchors.emplaceBack(anchor[0], anchor[1]);
            }, this.bucket.segments,""", 1),
]
