import { Suspense } from "react";

import { Editor } from "@/features/editor/editor";

export default function EditorPage() {
  // The id comes from the URL, which exists only at request time.
  return (
    <Suspense>
      <Editor />
    </Suspense>
  );
}
