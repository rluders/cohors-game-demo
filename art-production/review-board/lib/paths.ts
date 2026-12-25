import path from "node:path";

/** Repository root: the app lives in art-production/review-board. */
export const REPO = path.resolve(process.cwd(), "..", "..");
export const ART = path.join(REPO, "art-production");

/** Folders the board may read files from. Everything else is refused. */
const ALLOWED = ["art-production", "assets", "website/public"].map((p) => path.join(REPO, p) + path.sep);

/** Resolve a repo-relative path and refuse anything outside the allowed folders. */
export function safeResolve(rel: string): string | null {
  const abs = path.resolve(REPO, rel);
  if (!ALLOWED.some((root) => abs.startsWith(root))) return null;
  if (abs.includes(`${path.sep}node_modules${path.sep}`)) return null;
  return abs;
}

export function rel(abs: string): string {
  return path.relative(REPO, abs).split(path.sep).join("/");
}

export const MIME: Record<string, string> = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".svg": "image/svg+xml",
  ".glb": "model/gltf-binary",
  ".gltf": "model/gltf+json",
  ".wav": "audio/wav",
  ".ogg": "audio/ogg",
  ".mp3": "audio/mpeg",
  ".flac": "audio/flac",
  ".mp4": "video/mp4",
  ".webm": "video/webm",
  ".json": "application/json",
};
