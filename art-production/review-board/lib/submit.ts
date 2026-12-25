import fs from "node:fs";
import { getDb, getItem, type Kind } from "./db";
import { rel, safeResolve } from "./paths";

export interface Submission {
  asset_id: string;
  category: string;
  slot: string;
  kind: Kind;
  path: string;
  title?: string;
  asset_name?: string;
  thumb?: string;
  refs?: { label: string; path: string }[];
  media?: { label: string; path: string; kind: Kind }[];
  meta?: Record<string, unknown>;
  notes?: string;
  author: string;
  replaces?: string;
}

const KINDS: Kind[] = ["image", "model", "audio", "video"];

/** Register a candidate for the owner's review. It always lands in "to_review". */
export function submit(s: Submission) {
  for (const k of ["asset_id", "category", "slot", "kind", "path", "author"] as const) if (!s[k]) throw new Error(`missing ${k}`);
  if (!KINDS.includes(s.kind)) throw new Error(`kind must be one of ${KINDS.join(", ")}`);
  const files = [s.path, s.thumb, ...(s.refs ?? []).map((r) => r.path), ...(s.media ?? []).map((m) => m.path)].filter(Boolean) as string[];
  for (const f of files) {
    const abs = safeResolve(f);
    if (!abs || !fs.existsSync(abs)) throw new Error(`file not found or outside art-production/, assets/, website/public/: ${f}`);
  }
  const path = rel(safeResolve(s.path)!);
  const asset_id = s.asset_id.toUpperCase();
  const id = `${asset_id}|${s.slot}|${path}`;
  const db = getDb();
  if (getItem(id)) throw new Error(`already on the board: ${id}`);
  const now = new Date().toISOString();
  db.exec("BEGIN");
  db.prepare(
    `INSERT INTO items (id, asset_id, asset_name, category, slot, kind, title, path, thumb, media, refs, meta,
       pipeline_status, pipeline_notes, status, created_at, updated_at, present)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'submitted', ?, 'to_review', ?, ?, 1)`,
  ).run(id, asset_id, s.asset_name ?? asset_id, s.category, s.slot, s.kind, s.title ?? s.slot, path,
    s.thumb ?? (s.kind === "image" ? path : null), JSON.stringify(s.media ?? []), JSON.stringify(s.refs ?? []),
    JSON.stringify({ ...(s.meta ?? {}), submitted_by: s.author }), s.notes ?? "", now, now);
  db.prepare("INSERT INTO reviews (item_id, verdict, comment, author, at) VALUES (?, 'comment', ?, ?, ?)")
    .run(id, `Submitted${s.replaces ? ` to replace ${s.replaces}` : ""}.${s.notes ? " " + s.notes : ""}`, s.author, now);
  if (s.replaces && getItem(s.replaces))
    db.prepare("INSERT INTO reviews (item_id, verdict, comment, author, at) VALUES (?, 'comment', ?, ?, ?)")
      .run(s.replaces, `New version submitted: ${id}`, s.author, now);
  db.exec("COMMIT");
  return getItem(id);
}
