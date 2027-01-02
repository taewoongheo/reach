import { useQuery } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "@/lib/api-client";

export type FormatDetail = Schemas["FormatDetail"];
export type Format = FormatDetail["format"];

/** With their most watched videos, which change whenever posts are collected. */
export function useFormats() {
  return useQuery({
    queryKey: ["formats"],
    queryFn: () => unwrap(api.GET("/formats")),
  });
}
