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

export function isRendering(
  render: Pick<RenderView, "status"> | null | undefined,
) {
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

/**
 * The video to start editing from: what the server has now, not what an earlier visit left in the
 * cache. It is read once, because from then on the editor knows more than the server.
 */
export function useVideoToEdit(id: string) {
  return useQuery({
    queryKey: ["videos", id, "to-edit"],
    queryFn: () => fetchVideo(id),
    gcTime: 0,
    staleTime: Infinity,
  });
}

/** The mp4 files of a video, newest first. `expectMore` keeps asking until another one appears. */
export function useRenders(videoId: string, expectMore = false) {
  return useQuery({
    queryKey: ["videos", videoId, "renders"],
    queryFn: () =>
      unwrap(
        api.GET("/videos/{id}/renders", { params: { path: { id: videoId } } }),
      ),
    refetchInterval: (query: Query<RenderView[]>) =>
      (expectMore || isRendering(query.state.data?.[0])) && POLL_MS,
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
      Promise.all([
        queryClient.invalidateQueries({
          queryKey: ["videos", videoId, "renders"],
        }),
        // The canvas shows the newest mp4 of every run.
        queryClient.invalidateQueries({ queryKey: ["runs"] }),
      ]),
  });
}

export function renderFileUrl(renderId: string) {
  return `${API_URL}/renders/${renderId}/file`;
}
