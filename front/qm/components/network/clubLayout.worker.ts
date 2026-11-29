/** Lays the club's graph out off the main thread (see `clubLayout.ts`). */

import { layoutGraph, type LayoutInput } from "./clubLayout";

self.onmessage = (event: MessageEvent<LayoutInput>) => {
  const positions = layoutGraph(event.data);
  (self as unknown as Worker).postMessage(positions, [positions.buffer]);
};
