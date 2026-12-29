import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import { PLATFORM_LABELS } from "@/features/contents/platforms";
import { PublishForm } from "@/features/contents/publish-form";
import type { RunDetail } from "@/features/runs/queries";
import { renderFileUrl } from "@/features/video/queries";

/** What is left to do by hand: upload the file, and write down where it is. */
export function PublishPanel({
  run,
  onPublished,
}: {
  run: RunDetail;
  onPublished: () => void;
}) {
  if (run.posts.length > 0)
    return (
      <ul className="space-y-2 text-sm">
        {run.posts.map(({ id, platform, url }) => (
          <li key={id}>
            <a
              href={url}
              target="_blank"
              rel="noreferrer"
              className="font-medium underline underline-offset-4"
            >
              {PLATFORM_LABELS[platform]}
            </a>
          </li>
        ))}
      </ul>
    );
  if (run.status !== "succeeded" || !run.finished_render_id || !run.content_id)
    return (
      <p className="text-muted-foreground text-sm">
        영상이 완성되면 여기에 올린 곳을 적습니다.
      </p>
    );
  return (
    <>
      <p className="text-sm">
        영상을 플랫폼에 올린 뒤 주소를 적으세요. 등록하면 이 줄은 캔버스에서
        사라지고, 캘린더에서 성과를 적을 수 있습니다.
      </p>
      <Button
        variant="outline"
        size="sm"
        className="mt-3 mb-6"
        nativeButton={false}
        render={<a href={renderFileUrl(run.finished_render_id)} />}
      >
        <Download />
        올릴 영상 내려받기
      </Button>
      <PublishForm
        contentId={run.content_id}
        posted={[]}
        onPublished={onPublished}
      />
    </>
  );
}
