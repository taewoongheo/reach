import { Suspense } from "react";

import { Plans } from "@/features/plans/plans";

export default function PlansPage() {
  return (
    // Which plan is open is in the URL, which exists only at request time.
    <Suspense>
      <Plans />
    </Suspense>
  );
}
