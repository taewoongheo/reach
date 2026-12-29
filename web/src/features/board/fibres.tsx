import type { StepStatus } from "@/features/runs/queries";
import { cn } from "@/lib/utils";

import {
  ROW_HEIGHT,
  TITLE_WIDTH,
  type Place,
  type Point,
  type Return,
} from "./layout";

/**
 * The line between two steps is a bundle of muscle fibres. It is pale until the work gets there,
 * and then it is painted orange, like the muscles in the videos from Day 6 on.
 */

// Where each fibre runs in its bundle, from the top (-1) to the bottom (1).
const FIBRES = [
  { side: -1, width: 2, tone: "text-fibre-light" },
  { side: -0.62, width: 3.4, tone: "text-fibre" },
  { side: -0.3, width: 2.4, tone: "text-fibre-deep" },
  { side: 0.05, width: 3.8, tone: "text-fibre" },
  { side: 0.36, width: 2.2, tone: "text-fibre-light" },
  { side: 0.7, width: 3.2, tone: "text-fibre-deep" },
  { side: 1, width: 2.2, tone: "text-fibre" },
];
const START = { x: TITLE_WIDTH - 34, y: ROW_HEIGHT / 2 };
const PINCH = 7;
const BULGE = 34;
// The loose ends next to the title.
const FRAY = 46;
// The fibres go on behind a step, so there is never a gap at its rounded corners. A step that was
// not reached is see-through, so there they stop at its edge.
const TUCK = 14;

export function Fibres({
  places,
  statuses,
  returns,
}: {
  places: Place[];
  /** The status of each step, or undefined for the ones the work has not reached. */
  statuses: (StepStatus | undefined)[];
  returns: Return[];
}) {
  return (
    <svg
      className="pointer-events-none absolute inset-0 size-full overflow-visible"
      fill="none"
      strokeLinecap="round"
      aria-hidden
    >
      {places.map((place, index) => (
        <Bundle
          key={place.name}
          from={
            index === 0
              ? START
              : rightOf(places[index - 1], statuses[index - 1] ? TUCK : 0)
          }
          to={leftOf(place, statuses[index] ? TUCK : 0)}
          loose={index === 0}
          turn={index}
          status={statuses[index]}
        />
      ))}
      {returns.map((taken) => (
        <WayBack
          key={`${taken.from} ${taken.to}`}
          from={places.find(({ name }) => name === taken.from)!}
          to={places.find(({ name }) => name === taken.to)!}
        />
      ))}
    </svg>
  );
}

function Bundle({
  from,
  to,
  loose,
  turn,
  status,
}: {
  from: Point;
  to: Point;
  loose: boolean;
  /** Which bundle this is. Every other one twists the other way. */
  turn: number;
  status: StepStatus | undefined;
}) {
  const painted = status === "succeeded" || status === "waiting";
  const reach = (to.x - from.x) * 0.45;
  return FIBRES.map(({ side, width, tone }, index) => {
    const twist = (index + turn) % 2 === 0 ? 1 : -0.35;
    const path = [
      `M ${from.x} ${from.y + side * (loose ? FRAY : PINCH)}`,
      `C ${from.x + reach} ${from.y + side * BULGE}`,
      `${to.x - reach} ${to.y + side * BULGE * twist}`,
      `${to.x} ${to.y + side * PINCH}`,
    ].join(" ");
    return (
      <g key={side} strokeWidth={width}>
        <path d={path} className="stroke-fibre-idle" />
        <path
          d={path}
          // With a length of 1, the dashes below are parts of the whole path.
          pathLength={1}
          stroke="currentColor"
          className={cn(
            tone,
            status === "running" ? "fibre-flowing" : "fibre-paint",
          )}
          data-painted={painted || undefined}
          style={{ animationDelay: `${index * -370}ms` }}
        />
      </g>
    );
  });
}

/** A thin loop over the top, back to the step that had to be done again. */
function WayBack({ from, to }: { from: Place; to: Place }) {
  const start = { x: from.x + from.width / 2, y: from.y };
  const end = { x: to.x + to.width - 6, y: to.y + 34 };
  const top = Math.min(start.y, end.y) - 62;
  return [-4, 0, 4].map((offset) => (
    <path
      key={offset}
      d={`M ${start.x + offset} ${start.y} C ${start.x + offset} ${top + offset}, ${end.x + 74} ${end.y - 26 + offset}, ${end.x} ${end.y + offset}`}
      strokeWidth={2}
      className="stroke-fibre-deep/70"
    />
  ));
}

function leftOf(place: Place, inside: number): Point {
  return { x: place.x + inside, y: place.y + place.height / 2 };
}

function rightOf(place: Place, inside: number): Point {
  return { x: place.x + place.width - inside, y: place.y + place.height / 2 };
}
