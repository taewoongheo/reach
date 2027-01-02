import {
  layerEnd,
  splitWords,
  type Layer,
  type LayerOf,
  type VideoDocument,
} from "@/features/video/document";
import type { Schemas } from "@/lib/api-client";

import { areCopies, sharedChanges } from "./elements";

// Every function here returns a new value and changes nothing it was given.

// The same limits as in server/app/making/video/document.py
const MAX_FRAMES = 108_000;
export const MAX_LAYERS = 200;
const MAX_WORD_STARTS = 200;
const COPY_OFFSET = 40;

export function isFull(document: VideoDocument) {
  return document.layers.length >= MAX_LAYERS;
}

/** Add a layer in front. A full document stays as it is, because it couldn't be saved. */
export function addLayer(document: VideoDocument, layer: Layer): VideoDocument {
  if (isFull(document)) return document;
  return { ...document, layers: [...document.layers, layer] };
}

/** Change a layer. What is new in its look also goes to the other copies of its element. */
export function replaceLayer(
  document: VideoDocument,
  layer: Layer,
): VideoDocument {
  const before = document.layers.find(({ id }) => id === layer.id);
  if (!before) return document;
  const shared = sharedChanges(before, layer);
  return {
    ...document,
    layers: document.layers.map((other) => {
      if (other.id === layer.id) return layer;
      return areCopies(layer, other)
        ? ({ ...other, ...shared } as Layer)
        : other;
    }),
  };
}

export function removeLayer(document: VideoDocument, id: string) {
  return {
    ...document,
    layers: document.layers.filter((layer) => layer.id !== id),
  };
}

/** Put a layer where another one is. A later layer is drawn over an earlier one. */
export function reorderLayer(
  document: VideoDocument,
  id: string,
  targetId: string,
): VideoDocument {
  const from = document.layers.findIndex((layer) => layer.id === id);
  const to = document.layers.findIndex((layer) => layer.id === targetId);
  if (from < 0 || to < 0) return document;
  const layers = [...document.layers];
  const [moved] = layers.splice(from, 1);
  layers.splice(to, 0, moved);
  return { ...document, layers };
}

/**
 * Add a copy in front of everything. Linked, the two become one element, so that a new look of one
 * is also the look of the other.
 */
export function addCopy(
  document: VideoDocument,
  layer: Layer,
  copy: { id: string; start: number; linked: boolean },
): VideoDocument {
  if (isFull(document)) return document;
  // It may have been in the clipboard for a while, and have another look or element by now.
  const original = document.layers.find(({ id }) => id === layer.id) ?? layer;
  const element_id = copy.linked
    ? (original.element_id ?? crypto.randomUUID())
    : null;
  const added = {
    ...moveInTime(original, copy.start - original.start),
    id: copy.id,
    element_id,
    // A little to the side, or nobody could see that there are two.
    x: original.x + COPY_OFFSET,
    y: original.y + COPY_OFFSET,
  };
  const layers = copy.linked
    ? document.layers.map((other) =>
        other.id === original.id ? { ...other, element_id } : other,
      )
    : document.layers;
  return { ...document, layers: [...layers, added] };
}

/** Take a layer out of its element. The other copies no longer change with it. */
export function unlink(document: VideoDocument, id: string): VideoDocument {
  return {
    ...document,
    layers: document.layers.map((layer) =>
      layer.id === id ? { ...layer, element_id: null } : layer,
    ),
  };
}

/** Both halves need at least one frame. */
export function canSplit(layer: Layer, frame: number) {
  return frame > layer.start && frame < layerEnd(layer);
}

/**
 * Cut a layer in two at a frame of the video. A file that loops starts over in the second half,
 * because a layer can't say where in the loop it begins.
 */
export function splitLayer(
  document: VideoDocument,
  id: string,
  frame: number,
): VideoDocument {
  if (isFull(document)) return document;
  return {
    ...document,
    layers: document.layers.flatMap((layer) => {
      if (layer.id !== id || !canSplit(layer, frame)) return [layer];
      const cut = frame - layer.start;
      // The second half keeps the id, so the half on screen stays selected.
      const first = trimEnd(
        { ...layer, id: crypto.randomUUID() },
        cut - layer.duration,
      );
      const second = trimStart(layer, cut);
      // The text is already visible at the cut.
      if (second.kind === "text") second.fade_in = 0;
      return [first, second];
    }),
  };
}

export function moveInTime(layer: Layer, frames: number): Layer {
  return {
    ...layer,
    start: clamp(layer.start + frames, 0, MAX_FRAMES - layer.duration),
  };
}

