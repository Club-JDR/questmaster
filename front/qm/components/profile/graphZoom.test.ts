import { describe, expect, it } from "vitest";

import { MAX_ZOOM, useGraphZoom } from "./graphZoom";

const box = () => ({ width: 800, height: 500 });

describe("useGraphZoom", () => {
  it("zooms around a point, which stays where it is", () => {
    const zoom = useGraphZoom(box);
    zoom.zoomAt(2, { x: 200, y: 100 });

    expect(zoom.scale.value).toBe(2);
    expect(zoom.unzoom({ x: 200, y: 100 })).toEqual({ x: 200, y: 100 });
    expect(zoom.transform.value).toBe("translate(-200px, -100px) scale(2)");
  });

  it("never goes below the box's size nor past the maximum", () => {
    const zoom = useGraphZoom(box);
    zoom.zoomOut();
    expect(zoom.scale.value).toBe(1);
    expect(zoom.zoomed.value).toBe(false);
    for (let i = 0; i < 20; i++) zoom.zoomIn();
    expect(zoom.scale.value).toBe(MAX_ZOOM);
  });

  it("pans within the edges, and resets", () => {
    const zoom = useGraphZoom(box);
    zoom.zoomAt(2, { x: 0, y: 0 });
    zoom.panBy(500, 500);
    expect(zoom.offset.value).toEqual({ x: 0, y: 0 });
    zoom.panBy(-5000, -5000);
    expect(zoom.offset.value).toEqual({ x: -800, y: -500 });

    zoom.reset();
    expect(zoom.transform.value).toBe("translate(0px, 0px) scale(1)");
  });
});
