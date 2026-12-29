import type { PointerEvent as ReactPointerEvent } from "react";

/** Report how far the pointer has moved from here, until it is let go. */
export function followPointer(
  down: ReactPointerEvent<HTMLElement>,
  onMove: (dx: number, dy: number, event: PointerEvent) => void,
  onEnd?: () => void,
) {
  if (down.button !== 0) return; // the right button opens the chat
  down.preventDefault();
  down.stopPropagation();
  const target: HTMLElement = down.currentTarget;
  const { clientX, clientY, pointerId } = down;
  // The element keeps getting events when the pointer leaves it.
  target.setPointerCapture(pointerId);

  const listening = new AbortController();
  function listen(
    type: "pointermove" | "pointerup" | "pointercancel",
    react: (event: PointerEvent) => void,
  ) {
    target.addEventListener(
      type,
      // A second finger on the same element sends its events here too.
      (event) => event.pointerId === pointerId && react(event),
      { signal: listening.signal },
    );
  }
  function end() {
    listening.abort();
    onEnd?.();
  }
  listen("pointermove", (event) =>
    onMove(event.clientX - clientX, event.clientY - clientY, event),
  );
  listen("pointerup", end);
  listen("pointercancel", end);
}
