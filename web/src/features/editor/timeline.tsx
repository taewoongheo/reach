import { cn } from "cn";
import type { PointerEvent as ReactPointerEvent, ReactNode } from "react";

import { documentDuration, type Layer } from "@/features/video/document";

import { useEditor, usePlayerFrame } from "./editor-context";
import { moveInTime, trimEnd, trimStart } from "./edits";
import { followPointer } from "./follow-pointer";

const PIXELS_PER_SECOND = 70;
const NAMES_WIDTH = 150;

const COLORS: Record<Layer["kind"], string> = {
  video: "bg-sky-700",
  audio: "bg-emerald-700",
  text: "bg-violet-700",
  image: "bg-amber-700",
  shape: "bg-slate-600",
};

/** When each layer is on screen. Drag a bar to move it, or its ends to trim it. */
export function Timeline() {
  const { document } = useEditor();
  const seconds = documentDuration(document) / document.fps;
  const width = Math.max(650, (seconds + 1) * PIXELS_PER_SECOND);

  return (
    <section
      aria-label="타임라인"
      className="h-52 shrink-0 overflow-auto border-t"
    >
      <div className="relative" style={{ width: NAMES_WIDTH + width }}>
        <div className="bg-background sticky top-0 z-30 flex h-7 border-b">
          <span
            className="bg-background sticky left-0 z-10 shrink-0 border-r px-3 py-1.5 text-xs tabular-nums"
            style={{ width: NAMES_WIDTH }}
          >
            {seconds.toFixed(1)}초
          </span>
          <Ruler width={width} />
        </div>
        <Playhead />
        {document.layers.map((layer) => (
          <TimelineRow key={layer.id} layer={layer} />
        ))}
      </div>
    </section>
  );
}

function Ruler({ width }: { width: number }) {
  return (
    <Scrubber width={width}>
      {Array.from({ length: Math.ceil(width / PIXELS_PER_SECOND) }, (_, i) => (
        <span
          key={i}
          className="text-muted-foreground absolute inset-y-0 border-l px-1 pt-2 text-[10px] tabular-nums"
          style={{ left: i * PIXELS_PER_SECOND }}
        >
          {i}s
        </span>
      ))}
    </Scrubber>
  );
}

/** Drag along it to move in time. It changes with every frame, but the marks inside it don't. */
function Scrubber({ width, children }: { width: number; children: ReactNode }) {
  const { document, seek } = useEditor();
  const frame = usePlayerFrame();
  const pixelsPerFrame = PIXELS_PER_SECOND / document.fps;

  function startScrub(down: ReactPointerEvent<HTMLElement>) {
    const start =
      down.clientX - down.currentTarget.getBoundingClientRect().left;
    seek(Math.round(start / pixelsPerFrame));
    followPointer(down, (dx) =>
      seek(Math.round((start + dx) / pixelsPerFrame)),
    );
  }

  return (
    <div
      role="slider"
      tabIndex={0}
      aria-label="재생 위치"
      aria-valuemin={0}
      aria-valuemax={documentDuration(document) - 1}
      aria-valuenow={frame}
      aria-valuetext={`${(frame / document.fps).toFixed(1)}초`}
      className="relative cursor-pointer touch-none"
      style={{ width }}
      onPointerDown={startScrub}
      onKeyDown={(event) => {
        if (event.key === "ArrowLeft") seek(frame - 1);
        if (event.key === "ArrowRight") seek(frame + 1);
      }}
    >
      {children}
    </div>
  );
}

function Playhead() {
  const { document } = useEditor();
  const frame = usePlayerFrame();
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-y-0 z-20 w-px bg-red-500"
      style={{
        left: NAMES_WIDTH,
        transform: `translateX(${(frame / document.fps) * PIXELS_PER_SECOND}px)`,
      }}
    />
  );
}

function TimelineRow({ layer }: { layer: Layer }) {
  const { document, selected, select, updateLayer } = useEditor();
  const pixelsPerFrame = PIXELS_PER_SECOND / document.fps;
  const isSelected = layer.id === selected?.id;

  function startDrag(
    down: ReactPointerEvent<HTMLElement>,
    change: (layer: Layer, frames: number) => Layer,
  ) {
    select(layer.id);
    // Always change the layer as it was at the start, so rounding doesn't add up.
    followPointer(down, (dx) =>
      updateLayer(change(layer, Math.round(dx / pixelsPerFrame))),
    );
  }

  return (
    <div className="relative flex h-7 border-b">
      <button
        type="button"
        onClick={() => select(layer.id)}
        className={cn(
          "sticky left-0 z-30 shrink-0 truncate border-r px-3 text-left text-xs",
          isSelected ? "bg-muted font-medium" : "bg-background",
        )}
        style={{ width: NAMES_WIDTH }}
      >
        {layer.name}
      </button>
      <div
        title={layer.name}
        onPointerDown={(event) => startDrag(event, moveInTime)}
        className={cn(
          "absolute inset-y-1 flex cursor-grab touch-none justify-between overflow-hidden rounded",
          COLORS[layer.kind],
          isSelected ? "ring-foreground ring-2" : "opacity-70",
        )}
        style={{
          left: NAMES_WIDTH + layer.start * pixelsPerFrame,
          width: Math.max(8, layer.duration * pixelsPerFrame),
        }}
      >
        <span
          title="시작 자르기"
          className="w-1.5 cursor-ew-resize bg-white/30"
          onPointerDown={(event) => startDrag(event, trimStart)}
        />
        <span
          title="끝 자르기"
          className="w-1.5 cursor-ew-resize bg-white/30"
          onPointerDown={(event) => startDrag(event, trimEnd)}
        />
      </div>
    </div>
  );
}
