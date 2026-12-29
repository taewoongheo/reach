import type { Schemas } from "@/lib/api-client";

// The server defines and checks the document (server/app/video/document.py).
export type VideoDocument = Schemas["VideoDocument"];
export type Layer = VideoDocument["layers"][number];
export type LayerOf<Kind extends Layer["kind"]> = Extract<
  Layer,
  { kind: Kind }
>;

/** The name the renderer asks for. The editor's preview doesn't need it. */
export const COMPOSITION_ID = "video";

export function layerEnd(layer: Layer) {
  return layer.start + layer.duration;
}

/** The video ends with its last layer. An empty one lasts a second, so it can be shown. */
export function documentDuration(document: VideoDocument) {
  return document.layers.length > 0
    ? Math.max(...document.layers.map(layerEnd))
    : document.fps;
}
