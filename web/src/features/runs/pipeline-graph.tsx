"use client";

import {
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Check,
  Circle,
  LoaderCircle,
  Square,
  UserRound,
  X,
  type LucideIcon,
} from "lucide-react";

import type { Schemas } from "@/lib/api-client";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { STEP_STATUS_LABELS, stepLabel } from "./labels";
import { usePipelineGraph, type StepStatus, type StepView } from "./queries";
import { StepDuration } from "./step-duration";

const NODE_WIDTH = 168;
const NODE_GAP = 56;

type StepNode = Node<{ name: string; executions: StepView[] }, "step">;

export function PipelineGraph({
  steps,
  onOpen,
}: {
  /** Every execution of this run, oldest first. */
  steps: StepView[];
  onOpen: (stepName: string) => void;
}) {
  const { data: graph } = usePipelineGraph();
  return (
    <div className="h-48 rounded-xl border">
      {graph && (
        <ReactFlow
          nodes={placeNodes(graph.steps, steps)}
          edges={drawEdges(graph)}
          nodeTypes={{ step: StepCard }}
          onNodeClick={(_, node) => onOpen(node.id)}
          fitView
          fitViewOptions={{ padding: 0.08, maxZoom: 1 }}
          // A picture of the progress, not an editor.
          nodesDraggable={false}
          nodesConnectable={false}
          panOnDrag={false}
          zoomOnScroll={false}
          zoomOnPinch={false}
          zoomOnDoubleClick={false}
          preventScrolling={false}
          proOptions={{ hideAttribution: true }}
        />
      )}
    </div>
  );
}

function placeNodes(names: string[], steps: StepView[]): StepNode[] {
  return names.map((name, index) => ({
    id: name,
    type: "step",
    position: { x: index * (NODE_WIDTH + NODE_GAP), y: 0 },
    data: { name, executions: steps.filter((step) => step.name === name) },
  }));
}

function drawEdges({ steps, edges }: Schemas["PipelineGraph"]): Edge[] {
  return edges.map(({ source, target }) => {
    // An edge to an earlier step is a second try. It leaves and arrives at the bottom.
    const goesBack = steps.indexOf(target) < steps.indexOf(source);
    return {
      id: `${source}-${target}`,
      source,
      target,
      type: "smoothstep",
      sourceHandle: goesBack ? "back" : "forward",
      targetHandle: goesBack ? "back" : "forward",
      markerEnd: { type: MarkerType.ArrowClosed },
      style: goesBack ? { strokeDasharray: "4 4" } : undefined,
    };
  });
}

const STATUS_STYLES: Record<StepStatus, { icon: LucideIcon; color: string }> = {
  running: { icon: LoaderCircle, color: "text-blue-600" },
  waiting: { icon: UserRound, color: "text-amber-600" },
  succeeded: { icon: Check, color: "text-emerald-600" },
  failed: { icon: X, color: "text-red-600" },
  cancelled: { icon: Square, color: "text-neutral-400" },
};

function StepCard({ data: { name, executions } }: NodeProps<StepNode>) {
  const latest = executions.at(-1);
  const { icon: Icon, color } = latest
    ? STATUS_STYLES[latest.status]
    : { icon: Circle, color: "text-neutral-300" };

  return (
    <div
      style={{ width: NODE_WIDTH }}
      className={cn(
        "bg-background cursor-pointer rounded-lg border px-3 py-2.5 text-left shadow-xs",
        latest?.status === "running" && "border-blue-400",
        latest?.status === "waiting" && "border-amber-400",
        latest?.status === "failed" && "border-red-400",
        !latest && "text-muted-foreground",
      )}
    >
      <div className="flex items-center gap-2 text-sm font-medium">
        <Icon
          className={cn(
            "size-4",
            color,
            latest?.status === "running" && "animate-spin",
          )}
          aria-label={latest ? STEP_STATUS_LABELS[latest.status] : "시작 전"}
        />
        {stepLabel(name)}
        {executions.length > 1 && (
          <span className="text-muted-foreground ml-auto text-xs font-normal">
            {executions.length}번째
          </span>
        )}
      </div>
      <p className="text-muted-foreground mt-1 h-4 text-xs tabular-nums">
        {latest && <StepDuration step={latest} />}
        {latest &&
          latest.model_use.output_tokens > 0 &&
          ` · ${formatNumber(latest.model_use.output_tokens)} 토큰`}
      </p>
      <Connector type="target" id="forward" position={Position.Left} />
      <Connector type="source" id="forward" position={Position.Right} />
      <Connector type="target" id="back" position={Position.Bottom} />
      <Connector type="source" id="back" position={Position.Bottom} />
    </div>
  );
}

function Connector(props: {
  type: "source" | "target";
  id: string;
  position: Position;
}) {
  return <Handle {...props} className="!size-0 !min-h-0 !min-w-0 !border-0" />;
}
