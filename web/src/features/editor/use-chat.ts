import { useRef, useState } from "react";

export type Point = { x: number; y: number };

/** The chat with the assistant: where on the screen it is open, and which layers it is about. */
export function useChat() {
  const [place, setPlace] = useState<Point | null>(null);
  // How far it was dragged from there.
  const [moved, setMoved] = useState<Point>({ x: 0, y: 0 });
  const [targets, setTargets] = useState<string[]>([]);
  const input = useRef<HTMLTextAreaElement>(null);

  return {
    place,
    moved,
    drag: setMoved,
    targets,
    input,
    /** Open it at a point. While it is open, another layer joins the ones it is about. */
    open(at: Point, layerId?: string) {
      if (place && layerId) {
        setTargets((ids) => (ids.includes(layerId) ? ids : [...ids, layerId]));
      } else {
        setPlace(at);
        setMoved({ x: 0, y: 0 });
        if (!place) setTargets(layerId ? [layerId] : []);
      }
      // The click took the focus out of a chat that was open. Then Backspace would delete a layer.
      input.current?.focus();
    },
    close: () => setPlace(null),
    toggle: (layerId: string) =>
      setTargets((ids) =>
        ids.includes(layerId)
          ? ids.filter((id) => id !== layerId)
          : [...ids, layerId],
      ),
  };
}
