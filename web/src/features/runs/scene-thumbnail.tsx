import { API_URL } from "@/lib/api-client";

/** A cut-out character, small. Put it on the colour of the room, because it is see-through. */
export function SceneThumbnail({ assetId }: { assetId: string }) {
  return (
    // The server already makes it small, so there is nothing left for next/image to do.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={`${API_URL}/assets/${assetId}/thumbnail`}
      alt=""
      loading="lazy"
      draggable={false}
      className="absolute inset-0 size-full object-contain"
    />
  );
}
