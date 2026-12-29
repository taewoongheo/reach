import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import { dayOf } from "./days";
import {
  EXAMPLE_URLS,
  PLATFORM_LABELS,
  PLATFORMS,
  type Platform,
} from "./platforms";
import { useAddPosts } from "./queries";

/** The places a content was posted to, all at once: one address for each platform. */
export function PublishForm({
  contentId,
  posted,
  onPublished,
}: {
  contentId: string;
  /** The platforms that are already written down. */
  posted: Platform[];
  onPublished?: () => void;
}) {
  const [urls, setUrls] = useState<Partial<Record<Platform, string>>>({});
  const addPosts = useAddPosts(contentId);

  const left = PLATFORMS.filter((platform) => !posted.includes(platform));
  const links = left.flatMap((platform) => {
    const url = urls[platform]?.trim();
    return url ? [{ platform, url }] : [];
  });
  if (left.length === 0) return null;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const published_on = String(
      new FormData(event.currentTarget).get("published_on"),
    );
    addPosts.mutate({ published_on, links }, { onSuccess: onPublished });
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {left.map((platform) => (
        <label key={platform} className="block space-y-1.5">
          <span className="text-sm font-medium">
            {PLATFORM_LABELS[platform]}
          </span>
          <Input
            type="url"
            placeholder={EXAMPLE_URLS[platform]}
            value={urls[platform] ?? ""}
            onChange={(event) =>
              setUrls({ ...urls, [platform]: event.target.value })
            }
          />
        </label>
      ))}
      <label className="block space-y-1.5">
        <span className="block text-sm font-medium">올린 날</span>
        <Input
          name="published_on"
          type="date"
          defaultValue={dayOf(new Date())}
          required
          className="w-44"
        />
      </label>
      {addPosts.error && (
        <p role="alert" className="text-destructive text-sm">
          {addPosts.error.message}
        </p>
      )}
      <Button type="submit" disabled={links.length === 0 || addPosts.isPending}>
        {links.length > 1 ? `${links.length}곳에 게시함` : "게시함"}
      </Button>
    </form>
  );
}
