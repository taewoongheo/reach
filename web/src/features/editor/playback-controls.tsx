import { ChevronLeft, ChevronRight, Pause, Play, Scissors } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { documentDuration } from "@/features/video/document";

import { useEditor, usePlayerFrame } from "./editor-context";
import { canSplit, isFull, splitLayer } from "./edits";

export function PlaybackControls({
  showGuides,
  onShowGuides,
}: {
  showGuides: boolean;
  onShowGuides: (show: boolean) => void;
}) {
  const { document, session, selected, player, seek } = useEditor();
  const frame = usePlayerFrame();
  const playing = useIsPlaying();

  return (
    <div className="flex h-11 shrink-0 items-center gap-1 border-t px-3">
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="이전 프레임"
        onClick={() => seek(frame - 1)}
      >
        <ChevronLeft />
      </Button>
      <Button
        variant="outline"
        size="icon-sm"
        aria-label={playing ? "일시정지" : "재생"}
        onClick={() => player.current?.toggle()}
      >
        {playing ? <Pause /> : <Play />}
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="다음 프레임"
        onClick={() => seek(frame + 1)}
      >
        <ChevronRight />
      </Button>
      <span className="text-muted-foreground ml-2 text-xs tabular-nums">
        {(frame / document.fps).toFixed(2)}초 /{" "}
        {(documentDuration(document) / document.fps).toFixed(2)}초
      </span>
      <Button
        variant="ghost"
        size="sm"
        className="ml-auto"
        disabled={!selected || !canSplit(selected, frame) || isFull(document)}
        onClick={() =>
          selected &&
          session.edit((document) => splitLayer(document, selected.id, frame))
        }
      >
        <Scissors /> 여기서 나누기
      </Button>
      <label className="flex items-center gap-1.5 text-xs">
        <input
          type="checkbox"
          checked={showGuides}
          onChange={(event) => onShowGuides(event.target.checked)}
        />
        안내선
      </label>
    </div>
  );
}

function useIsPlaying() {
  const { player } = useEditor();
  const [playing, setPlaying] = useState(false);
  useEffect(() => {
    const current = player.current;
    if (!current) return;
    const play = () => setPlaying(true);
    const pause = () => setPlaying(false);
    current.addEventListener("play", play);
    current.addEventListener("pause", pause);
    current.addEventListener("ended", pause);
    return () => {
      current.removeEventListener("play", play);
      current.removeEventListener("pause", pause);
      current.removeEventListener("ended", pause);
    };
  }, [player]);
  return playing;
}
