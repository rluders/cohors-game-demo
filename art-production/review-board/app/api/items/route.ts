import { connection } from "next/server";
import { listItems } from "@/lib/db";
import { scan } from "@/lib/scan";
import { submit, type Submission } from "@/lib/submit";

/** List items. Optional filters: ?status=&category=&asset=&kind= */
export async function GET(req: Request) {
  await connection(); // always read the database at request time
  const q = new URL(req.url).searchParams;
  const filter = { status: q.get("status") ?? undefined, category: q.get("category") ?? undefined, asset: q.get("asset") ?? undefined, kind: q.get("kind") ?? undefined };
  let items = listItems(filter);
  if (items.length === 0 && listItems().length === 0) {
    scan();
    items = listItems(filter);
  }
  return Response.json({ items });
}

/** Submit a new candidate for review (agents and scripts). It always starts in "to_review". */
export async function POST(req: Request) {
  try {
    const item = submit((await req.json()) as Submission);
    return Response.json({ item }, { status: 201 });
  } catch (e) {
    return Response.json({ error: (e as Error).message }, { status: 400 });
  }
}