/** Move the start of a layer and keep its end. A file also starts later by that much. */
export function trimStart(layer: Layer, frames: number): Layer {
  const earliest = playsOnce(layer)
    ? -Math.min(layer.start, layer.trim_start)
    : -layer.start;
  const moved = clamp(frames, earliest, layer.duration - 1);
  const trimmed = {
    ...layer,
    start: layer.start + moved,
    duration: layer.duration - moved,
  };
  if (playsOnce(trimmed)) trimmed.trim_start += moved;
  // Each word still appears when it is said. The ones that were cut off are over at once.
  if (trimmed.kind === "text")
    trimmed.word_starts = trimmed.word_starts.map((at) =>
      Math.max(0, at - moved),
    );
  return trimmed;
}

/** Show a text word by word, each for the same time, or all of it at once. */
export function setWordByWord(
  layer: LayerOf<"text">,
  wordByWord: boolean,
): Layer {
  // When there are more words, the last start stands for all that are left.
  const words = splitWords(layer.text).slice(0, MAX_WORD_STARTS);
  const word_starts = wordByWord
    ? words.map((_, i) => Math.floor((i * layer.duration) / words.length))
    : [];
  return { ...layer, word_starts };
}

/** Move the end of a layer. A file that doesn't loop can't get longer than it is. */
export function trimEnd(layer: Layer, frames: number): Layer {
  const longest = playsOnce(layer)
    ? layer.source_frames - layer.trim_start
    : MAX_FRAMES;
  return {
    ...layer,
    duration: clamp(
      layer.duration + frames,
      1,
      Math.min(longest, MAX_FRAMES - layer.start),
    ),
  };
}

function playsOnce(layer: Layer): layer is LayerOf<"video" | "audio"> {
  return (layer.kind === "video" || layer.kind === "audio") && !layer.loop;
}

export function newTextLayer(document: VideoDocument, start: number): Layer {
  const width = Math.round(document.width * 0.8);
  const height = 160;
  return {
    ...placed(document, width, height),
    kind: "text",
    name: "텍스트",
    text: "텍스트",
    ...lasting(document, start, 3),
    font_family: "Inter",
    font_size: 64,
    font_weight: 700,
    italic: false,
    align: "center",
    line_height: 1.15,
    color: "#111111",
    background_color: "#000000",
    background_opacity: 0,
    border_radius: 0,
    padding_x: 16,
    padding_y: 8,
    fade_in: 0,
    word_starts: [],
  };
}

export function newShapeLayer(
  document: VideoDocument,
  start: number,
  shape: LayerOf<"shape">["shape"],
): Layer {
  const size = Math.round(document.width * 0.4);
  return {
    ...placed(document, size, size),
    kind: "shape",
    name: "도형",
    shape,
    ...lasting(document, start, 3),
    color: "#111111",
    stroke_color: "#111111",
    stroke_width: 0,
    border_radius: 0,
  };
}

/** Show an uploaded file as large as it fits. */
export function newMediaLayer(
  document: VideoDocument,
  start: number,
  asset: Schemas["AssetView"],
): Layer {
  const width = asset.width ?? 1;
  const height = asset.height ?? 1;
  const scale =
    asset.kind === "audio"
      ? 1
      : Math.min(document.width / width, document.height / height);
  const box = {
    ...placed(
      document,
      Math.max(1, Math.round(width * scale)),
      Math.max(1, Math.round(height * scale)),
    ),
    name: asset.name,
    asset_id: asset.id,
  };
  if (asset.kind === "image")
    return {
      ...box,
      ...lasting(document, start, 5),
      kind: "image",
      fit: "cover",
    };

  const seconds = asset.duration_seconds ?? 0;
  const media = {
    ...box,
    ...lasting(document, start, seconds),
    source_frames: lasting(document, 0, seconds).duration,
    trim_start: 0,
    volume: 1,
    loop: false,
  };
  return asset.kind === "audio"
    ? { ...media, kind: "audio" }
    : { ...media, kind: "video", fit: "cover", crop_x: 50, crop_y: 50 };
}

/** From a frame on, for as long as the longest allowed video leaves room. */
function lasting(document: VideoDocument, start: number, seconds: number) {
  const frames = Math.floor(seconds * document.fps);
  return { start, duration: clamp(frames, 1, MAX_FRAMES - start) };
}

/** What every new layer has: its own id, and a box in the middle of the picture. */
function placed(document: VideoDocument, width: number, height: number) {
  return {
    id: crypto.randomUUID(),
    x: Math.round((document.width - width) / 2),
    y: Math.round((document.height - height) / 2),
    width,
    height,
    rotation: 0,
    opacity: 1,
  };
}

export function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value));
}
