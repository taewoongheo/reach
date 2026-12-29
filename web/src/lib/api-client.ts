import createClient from "openapi-fetch";

import type { components, paths } from "@/lib/api";

export type Schemas = components["schemas"];

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const api = createClient<paths>({ baseUrl: API_URL });

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/** Turn an API answer into its data, or into an error a screen can show. */
export async function unwrap<Data>(
  request: Promise<{ data?: Data; error?: unknown; response: Response }>,
): Promise<Data> {
  const { data, error, response } = await request;
  if (response.ok) return data as Data;
  throw new ApiError(
    errorMessage(error) ?? `요청 실패 (${response.status})`,
    response.status,
  );
}

function errorMessage(error: unknown): string | null {
  if (typeof error !== "object" || error === null || !("detail" in error))
    return null;
  const { detail } = error;
  if (typeof detail === "string") return detail;
  // FastAPI lists every field that failed validation.
  if (Array.isArray(detail)) return detail.map((item) => item.msg).join(", ");
  return null;
}
