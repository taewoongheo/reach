import {
  useMutation,
  useQuery,
  useQueryClient,
  type Query,
} from "@tanstack/react-query";

import { api, API_URL, unwrap, type Schemas } from "@/lib/api-client";

import type { VideoDocument } from "./document";

export type RenderView = Schemas["RenderView"];
export type Video = Omit<Schemas["VideoView"], "document"> & {
  document: VideoDocument;
};

const POLL_MS = 1000;

export function isRendering(render: RenderView | undefined) {
  return render?.status === "queued" || render?.status === "running";
}

export async function fetchVideo(id: string) {
  const video = await unwrap(
    api.GET("/videos/{id}", { params: { path: { id } } }),
  );
  return video as Video;
}

export function useVideo(id: string) {
  return useQuery({
    queryKey: ["videos", id],
    queryFn: () => fetchVideo(id),
  });
}

/** The mp4 files of a video, newest first. */
export function useRenders(videoId: string) {
  return useQuery({
    queryKey: ["videos", videoId, "renders"],
    queryFn: () =>
      unwrap(
        api.GET("/videos/{id}/renders", { params: { path: { id: videoId } } }),
      ),
    refetchInterval: (query: Query<RenderView[]>) =>
      isRendering(query.state.data?.[0]) && POLL_MS,
  });
}

export function useCreateRender(videoId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/videos/{id}/renders", { params: { path: { id: videoId } } }),
      ),
    onSettled: () =>
      queryClient.invalidateQueries({
        queryKey: ["videos", videoId, "renders"],
      }),
  });
}

export function renderFileUrl(render: RenderView) {
  return `${API_URL}/renders/${render.id}/file`;
}
