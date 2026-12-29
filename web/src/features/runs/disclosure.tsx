/** Raw content that most people don't need to see, folded away under its title. */
export function Disclosure({
  title,
  content,
}: {
  title: string;
  content: unknown;
}) {
  const text =
    typeof content === "string" ? content : JSON.stringify(content, null, 2);
  return (
    <details className="text-xs">
      <summary className="cursor-pointer font-medium">{title}</summary>
      <pre className="bg-muted mt-1.5 max-h-96 overflow-auto rounded-md p-3 whitespace-pre-wrap">
        {text}
      </pre>
    </details>
  );
}
