import { useState } from "react";

export type Point = { x: number; y: number };

/** The chat with the assistant: where on the screen it is open, and which layers it is about. */
export function useChat() {
  const [place, setPlace] = useState<Point | null>(null);
  const [targets, setTargets] = useState<string[]>([]);

  return {
    place,
    targets,
    /** Open it at a point. While it is open, another layer joins the ones it is about. */
    open(at: Point, layerId?: string) {
      if (place && layerId) {
        setTargets((ids) => (ids.includes(layerId) ? ids : [...ids, layerId]));
      } else {
        setPlace(at);
        if (!place) setTargets(layerId ? [layerId] : []);
      }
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
