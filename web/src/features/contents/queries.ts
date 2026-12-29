import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "@/lib/api-client";

export type Content = Schemas["Content"];
export type NewContent = Schemas["NewContent"];
export type ContentChanges = Schemas["ContentChanges"];
export type NewPosts = Schemas["NewPosts"];
export type Post = Schemas["Post"];
export type PostChanges = Schemas["PostChanges"];

export function useContents(start: string, end: string) {
  return useQuery({
    queryKey: ["contents", start, end],
    queryFn: () =>
      unwrap(api.GET("/contents", { params: { query: { start, end } } })),
    placeholderData: keepPreviousData,
  });
}

export function useUndatedContents() {
  return useQuery({
    queryKey: ["contents", "undated"],
    queryFn: () => unwrap(api.GET("/contents/undated")),
  });
}

export function useCreateContent() {
  return useContentMutation((body: NewContent) =>
    unwrap(api.POST("/contents", { body })),
  );
}

export function useChangeContent() {
  return useContentMutation(
    ({ id, changes }: { id: string; changes: ContentChanges }) =>
      unwrap(
        api.PATCH("/contents/{id}", {
          params: { path: { id } },
          body: changes,
        }),
      ),
  );
}

export function useDeleteContent() {
  return useContentMutation((id: string) =>
    unwrap(api.DELETE("/contents/{id}", { params: { path: { id } } })),
  );
}

export function useStartRun() {
  return useContentMutation((id: string) =>
    unwrap(api.POST("/contents/{id}/runs", { params: { path: { id } } })),
  );
}

export function useAddPosts(contentId: string) {
  return useContentMutation((body: NewPosts) =>
    unwrap(
      api.POST("/contents/{id}/posts", {
        params: { path: { id: contentId } },
        body,
      }),
    ),
  );
}

export function useChangePost(id: string) {
  return useContentMutation((body: PostChanges) =>
    unwrap(api.PATCH("/posts/{id}", { params: { path: { id } }, body })),
  );
}

export function useDeletePost(id: string) {
  return useContentMutation(() =>
    unwrap(api.DELETE("/posts/{id}", { params: { path: { id } } })),
  );
}

/** A change can move a content from one list to another, so all of them are read again. */
function useContentMutation<Input, Output>(
  mutationFn: (input: Input) => Promise<Output>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    // Returned, so the mutation is over only when the lists show the change.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["contents"] }),
        // The canvas shows only what is not posted yet.
        queryClient.invalidateQueries({ queryKey: ["runs"] }),
      ]),
  });
}
