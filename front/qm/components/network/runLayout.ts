/**
 * Run the club graph's layout in a worker, or on the page where there is none
 * (tests) or it fails; the layout code loads only then.
 */

import type { LayoutInput } from "./clubLayout";

async function inPage(input: LayoutInput): Promise<Float64Array> {
  const { layoutGraph } = await import("./clubLayout");
  return layoutGraph(input);
}

/**
 * Lay a graph out.
 *
 * @param input - The nodes' radii and the links.
 * @returns The positions (`x0, y0, x1, y1, …`).
 */
export function runLayout(input: LayoutInput): Promise<Float64Array> {
  if (typeof Worker === "undefined") return inPage(input);
  return new Promise((resolve) => {
    const worker = new Worker(new URL("./clubLayout.worker.ts", import.meta.url), { type: "module" });
    const done = () => worker.terminate();
    worker.onmessage = (event: MessageEvent<Float64Array>) => {
      done();
      resolve(event.data);
    };
    worker.onerror = (event) => {
      event.preventDefault();
      done();
      resolve(inPage(input));
    };
    worker.postMessage(input);
  });
}
