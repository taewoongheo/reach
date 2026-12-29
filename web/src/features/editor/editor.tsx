"use client";

import { Sparkles } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { videoTitle } from "@/features/runs/labels";
import { useRun } from "@/features/runs/queries";
import { useVideo } from "@/features/video/queries";

import { AddLayerBar } from "./add-layer-bar";
import { AssistantPanel } from "./assistant-panel";
import { Canvas } from "./canvas";
import { EditorProvider, useEditor } from "./editor-context";
import { EditorHeader } from "./editor-header";
import { Inspector } from "./inspector";
import { LayerList } from "./layer-list";
import { PlaybackControls } from "./playback-controls";
import { Timeline } from "./timeline";
import { useAssistant } from "./use-assistant";
import { useShortcuts } from "./use-shortcuts";

export function Editor() {
  const { id } = useParams<{ id: string }>();
  // Editing must start from what the server has now, not from what an earlier visit left in the cache.
  const { data: video, error, isFetchedAfterMount } = useVideo(id);
  if (error)
    return (
      <p role="alert" className="text-destructive p-6 text-sm">
        {error.message}
      </p>
    );
  if (!video || !isFetchedAfterMount)
    return <p className="text-muted-foreground p-6 text-sm">불러오는 중…</p>;
  return (
    <EditorProvider video={video}>
      <Workspace />
    </EditorProvider>
  );
}

function Workspace() {
  const { saved, replacing } = useEditor();
  const { data: run } = useRun(saved.run_id);
  const [showGuides, setShowGuides] = useState(true);
  useShortcuts();

  return (
    <div className="flex h-svh flex-col overflow-hidden">
      <EditorHeader title={run ? videoTitle(run.exercise) : ""} />
      <SaveProblem />
      <div className="flex min-h-0 flex-1">
        {/* What is on screen is about to be replaced, so changing it would lose the change. */}
        <main inert={replacing} className="flex min-w-0 flex-1">
          <aside
            aria-label="선택한 요소"
            className="w-68 shrink-0 overflow-y-auto border-r"
          >
            <Inspector />
          </aside>
          <div className="flex min-w-0 flex-1 flex-col">
            <Canvas showGuides={showGuides} />
            <PlaybackControls
              showGuides={showGuides}
              onShowGuides={setShowGuides}
            />
            <Timeline />
          </div>
        </main>
        <SidePanel />
      </div>
    </div>
  );
}

function SidePanel() {
  const { replacing } = useEditor();
  const [tab, setTab] = useState<"layers" | "assistant">("layers");
  // Up here, so the conversation is still there after a look at the layers.
  const assistant = useAssistant();

  return (
    <aside
      aria-label="요소와 AI"
      className="flex w-72 shrink-0 flex-col border-l"
    >
      <div className="grid grid-cols-2 gap-1 border-b p-2">
        <Button
          variant={tab === "layers" ? "secondary" : "ghost"}
          size="sm"
          aria-pressed={tab === "layers"}
          onClick={() => setTab("layers")}
        >
          요소
        </Button>
        <Button
          variant={tab === "assistant" ? "secondary" : "ghost"}
          size="sm"
          aria-pressed={tab === "assistant"}
          onClick={() => setTab("assistant")}
        >
          <Sparkles /> AI 편집
        </Button>
      </div>
      {tab === "layers" ? (
        <div inert={replacing} className="flex min-h-0 flex-1 flex-col">
          <AddLayerBar />
          <LayerList />
        </div>
      ) : (
        <AssistantPanel assistant={assistant} />
      )}
    </aside>
  );
}

function SaveProblem() {
  const { session, problem } = useEditor();
  if (!problem) return null;
  return (
    <div
      role="alert"
      className="text-destructive flex items-center gap-3 border-b bg-red-50 px-4 py-2 text-sm"
    >
      <p className="flex-1">
        저장하지 못했습니다. {problem.message}
        {problem.conflict && " (지금 화면의 저장 안 된 변경은 사라집니다)"}
      </p>
      {problem.conflict ? (
        <Button variant="outline" size="sm" onClick={() => session.reload()}>
          최신 편집본 불러오기
        </Button>
      ) : (
        <Button variant="outline" size="sm" onClick={() => session.flush()}>
          다시 저장
        </Button>
      )}
    </div>
  );
}
