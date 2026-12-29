import type { Layer } from "@/features/video/document";

import { useEditor } from "./editor-context";
import { addCopy, isFull } from "./edits";

/** Copies a layer and selects the copy. */
export function useCopyLayer() {
  const { document, session, select } = useEditor();
  return (
    layer: Layer,
    { linked, start = layer.start }: { linked: boolean; start?: number },
  ) => {
    if (isFull(document)) return;
    const copy = { id: crypto.randomUUID(), linked, start };
    session.edit((document) => addCopy(document, layer, copy));
    select(copy.id);
  };
}
