import fs from "node:fs";
import path from "node:path";
import { MIME, safeResolve } from "@/lib/paths";

/** Serves files from art-production/, assets/ and website/public/ only, with range support for audio and video. */
export async function GET(req: Request) {
  const p = new URL(req.url).searchParams.get("p") ?? "";
  const abs = safeResolve(p);
  if (!abs || !fs.existsSync(abs) || !fs.statSync(abs).isFile()) return new Response("not found", { status: 404 });
  const size = fs.statSync(abs).size;
  const type = MIME[path.extname(abs).toLowerCase()] ?? "application/octet-stream";
  const range = req.headers.get("range")?.match(/bytes=(\d*)-(\d*)/);
  if (range) {
    const start = range[1] ? Number(range[1]) : 0;
    const end = range[2] ? Number(range[2]) : size - 1;
    const buf = await fs.promises.readFile(abs).then((b) => b.subarray(start, end + 1));
    return new Response(new Uint8Array(buf), {
      status: 206,
      headers: { "Content-Type": type, "Content-Range": `bytes ${start}-${end}/${size}`, "Accept-Ranges": "bytes", "Content-Length": String(end - start + 1) },
    });
  }
  return new Response(new Uint8Array(await fs.promises.readFile(abs)), {
    headers: { "Content-Type": type, "Content-Length": String(size), "Accept-Ranges": "bytes", "Cache-Control": "private, max-age=60" },
  });
}
