"use client";

import {
  Background,
  ReactFlow,
  ReactFlowProvider,
  useStore,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  useBoard,
  usePipelineGraph,
  type Board as BoardData,
  type RunDetail,
} from "@/features/runs/queries";

import { PublishedNotice, Waiting, ZoomControls } from "./board-controls";
import { MAX_ZOOM, MIN_ZOOM, useCamera } from "./camera";
import {
  around,
  placeSteps,
  PUBLISH,
  Rows,
  rowWidth,
  type Place,
} from "./layout";
import { contentNodes, draftNode, hubNode, NODE_TYPES } from "./nodes";
import { select, selectNothing, useSelection } from "./selection";
import { StepPanel } from "./step-panel";

/** Every content in production and how far it is, on one canvas that can be moved and zoomed. */
export function Board() {
  const { runId } = useSelection();
  const { runs, summary, error } = useBoard(runId);
  const { data: graph, error: graphError } = usePipelineGraph();
  const problem = error ?? graphError;
  const places = useMemo(
    () => graph && placeSteps([...graph.steps, PUBLISH]),
    [graph],
  );

  return (
    <div
      data-full-bleed
      className="board-ground relative h-svh overflow-hidden"
    >
      <h1 className="sr-only">제작</h1>
      {problem && (
        <p
          role="alert"
          className="bg-background shadow-board absolute top-5 left-5 z-10 rounded-2xl px-4 py-3 text-sm text-red-700"
        >
          불러오지 못했습니다: {problem.message}
        </p>
      )}
      {runs && summary && places && (
        <ReactFlowProvider>
          <Canvas runs={runs} summary={summary} places={places} />
        </ReactFlowProvider>
      )}
    </div>
  );
}

// How many rows are in view at first. More would be too small to tell apart.
const ROWS_AT_START = 4;

function Canvas({
  runs,
  summary,
  places,
}: {
  runs: RunDetail[];
  summary: BoardData["summary"];
  places: Place[];
}) {
  const show = useCamera();
  const [ready, setReady] = useState(false);
  // Small text can't be read from far away, so the rows show less of it, and that larger.
  const far = useStore(({ transform }) => transform[2] < 0.62);

  const { runId, step } = useSelection();
  const index = runs.findIndex(({ id }) => id === runId);
  const place = places.find(({ name }) => name === step);

  const count = runs.length;
  const rows = useMemo(
    () => new Rows(count, rowWidth(places)),
    [count, places],
  );

  const [asked, setAsked] = useState(false);
  // An empty canvas offers the first one by itself.
  const drafting = asked || count === 0;
  const [published, setPublished] = useState<string | null>(null);

  const startDraft = useCallback(() => {
    selectNothing();
    setPublished(null);
    setAsked(true);
    show(rows.draft());
  }, [rows, show]);
  const endDraft = useCallback(() => setAsked(false), []);

  // Go to what the URL names, but only when that changes: new data must not move the canvas.
  const shown = useRef<{ runId: string | null; step: string | null }>(null);
  useEffect(() => {
    const last = shown.current;
    if (!ready || (last?.runId === runId && last.step === step)) return;
    // A run that was just started is not in the list yet.
    if (runId && index < 0 && last) return;
    shown.current = index < 0 ? { runId: null, step: null } : { runId, step };
    const instantly = last === null;
    if (index < 0) {
      // Only at the start. When nothing is selected any more, everything stays where it is.
      const newest = count ? rows.from(0, ROWS_AT_START) : rows.draft();
      if (instantly) show(around(rows.hub(), newest), { instantly });
    } else if (place) {
      show(
        { ...place, y: rows.top(index) + place.y },
        { besidePanel: true, keepZoom: !instantly, instantly },
      );
    } else if (last?.runId !== runId) {
      // Not when a panel was closed. Then everything stays where it is.
      show(rows.from(index - 1, 3), { instantly });
    }
  }, [ready, runId, step, index, place, count, rows, show]);

  const nodes = useMemo(() => {
    const contents = contentNodes(runs, places, rows, { runId, step });
    const hub = hubNode(runs, summary, rows, startDraft);
    return drafting
      ? [hub, draftNode(places, rows, endDraft), ...contents]
      : [hub, ...contents];
  }, [
    runs,
    summary,
    places,
    rows,
    runId,
    step,
    drafting,
    startDraft,
    endDraft,
  ]);

  return (
    <div data-far={far || undefined} className="group/board absolute inset-0">
      <ReactFlow
        nodes={nodes}
        nodeTypes={NODE_TYPES}
        onInit={() => setReady(true)}
        minZoom={MIN_ZOOM}
        maxZoom={MAX_ZOOM}
        // As in Figma: scrolling moves the canvas, pinching or ⌘ with scrolling zooms.
        panOnScroll
        zoomOnDoubleClick={false}
        nodesDraggable={false}
        nodesConnectable={false}
        nodesFocusable={false}
        elementsSelectable={false}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={32} size={1.6} color="var(--board-dot)" />
      </ReactFlow>
      <Waiting runs={runs} />
      <ZoomControls
        onShowAll={() => show(around(rows.hub(), rows.from(0, count)))}
      />
      {/* An open panel or draft takes the room it needs. */}
      {!place && !drafting && (
        <Button
          size="lg"
          className="shadow-board absolute bottom-5 left-1/2 h-11 -translate-x-1/2 rounded-full px-5 text-[15px]"
          onClick={startDraft}
        >
          <Plus />새 콘텐츠
        </Button>
      )}
      {published && (
        <PublishedNotice
          exercise={published}
          onClose={() => setPublished(null)}
        />
      )}
      {place && index >= 0 && (
        <StepPanel
          run={runs[index]}
          names={places.map(({ name }) => name)}
          name={place.name}
          onClose={() => select(runs[index].id)}
          onPublished={() => {
            setPublished(runs[index].exercise);
            // Its row stays as long as the URL asks for it.
            selectNothing();
            show(around(rows.hub(), rows.from(0, ROWS_AT_START)));
          }}
        />
      )}
    </div>
  );
}
