import type { PointerEvent as ReactPointerEvent } from "react";

/** Report how far the pointer has moved from here, until it is let go. */
export function followPointer(
  down: ReactPointerEvent<HTMLElement>,
  onMove: (dx: number, dy: number, event: PointerEvent) => void,
  onEnd?: () => void,
) {
  down.preventDefault();
  down.stopPropagation();
  const target: HTMLElement = down.currentTarget;
  const { clientX, clientY } = down;
  // The element keeps getting events when the pointer leaves it.
  target.setPointerCapture(down.pointerId);

  const listening = new AbortController();
  const options = { signal: listening.signal };
  const end = () => {
    listening.abort();
    onEnd?.();
  };
  target.addEventListener(
    "pointermove",
    (event) => onMove(event.clientX - clientX, event.clientY - clientY, event),
    options,
  );
  target.addEventListener("pointerup", end, options);
  target.addEventListener("pointercancel", end, options);
}
