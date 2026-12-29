import type { Board, RunDetail } from "@/features/runs/queries";

import { ContentFlow, type ContentNode } from "./content-flow";
import { DraftRow, type DraftNode } from "./draft-row";
import { Hub, type HubNode } from "./hub";
import { HUB, ROW_HEIGHT, type Place, type Rows } from "./layout";
import type { useSelection } from "./selection";

/* What is on the canvas, in the form React Flow wants. */

export const NODE_TYPES = { content: ContentFlow, hub: Hub, draft: DraftRow };

export function contentNodes(
  runs: RunDetail[],
  places: Place[],
  rows: Rows,
  open: ReturnType<typeof useSelection>,
): ContentNode[] {
  return runs.map((run, index) => ({
    id: run.id,
    type: "content",
    ...row(rows, index),
    data: { run, places, openStep: run.id === open.runId ? open.step : null },
  }));
}

/** The empty row above the others, where the next content is typed. */
export function draftNode(
  places: Place[],
  rows: Rows,
  onClose: (() => void) | undefined,
): DraftNode {
  return {
    id: "draft",
    type: "draft",
    ...row(rows, -1),
    data: { places, onClose },
  };
}

export function hubNode(
  runs: RunDetail[],
  summary: Board["summary"],
  rows: Rows,
  onCreate: () => void,
): HubNode {
  const { x, y, ...size } = rows.hub();
  const middle = y + HUB.height / 2;
  return {
    id: "hub",
    type: "hub",
    position: { x, y },
    ...size,
    data: {
      summary,
      rows: runs.map(({ id, steps }, index) => ({
        id,
        offset: rows.top(index) + ROW_HEIGHT / 2 - middle,
        begun: steps.length > 0,
      })),
      onCreate,
    },
  };
}

function row(rows: Rows, index: number) {
  return {
    position: { x: 0, y: rows.top(index) },
    width: rows.width,
    height: ROW_HEIGHT,
  };
}
