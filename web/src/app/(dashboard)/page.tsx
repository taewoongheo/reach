import { Suspense } from "react";

import { Board } from "@/features/board/board";

export default function ProductionPage() {
  // The open step comes from the URL, which exists only at request time.
  return (
    <Suspense>
      <Board />
    </Suspense>
  );
}
