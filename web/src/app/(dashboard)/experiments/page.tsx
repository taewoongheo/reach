import { Suspense } from "react";

import { Experiments } from "@/features/experiments/experiments";

export default function ExperimentsPage() {
  return (
    // Which step it is about is in the URL, which exists only at request time.
    <Suspense>
      <Experiments />
    </Suspense>
  );
}
