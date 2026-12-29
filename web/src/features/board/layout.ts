/** Where everything on the canvas goes. Sizes are in canvas pixels, which are screen pixels at 100%. */

import { STEP_STATUS_LABELS } from "@/features/runs/labels";
import type { RunDetail, StepStatus, StepView } from "@/features/runs/queries";

export type Point = { x: number; y: number };
export type Rect = Point & { width: number; height: number };

/** How a step looks. A step with something to see gets room for it, and the rest are beads. */
export type Face =
  "options" | "script" | "bead" | "gate" | "contact" | "screen";

const FACES: Record<string, Face> = {
  suggest_stuck_points: "options",
  write_plan: "script",
  approve_plan: "gate",
  make_assets: "contact",
  render_video: "screen",
  publish: "gate",
};

const SIZES: Record<Face, { width: number; height: number }> = {
  options: { width: 216, height: 148 },
  script: { width: 352, height: 306 },
  bead: { width: 68, height: 68 },
  gate: { width: 168, height: 68 },
  contact: { width: 268, height: 306 },
  screen: { width: 172, height: 306 },
};

/** Beads and gates are round, and the others are sheets of paper. */
export function cornerRadius(face: Face) {
  return face === "bead" || face === "gate" ? 999 : 28;
}

export const TITLE_WIDTH = 340;
export const ROW_HEIGHT = 440;
const GAP = 72;
// How far each step sits from the middle of its row, so that the fibres swing instead of lying flat.
const SWING = [-14, 8, 46, -22, 40, -46, -4, 44, 4, -26];

/** The last step of every content. A person does it, so the pipeline doesn't know about it. */
export const PUBLISH = "publish";

export type Place = Rect & { name: string; face: Face };

export function placeSteps(names: string[]): Place[] {
  let x = TITLE_WIDTH + GAP;
  return names.map((name, index) => {
    const face = FACES[name] ?? "bead";
    const { width, height } = SIZES[face];
    const y = (ROW_HEIGHT - height) / 2 + SWING[index % SWING.length];
    const place = { name, face, x, y, width, height };
    x += width + GAP;
    return place;
  });
}

export function rowWidth(places: Place[]) {
  const last = places[places.length - 1];
  return last.x + last.width;
}

// More rows at once would be too small to tell apart.
const ROWS_AT_START = 4;
export const HUB = { width: 440, height: 640, gap: 220 };

/**
 * One row for each content, the newest on top. Rows are counted from the bottom, so when a new one
 * is added above the others, nothing that is already there moves.
 */
export class Rows {
  constructor(
    readonly count: number,
    readonly width: number,
  ) {}

  withoutOne() {
    return new Rows(this.count - 1, this.width);
  }

  /** The top edge of a row. The row at -1 is the empty one where the next content is started. */
  top(index: number) {
    return (index - this.count) * ROW_HEIGHT;
  }

  /** Some rows below each other, from the row at `index` on or from as high as they fit. */
  from(index: number, amount: number): Rect {
    const shown = Math.min(amount, this.count);
    const first = Math.max(0, Math.min(index, this.count - shown));
    const height = Math.max(1, shown) * ROW_HEIGHT;
    return { x: 0, y: this.top(first), width: this.width, height };
  }

  /** Where a new content is typed. Not the whole row, which has nothing in it yet. */
  draft(): Rect {
    return { x: 0, y: this.top(-1), width: 1100, height: ROW_HEIGHT };
  }

  /** What to look at first: the newest rows, with the hub while it is close to them. */
  start(): Rect {
    if (this.count === 0) return around(this.hub(), this.draft());
    const newest = this.from(0, ROWS_AT_START);
    const withHub = around(this.hub(), newest);
    const isClose = withHub.height <= (ROWS_AT_START + 1) * ROW_HEIGHT;
    return isClose ? withHub : newest;
  }

  /** The hub stands beside the rows, in the middle of all of them. */
  hub(): Rect {
    const { width, height, gap } = HUB;
    const all = this.count > 0 ? this.from(0, this.count) : this.draft();
    const y = all.y + (all.height - height) / 2;
    return { x: -gap - width, y, width, height };
  }
}

/** The smallest rectangle around two others. */
export function around(a: Rect, b: Rect): Rect {
  const x = Math.min(a.x, b.x);
  const y = Math.min(a.y, b.y);
  const right = Math.max(a.x + a.width, b.x + b.width);
  const bottom = Math.max(a.y + a.height, b.y + b.height);
  return { x, y, width: right - x, height: bottom - y };
}

/** Whether a content is done and only has to be posted, or already is. */
export function publishStatus(run: RunDetail): StepStatus | undefined {
  if (run.posts.length > 0) return "succeeded";
  const isDone = run.status === "succeeded" && run.finished_render_id;
  return isDone ? "waiting" : undefined;
}

/**
 * The execution to show for a step. When the run went back to an earlier step, the later ones
 * have to be done again, so what they did before no longer counts.
 */
export function currentExecution(
  run: RunDetail,
  names: string[],
  name: string,
): StepView | undefined {
  const last = run.steps.at(-1);
  if (!last || names.indexOf(name) > names.indexOf(last.name)) return undefined;
  return run.steps.findLast((step) => step.name === name);
}

/** The status in words. `undefined` is a step the work has not reached. */
export function statusLabel(name: string, status: StepStatus | undefined) {
  if (!status) return "시작 전";
  if (name === PUBLISH) return status === "waiting" ? "게시 대기" : "게시함";
  return STEP_STATUS_LABELS[status];
}

export type Return = { from: string; to: string; times: number };

/** Every way back that this run really took, and how often. */
export function findReturns(run: RunDetail, names: string[]): Return[] {
  const returns = new Map<string, Return>();
  run.steps.slice(1).forEach(({ name: to }, index) => {
    const from = run.steps[index].name;
    if (names.indexOf(to) >= names.indexOf(from)) return;
    const key = `${from} ${to}`;
    const times = (returns.get(key)?.times ?? 0) + 1;
    returns.set(key, { from, to, times });
  });
  return [...returns.values()];
}
