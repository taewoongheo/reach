import { Suspense } from "react";

import { RunView } from "@/features/runs/run-view";

export default function RunPage() {
  // The id comes from the URL, which exists only at request time.
  return (
    <Suspense>
      <RunView />
    </Suspense>
  );
}
