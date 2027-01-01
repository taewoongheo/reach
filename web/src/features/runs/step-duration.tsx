"use client";

import { useEffect, useState } from "react";

import { formatDuration } from "@/lib/format";

import type { StepView } from "./queries";

/** How long a step took. It keeps counting while the step runs. */
export function StepDuration({ step }: { step: StepView }) {
  const now = useNow(step.status === "running");
  // The time a person took to decide says nothing about the step.
  if (step.status === "waiting" || step.name.startsWith("approve_"))
    return null;
  const end = step.finished_at ? Date.parse(step.finished_at) : now;
  return <>{formatDuration(Math.max(0, end - Date.parse(step.started_at)))}</>;
}

function useNow(ticking: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!ticking) return;
    const timer = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(timer);
  }, [ticking]);
  return now;
}
