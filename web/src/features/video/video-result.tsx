"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import { formatDateTime } from "@/lib/format";

import {
  isRendering,
  renderFileUrl,
  useCreateRender,
  useRenders,
  useVideo,
  type RenderView,
} from "./queries";

/** The newest finished mp4 of a video, and whether it is still up to date. */
export function VideoResult({
  videoId,
  runIsWorking,
}: {
  videoId: string;
  /** Then the run is about to make an mp4 itself. */
  runIsWorking: boolean;
}) {
  const { data: video, error: videoError } = useVideo(videoId);
  const { data: renders, error: rendersError } = useRenders(
    videoId,
    runIsWorking,
  );
  const createRender = useCreateRender(videoId);

  const latest = renders?.[0];
  const finished = renders?.find(({ status }) => status === "succeeded");
  const outdated = video && finished && finished.version !== video.version;
  const error =
    createRender.error || (!video && videoError) || (!renders && rendersError);

  return (
    <section
      aria-labelledby="video-title"
      className="flex gap-6 rounded-xl border p-5"
    >
      {finished && (
        <video
          key={finished.id}
          src={renderFileUrl(finished)}
          controls
          playsInline
          className="bg-muted aspect-9/16 w-56 shrink-0 rounded-lg"
        />
      )}
      <div className="flex-1 space-y-3 text-sm">
        <h2 id="video-title" className="text-base font-semibold">
          영상
        </h2>
        {latest && <RenderState render={latest} />}
        {outdated && !isRendering(latest) && (
          <p className="text-amber-700">
            이 파일을 만든 뒤에 편집본이 바뀌었습니다.
          </p>
        )}
        <div className="flex gap-2">
          <Button
            size="sm"
            nativeButton={false}
            render={<Link href={`/videos/${videoId}`} />}
          >
            편집하기
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={
              !renders ||
              runIsWorking ||
              isRendering(latest) ||
              createRender.isPending
            }
            onClick={() => createRender.mutate()}
          >
            다시 만들기
          </Button>
          {finished && (
            <Button
              variant="outline"
              size="sm"
              nativeButton={false}
              render={<a href={renderFileUrl(finished)} />}
            >
              내려받기
            </Button>
          )}
        </div>
        {error && (
          <p role="alert" className="text-destructive">
            {error.message}
          </p>
        )}
      </div>
    </section>
  );
}

function RenderState({ render }: { render: RenderView }) {
  if (isRendering(render)) {
    const percent = Math.round(render.progress * 100);
    return (
      <div className="max-w-xs">
        <p className="mb-1.5 tabular-nums">만드는 중 {percent}%</p>
        <div
          role="progressbar"
          aria-label="만드는 중"
          aria-valuenow={percent}
          className="bg-muted h-1.5 overflow-hidden rounded-full"
        >
          <div
            className="bg-foreground h-full transition-[width]"
            style={{ width: `${percent}%` }}
          />
        </div>
      </div>
    );
  }
  if (render.status === "failed")
    return (
      <p role="alert" className="whitespace-pre-wrap text-red-700">
        {render.error}
      </p>
    );
  if (render.status === "cancelled")
    return <p className="text-muted-foreground">만들다가 멈췄습니다.</p>;
  return (
    <p className="text-muted-foreground">
      편집본 {render.version}판 · {formatDateTime(render.created_at)}
    </p>
  );
}
