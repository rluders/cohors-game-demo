import { history } from "@/lib/db";
import { addComment } from "@/lib/verdict";

/** Add a note without changing the status: { "comment": "...", "author": "agent-name" }. */
export async function POST(req: Request, ctx: { params: Promise<{ id: string }> }) {
  const id = decodeURIComponent((await ctx.params).id);
  const { comment, author } = (await req.json()) as { comment?: string; author?: string };
  try {
    const item = addComment(id, comment ?? "", author ?? "");
    return Response.json({ item, history: history(id) }, { status: 201 });
  } catch (e) {
    return Response.json({ error: (e as Error).message }, { status: 400 });
  }
}
