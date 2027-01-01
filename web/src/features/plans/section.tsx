import type { ReactNode } from "react";

/** A result of one step, folded away because the script is what most people came for. */
export function Section({
  title,
  note,
  children,
}: {
  title: string;
  note: string;
  children: ReactNode;
}) {
  return (
    <details className="group border-t pt-4">
      <summary className="cursor-pointer text-sm">
        <span className="font-semibold">{title}</span>{" "}
        <span className="text-muted-foreground text-xs">{note}</span>
      </summary>
      <div className="mt-4">{children}</div>
    </details>
  );
}
