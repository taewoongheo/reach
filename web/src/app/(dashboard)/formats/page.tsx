import { Suspense } from "react";

import { Formats } from "@/features/formats/formats";

export default function FormatsPage() {
  return (
    // Which format is open is in the URL, which exists only at request time.
    <Suspense>
      <Formats />
    </Suspense>
  );
}
