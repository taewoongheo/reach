import Link from "next/link";

import { useFormats } from "@/features/formats/queries";
import { formatUrl } from "@/features/formats/url";

/** What the script follows. It explains the names beside its lines. */
export function PlanFormat({ name }: { name: string }) {
  // The plan has the format as it was back then. What it is about is told as it is today.
  const { data: formats } = useFormats();
  const format = formats?.find(({ format }) => format.name === name)?.format;
  if (!format) return null;
  return (
    <dl className="bg-muted/50 space-y-3 rounded-2xl p-4 text-sm">
      <div className="grid grid-cols-[6rem_1fr_auto] gap-4">
        <dt className="text-muted-foreground pt-0.5 text-xs">포맷</dt>
        <dd>
          <span className="font-medium">{format.title || format.name}</span>
          <span className="text-muted-foreground block">{format.about}</span>
        </dd>
        <dd>
          <Link
            href={formatUrl(format.name)}
            className="text-muted-foreground hover:text-foreground text-xs underline underline-offset-2"
          >
            포맷 보기
          </Link>
        </dd>
      </div>
    </dl>
  );
}
