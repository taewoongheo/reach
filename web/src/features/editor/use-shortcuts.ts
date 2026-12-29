import { useEffect, useEffectEvent, useRef } from "react";

import type { Layer } from "@/features/video/document";

import { useEditor } from "./editor-context";
import { removeLayer } from "./edits";
import { useCopyLayer } from "./use-copy-layer";

export function useShortcuts() {
  const { selected, player, replacing, session, currentFrame } = useEditor();
  const copyLayer = useCopyLayer();
  const clipboard = useRef<Layer | null>(null);

  /** What a key does here, or null when it is not ours. */
  function actionFor(event: KeyboardEvent): (() => void) | null {
    const key = event.key.toLowerCase();
    if (event.metaKey || event.ctrlKey) {
      switch (key) {
        case "z":
          return () => void (event.shiftKey ? session.redo() : session.undo());
        case "d":
          return selected
            ? () => copyLayer(selected, { linked: !event.shiftKey })
            : null;
        case "c":
          return selected ? () => void (clipboard.current = selected) : null;
        case "v": {
          const copied = clipboard.current;
          return copied
            ? () => copyLayer(copied, { linked: true, start: currentFrame() })
            : null;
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
    if (replacing || takesKeys(event.target)) return;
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

/** A field, and everything in the chat or in a menu, has its own use for the keys. */
function takesKeys(target: EventTarget | null) {
  return (
    target instanceof Element &&
    target.closest("input, textarea, select, [role=dialog], [role=menu]") !==
      null
  );
}

/** Space presses a focused button, so it must not also play the video. */
function isControl(target: EventTarget | null) {
  return (
    target instanceof Element &&
    target.closest("button, a, [role=button], [role=slider]") !== null
  );
}
