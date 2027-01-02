"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { cn } from "@/lib/utils";

import { FormatView } from "./format-view";
import { useFormats } from "./queries";
import { formatUrl } from "./url";

/** Every format, and what the open one is made of. */
export function Formats() {
  const { data: formats, error } = useFormats();
  const openName = useSearchParams().get("name") ?? formats?.[0]?.format.name;
  const open = formats?.find(({ format }) => format.name === openName);

  return (
    <div className="flex h-svh">
      <aside className="flex w-80 shrink-0 flex-col overflow-y-auto border-r">
        <header className="border-b px-5 pt-7 pb-5">
          <h1 className="text-xl font-semibold tracking-tight">포맷</h1>
          <p className="text-muted-foreground mt-1 text-sm">
            대본의 틀입니다. 어떤 주제를 고르고, 무엇을 어떤 순서로 말할지
            정합니다.
          </p>
        </header>
        {error && (
          <p role="alert" className="text-destructive p-5 text-sm">
            불러오지 못했습니다: {error.message}
          </p>
        )}
        {formats?.length === 0 && (
          <p className="text-muted-foreground p-5 text-sm">
            저장된 포맷이 없습니다.
          </p>
        )}
        <ol aria-label="포맷 목록" className="divide-y">
          {formats?.map(({ format }) => (
            <li key={format.name}>
              <Link
                href={formatUrl(format.name)}
                aria-current={format.name === openName ? "page" : undefined}
                className={cn(
                  "hover:bg-muted/50 block px-5 py-3",
                  format.name === openName && "bg-muted",
                )}
              >
                <span className="block text-sm font-medium">
                  {format.title || format.name}
                </span>
                <span className="text-muted-foreground mt-1 block text-xs">
                  {format.slots.map(({ title }) => title).join(" → ")}
                </span>
              </Link>
            </li>
          ))}
        </ol>
      </aside>
      <div className="min-w-0 flex-1 overflow-y-auto">
        {open && <FormatView key={open.format.name} detail={open} />}
      </div>
    </div>
  );
}
