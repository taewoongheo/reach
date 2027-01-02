import type { Schemas } from "@/lib/api-client";

// The server defines and checks the document (server/app/making/video/document.py).
export type VideoDocument = Omit<Schemas["VideoDocument"], "layers"> & {
  layers: Layer[];
};
export type Layer = WithId<Schemas["VideoDocument"]["layers"][number]>;
export type LayerOf<Kind extends Layer["kind"]> = Extract<
  Layer,
  { kind: Kind }
>;

// The server gives a layer an id when it comes without one, so the API says the id is optional.
// Here every layer has one.
type WithId<L> = L extends unknown ? L & { id: string } : never;

/** The name the renderer asks for. The editor's preview doesn't need it. */
export const COMPOSITION_ID = "video";

export function splitWords(text: string) {
  return text.split(/\s+/).filter(Boolean);
}

export function layerEnd(layer: Layer) {
  return layer.start + layer.duration;
}

/** The video ends with its last layer. An empty one lasts a second, so it can be shown. */
export function documentDuration(document: VideoDocument) {
  return document.layers.length > 0
    ? Math.max(...document.layers.map(layerEnd))
    : document.fps;
}
