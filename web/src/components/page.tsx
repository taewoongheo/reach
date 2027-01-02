import type { ReactNode } from "react";

/** A page with a title and room around it. Those that fill the window, like the canvas, do without.
 *
 * The room belongs to the page and not to the layout: Next.js keeps the page before this one in
 * the document, hidden, so the layout can't tell from what is in it which page is shown.
 */
export function Page({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <div className="px-8 py-7">
      <header className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        <p className="text-muted-foreground mt-1 text-sm">{description}</p>
      </header>
      {children}
    </div>
  );
}
