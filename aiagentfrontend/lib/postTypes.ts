// What a post can be. The user always picks one of these: before making it, and again when it is sent for approval.
export type PostType = "image" | "carousel" | "reel" | "short" | "video" | "post";

export const POST_TYPES: { key: PostType; label: string; note: string }[] = [
  { key: "image", label: "Single image", note: "One picture" },
  { key: "carousel", label: "Carousel", note: "2 to 5 pictures to swipe" },
  { key: "reel", label: "Reel", note: "Vertical video" },
  { key: "short", label: "YouTube Short", note: "Vertical video" },
  { key: "video", label: "Video", note: "Square or wide video" },
  { key: "post", label: "Images and video", note: "Both in one post" },
];
export const isPostType = (k?: string | null): k is PostType => POST_TYPES.some((t) => t.key === k);
export const postTypeLabel = (k?: string | null) => POST_TYPES.find((t) => t.key === k)?.label ?? "";

/** The types that fit what the user selected. Pictures can also become a Reel or a Short (the app makes a video of them). */
export function typesFor(images: number, video: boolean): PostType[] {
  if (video) return images ? ["post"] : ["reel", "short", "video"];
  return images ? [images > 1 ? "carousel" : "image", "reel", "short"] : ["post"];
}
