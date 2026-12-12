"use client";

import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import type { components } from "@/lib/api";

type StoredDocument = components["schemas"]["StoredDocument"];

const API_URL = "http://localhost:8000";

export default function DocumentPage() {
  // The id comes from the URL, which exists only at request time; Suspense lets the rest prerender.
  return (
    <Suspense fallback={<p>불러오는 중…</p>}>
      <DocumentView />
    </Suspense>
  );
}

function DocumentView() {
  const { id } = useParams<{ id: string }>();
  const [stored, setStored] = useState<StoredDocument | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // A response that arrives after the id changed or the page left must not overwrite the state.
    let active = true;
    fetch(`${API_URL}/documents/${id}`)
      .then(async (response) => {
        if (!response.ok)
          throw new Error(`${response.status} ${await response.text()}`);
        return (await response.json()) as StoredDocument;
      })
      .then((document) => {
        if (active) setStored(document);
      })
      .catch((e: Error) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [id]);

  if (error) return <p>불러오기 실패: {error}</p>;
  if (!stored) return <p>불러오는 중…</p>;

  const { document } = stored;
  return (
    <main>
      <h1>문서 {stored.id}</h1>
      <p>
        {document.aspect_ratio} · 슬라이드 {document.slides.length}장
      </p>
      <ol>
        {document.slides.map((slide) => (
          <li key={slide.id}>
            {slide.role}:{" "}
            {(slide.placements ?? [])
              .flatMap((placement) =>
                placement.kind === "text" ? [placement.text] : [],
              )
              .join(" / ")}
          </li>
        ))}
      </ol>
    </main>
  );
}
