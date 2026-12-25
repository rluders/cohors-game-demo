import { connection } from "next/server";
import { getItem, history, type Status } from "@/lib/db";
import { setVerdict } from "@/lib/verdict";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, ctx: Ctx) {
  await connection();
  const id = decodeURIComponent((await ctx.params).id);
  const item = getItem(id);
  if (!item) return Response.json({ error: "not found" }, { status: 404 });
  return Response.json({ item, history: history(id) });
}

/** The owner's verdict. Requires actor "owner": agents are refused. */
export async function POST(req: Request, ctx: Ctx) {
  const id = decodeURIComponent((await ctx.params).id);
  const { verdict, comment, actor } = (await req.json()) as { verdict: Status; comment?: string; actor?: string };
  try {
    const item = setVerdict(id, verdict, comment ?? "", actor ?? "");
    return Response.json({ item, history: history(id) });
  } catch (e) {
    const msg = (e as Error).message;
    return Response.json({ error: msg }, { status: msg.startsWith("only the owner") ? 403 : 400 });
  }
}
