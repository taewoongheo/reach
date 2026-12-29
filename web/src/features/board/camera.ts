import { getViewportForBounds, useReactFlow, useStoreApi } from "@xyflow/react";
import { useCallback } from "react";

import type { Rect } from "./layout";

export const MIN_ZOOM = 0.08;
export const MAX_ZOOM = 2;
const MOVE_MS = 650;
// The buttons at the top and the bottom and the open panel cover part of the canvas.
const TOP_SPACE = 72;
const BOTTOM_SPACE = 84;
const PANEL_SPACE = 30 * 16 + 24;

type ShowOptions = {
  besidePanel?: boolean;
  /** Keep the zoom, unless things would be too small to read or larger than life. */
  keepZoom?: boolean;
  instantly?: boolean;
};

/** Moves the canvas so that a part of it fills the space that nothing covers. */
export function useCamera() {
  const flow = useReactFlow();
  const store = useStoreApi();
  return useCallback(
    (rect: Rect, { besidePanel, keepZoom, instantly }: ShowOptions = {}) => {
      const canvas = store.getState().domNode;
      if (!canvas) return;
      const { width, height } = canvas.getBoundingClientRect();
      const zoom = Math.min(Math.max(flow.getZoom(), 0.8), 1);
      const right = besidePanel && width > PANEL_SPACE * 1.5 ? PANEL_SPACE : 40;
      const viewport = getViewportForBounds(
        rect,
        width,
        height,
        keepZoom ? zoom : MIN_ZOOM,
        keepZoom ? zoom : 1,
        {
          top: `${TOP_SPACE}px`,
          left: "40px",
          bottom: `${BOTTOM_SPACE}px`,
          right: `${right}px`,
        },
      );
      const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      void flow.setViewport(viewport, {
        duration: instantly || still ? 0 : MOVE_MS,
      });
    },
    [flow, store],
  );
}
