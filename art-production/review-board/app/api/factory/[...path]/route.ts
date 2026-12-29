import { connection } from "next/server";
import { factoryRoute } from "@/lib/factory";

type Ctx = { params: Promise<{ path: string[] }> };

const DOWN = "The asset factory is not running. Start it: cd art-production/pipeline && uv run python -m factory serve";

/** Passes an allowed request to the factory service, and its answer (or event stream) back. */
async function pass(req: Request, ctx: Ctx) {
  await connection();
  const url = factoryRoute(req.method, (await ctx.params).path.map(decodeURIComponent).join("/"));
  if (!url) return Response.json({ error: "no such factory route" }, { status: 404 });
  // A page of another site can post plain text here without asking; it cannot post JSON or fake this header.
  const site = req.headers.get("sec-fetch-site");
  if (req.method === "POST" && site && site !== "same-origin" && site !== "none")
    return Response.json({ error: "only this board may start factory work" }, { status: 403 });
  try {
    const r = await fetch(url, {
      method: req.method,
      headers: { "Content-Type": "application/json" },
      body: req.method === "POST" ? await req.text() : undefined,
      signal: req.signal,
      cache: "no-store",
    });
    return new Response(r.body, {
      status: r.status,
      headers: { "Content-Type": r.headers.get("content-type") ?? "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return Response.json({ error: DOWN }, { status: 503 });
  }
}

export { pass as GET, pass as POST };
