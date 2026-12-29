import { Player } from "@remotion/player";
import { useEffect, useMemo, useRef, useState } from "react";

import { VideoComposition } from "@/features/video/composition";
import { documentDuration } from "@/features/video/document";
import { API_URL } from "@/lib/api-client";

import { CanvasSelection } from "./canvas-selection";
import { useEditor } from "./editor-context";

const MARGIN = 24;

/** The video as it will look, with handles to move and resize what is on screen. */
export function Canvas({ showGuides }: { showGuides: boolean }) {
  const { document, player, select, chat } = useEditor();
  const container = useRef<HTMLDivElement>(null);
  const space = useSize(container);
  const scale = Math.min(
    Math.max(1, space.width - MARGIN * 2) / document.width,
    Math.max(1, space.height - MARGIN * 2) / document.height,
  );
  const size = {
    width: document.width * scale,
    height: document.height * scale,
  };
  // The player draws everything again when this object changes, not when its contents do.
  const inputProps = useMemo(
    () => ({ document, assetsUrl: `${API_URL}/assets` }),
    [document],
  );

  return (
    <div
      ref={container}
      className="bg-muted/40 flex min-h-0 flex-1 items-center justify-center overflow-hidden"
      onClick={() => select(null)}
      onContextMenu={(event) => {
        event.preventDefault();
        chat.open({ x: event.clientX, y: event.clientY });
      }}
    >
      <div
        className="relative shrink-0 shadow-lg"
        style={size}
        onClick={(event) => event.stopPropagation()}
      >
        <Player
          ref={player}
          component={VideoComposition}
          inputProps={inputProps}
          compositionWidth={document.width}
          compositionHeight={document.height}
          fps={document.fps}
          durationInFrames={documentDuration(document)}
          style={size}
          clickToPlay={false}
        />
        <CanvasSelection scale={scale} showGuides={showGuides} />
      </div>
    </div>
  );
}

function useSize(ref: React.RefObject<HTMLElement | null>) {
  const [size, setSize] = useState({ width: 360, height: 640 });
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([{ contentRect }]) =>
      setSize({ width: contentRect.width, height: contentRect.height }),
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [ref]);
  return size;
}
