"use client";

import { ModelViewer } from "@/components/model-viewer";

export const fileUrl = (p: string) => `/api/file?p=${encodeURIComponent(p)}`;

export function Media({ path, kind, poster }: { path: string; kind: string; poster?: string | null }) {
  if (kind === "model") return <ModelViewer src={fileUrl(path)} poster={poster ? fileUrl(poster) : null} />;
  if (kind === "audio")
    return (
      <div className="flex h-full flex-col items-center justify-center gap-4">
        <p className="font-mono text-xs text-muted-foreground">{path.split("/").pop()}</p>
        <audio controls src={fileUrl(path)} className="w-full max-w-xl" />
      </div>
    );
  if (kind === "video") return <video controls src={fileUrl(path)} className="h-full w-full object-contain" />;
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={fileUrl(path)} alt={path} className="h-full w-full object-contain" />;
}
