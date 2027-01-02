import { useQuery } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "@/lib/api-client";

export type FormatDetail = Schemas["FormatDetail"];
export type Format = FormatDetail["format"];

/** They change only when someone writes them to the database again. */
export function useFormats() {
  return useQuery({
    queryKey: ["formats"],
    queryFn: () => unwrap(api.GET("/formats")),
    staleTime: Infinity,
  });
}
