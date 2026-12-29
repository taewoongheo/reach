import type { Post } from "./queries";

export type Platform = Post["platform"];

export const PLATFORM_LABELS: Record<Platform, string> = {
  tiktok: "TikTok",
  youtube: "YouTube Shorts",
  instagram: "Instagram Reels",
};

export const PLATFORMS = Object.keys(PLATFORM_LABELS) as Platform[];

/** What the address of a video looks like there. */
export const EXAMPLE_URLS: Record<Platform, string> = {
  tiktok: "https://www.tiktok.com/@…/video/…",
  youtube: "https://www.youtube.com/shorts/…",
  instagram: "https://www.instagram.com/reel/…",
};
