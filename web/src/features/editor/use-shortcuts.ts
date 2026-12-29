import { useEffect, useEffectEvent, useRef } from "react";

import type { Layer } from "@/features/video/document";

import { useEditor } from "./editor-context";
import { addLayer, copyLayer, isFull, removeLayer } from "./edits";

export function useShortcuts() {
  const { document, session, selected, select, player, replacing } =
    useEditor();
  const clipboard = useRef<Layer | null>(null);

  function paste(layer: Layer) {
    if (isFull(document)) return;
    const copy = copyLayer(layer);
    session.edit((document) => addLayer(document, copy));
    select(copy.id);
  }

  /** What a key does here, or null when it is not ours. */
  function actionFor(event: KeyboardEvent): (() => void) | null {
    const key = event.key.toLowerCase();
    if (event.metaKey || event.ctrlKey) {
      switch (key) {
        case "z":
          return () => void (event.shiftKey ? session.redo() : session.undo());
        case "d":
          return selected ? () => paste(selected) : null;
        case "c":
          return selected ? () => void (clipboard.current = selected) : null;
        case "v": {
          const copied = clipboard.current;
          return copied ? () => paste(copied) : null;
        }
      }
      return null;
    }
    if (key === "delete" || key === "backspace")
      return selected
        ? () => session.edit((document) => removeLayer(document, selected.id))
        : null;
    if (key === " " && !isControl(event.target))
      return () => player.current?.toggle();
    return null;
  }

  const onKeyDown = useEffectEvent((event: KeyboardEvent) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      void session.flush();
      return;
    }
    if (replacing || isTextInput(event.target)) return;
    const action = actionFor(event);
    if (!action) return;
    event.preventDefault();
    action();
  });

  useEffect(() => {
    const listener = (event: KeyboardEvent) => onKeyDown(event);
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, []);
}

function isTextInput(target: EventTarget | null) {
  return target instanceof Element && target.matches("input, textarea, select");
}

/** Space presses a focused button, so it must not also play the video. */
function isControl(target: EventTarget | null) {
  return (
    target instanceof Element &&
    target.closest("button, a, [role=button], [role=slider]") !== null
  );
}
