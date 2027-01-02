import { cn } from "cn";
import { useState, type PointerEvent as ReactPointerEvent } from "react";

import type { Layer, VideoDocument } from "@/features/video/document";

import { isVisibleAt, useEditor, usePlayerFrame } from "./editor-context";
import { clamp } from "./edits";
import { followPointer } from "./follow-pointer";

const MAX_LENGTH = 7680; // The same limit as in server/app/making/video/document.py
const SNAP_PX = 8;

type Snap = { x: number | null; y: number | null };
const NO_SNAP: Snap = { x: null, y: null };

/** Boxes over the picture. They are as large as the layers and can be dragged. */
export function CanvasSelection({
  scale,
  showGuides,
}: {
  scale: number;
  showGuides: boolean;
}) {
  const { document, selected, select, updateLayer, player, chat } = useEditor();
  const frame = usePlayerFrame();
  const [snap, setSnap] = useState(NO_SNAP);
  const visible = document.layers.filter(
    (layer) => layer.kind !== "audio" && isVisibleAt(layer, frame),
  );

  function startMove(down: ReactPointerEvent<HTMLElement>, layer: Layer) {
    select(layer.id);
    player.current?.pause();
    followPointer(
      down,
      (dx, dy, event) => {
        const x = Math.round(layer.x + dx / scale);
        const y = Math.round(layer.y + dy / scale);
        const found =
          showGuides && !event.altKey
            ? findSnap(document, { ...layer, x, y }, SNAP_PX / scale)
            : null;
        setSnap(found?.lines ?? NO_SNAP);
        updateLayer({
          ...layer,
          x: clamp(found?.x ?? x, -MAX_LENGTH, MAX_LENGTH),
          y: clamp(found?.y ?? y, -MAX_LENGTH, MAX_LENGTH),
        });
      },
      () => setSnap(NO_SNAP),
    );
  }

  function startResize(down: ReactPointerEvent<HTMLElement>, layer: Layer) {
    player.current?.pause();
    followPointer(down, (dx, dy, event) =>
      updateLayer(resized(layer, dx / scale, dy / scale, event.shiftKey)),
    );
  }

  return (
    <div
      className="absolute inset-0 overflow-hidden"
      onClick={() => select(null)}
    >
      {visible.map((layer) => (
        <div
          key={layer.id}
          role="button"
          tabIndex={0}
          aria-label={`${layer.name} 선택`}
          onClick={(event) => event.stopPropagation()}
          onKeyDown={(event) => event.key === "Enter" && select(layer.id)}
          onPointerDown={(event) =>
            event.button === 0 && startMove(event, layer)
          }
          onContextMenu={(event) => {
            event.preventDefault();
            event.stopPropagation();
            chat.open({ x: event.clientX, y: event.clientY }, layer.id);
          }}
          className={cn(
            "absolute cursor-move touch-none",
            layer.id === selected?.id
              ? "z-10 outline-2 outline-sky-500"
              : "hover:outline hover:outline-sky-500/50",
            chat.place &&
              chat.targets.includes(layer.id) &&
              "outline-2 outline-orange-500",
          )}
          style={{
            left: layer.x * scale,
            top: layer.y * scale,
            width: layer.width * scale,
            height: layer.height * scale,
            transform: `rotate(${layer.rotation}deg)`,
          }}
        >
          {layer.id === selected?.id && (
            <span
              title="끌어서 크기 조절 (Shift: 비율 풀기)"
              onPointerDown={(event) => startResize(event, layer)}
              className="absolute -right-1.5 -bottom-1.5 size-3 cursor-nwse-resize rounded-sm border-2 border-white bg-sky-500 shadow-sm"
            />
          )}
        </div>
      ))}
      {showGuides && <SafeArea />}
      {snap.x !== null && (
        <div
          className="pointer-events-none absolute inset-y-0 w-px bg-sky-500"
          style={{ left: snap.x * scale }}
        />
      )}
      {snap.y !== null && (
        <div
          className="pointer-events-none absolute inset-x-0 h-px bg-sky-500"
          style={{ top: snap.y * scale }}
        />
      )}
    </div>
  );
}

/** What the buttons and captions of short video apps leave free. */
function SafeArea() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute border border-dashed border-sky-600/60"
      style={{ left: "6.7%", right: "6.7%", top: "11.5%", bottom: "17.7%" }}
    />
  );
}

/** Pull a layer to the edges and the middle of the picture when it comes close. */
function findSnap(document: VideoDocument, layer: Layer, within: number) {
  const x = snapAxis(layer.x, layer.width, document.width, within);
  const y = snapAxis(layer.y, layer.height, document.height, within);
  return {
    x: x?.position,
    y: y?.position,
    lines: { x: x?.line ?? null, y: y?.line ?? null },
  };
}

function snapAxis(
  position: number,
  length: number,
  end: number,
  within: number,
) {
  for (const line of [end / 2, 0, end])
    for (const anchor of [length / 2, 0, length])
      if (Math.abs(position + anchor - line) < within)
        return { position: line - anchor, line };
  return null;
}

/** Make a layer as large as the drag of its bottom right corner says. The top left one stays. */
function resized(layer: Layer, dx: number, dy: number, free: boolean): Layer {
  // The layer may be turned, so measure the drag along its own sides.
  const angle = (layer.rotation * Math.PI) / 180;
  const wider = dx * Math.cos(angle) + dy * Math.sin(angle);
  const taller = dy * Math.cos(angle) - dx * Math.sin(angle);

  const keepsRatio =
    !free && (layer.kind === "video" || layer.kind === "image");
  if (!keepsRatio)
    return withSize(
      layer,
      clamp(Math.round(layer.width + wider), 1, MAX_LENGTH),
      clamp(Math.round(layer.height + taller), 1, MAX_LENGTH),
    );

  const growth = [wider / layer.width, taller / layer.height];
  const factor = clamp(
    1 + (Math.abs(growth[0]) > Math.abs(growth[1]) ? growth[0] : growth[1]),
    1 / Math.min(layer.width, layer.height),
    MAX_LENGTH / Math.max(layer.width, layer.height),
  );
  return withSize(
    layer,
    Math.max(1, Math.round(layer.width * factor)),
    Math.max(1, Math.round(layer.height * factor)),
  );
}

function withSize(layer: Layer, width: number, height: number): Layer {
  // A layer turns around its middle, and a new size moves the middle. Without a turn the two
  // halves below are equal and nothing moves.
  const angle = (layer.rotation * Math.PI) / 180;
  const right = (width - layer.width) / 2;
  const down = (height - layer.height) / 2;
  const x = right * Math.cos(angle) - down * Math.sin(angle) - right;
  const y = right * Math.sin(angle) + down * Math.cos(angle) - down;
  return {
    ...layer,
    width,
    height,
    x: clamp(Math.round(layer.x + x), -MAX_LENGTH, MAX_LENGTH),
    y: clamp(Math.round(layer.y + y), -MAX_LENGTH, MAX_LENGTH),
  };
}
