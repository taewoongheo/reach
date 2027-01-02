import type { Layer, VideoDocument } from "@/features/video/document";

/**
 * Copies of one element look alike: when the look of one changes, the others change with it. Where
 * a copy is, when it is shown and what it says stay its own.
 */

// The same lists as in server/app/making/video/elements.py
const EVERY_KIND = ["width", "height", "opacity"];
const LOOK: Record<Layer["kind"], string[]> = {
  text: [
    ...EVERY_KIND,
    ...["font_family", "font_size", "font_weight", "italic", "align"],
    ...["line_height", "color", "background_color", "background_opacity"],
    ...["border_radius", "padding_x", "padding_y"],
  ],
  shape: [
    ...EVERY_KIND,
    ...["shape", "color", "stroke_color", "stroke_width", "border_radius"],
  ],
  image: [...EVERY_KIND, "fit"],
  video: [...EVERY_KIND, "fit", "crop_x", "crop_y", "volume"],
  audio: ["volume"],
};

export function areCopies(layer: Layer, other: Layer) {
  return (
    layer.id !== other.id &&
    !!layer.element_id &&
    layer.element_id === other.element_id &&
    layer.kind === other.kind
  );
}

export function copiesOf(document: VideoDocument, layer: Layer) {
  return document.layers.filter((other) => areCopies(layer, other));
}

/** The part of a change that the copies of a layer take over. */
export function sharedChanges(before: Layer, after: Layer): Partial<Layer> {
  const old = Object.entries(before);
  const changed = Object.entries(after).filter(
    ([name, value]) =>
      LOOK[after.kind].includes(name) &&
      !old.some(([oldName, old]) => oldName === name && old === value),
  );
  return Object.fromEntries(changed);
}
