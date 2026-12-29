import { DatabaseSync } from "node:sqlite";
import fs from "node:fs";
import path from "node:path";

export type Status = "to_review" | "changes_requested" | "approved" | "rejected";
export const STATUSES: Status[] = ["to_review", "changes_requested", "approved", "rejected"];
export type Kind = "image" | "model" | "audio" | "video";

export interface Item {
  id: string;
  asset_id: string;
  asset_name: string;
  category: string;
  slot: string;
  kind: Kind;
  title: string;
  path: string;
  thumb: string | null;
  media: { label: string; path: string; kind: Kind }[];
  refs: { label: string; path: string }[];
  meta: Record<string, unknown>;
  pipeline_status: string;
  pipeline_notes: string;
  status: Status;
  created_at: string;
  updated_at: string;
  present: number;
}

export interface Review {
  id: number;
  item_id: string;
  verdict: Status | "comment";
  comment: string;
  author: string;
  at: string;
}

/** REVIEW_BOARD_DB points tests at a database of their own. */
const DB_PATH = process.env.REVIEW_BOARD_DB ?? path.join(process.cwd(), "data", "review.db");

let db: DatabaseSync | null = null;

export function getDb(): DatabaseSync {
  if (db) return db;
  fs.mkdirSync(path.dirname(DB_PATH), { recursive: true });
  db = new DatabaseSync(DB_PATH);
  db.exec(`
    PRAGMA journal_mode = WAL;
    CREATE TABLE IF NOT EXISTS items (
      id TEXT PRIMARY KEY,
      asset_id TEXT NOT NULL,
      asset_name TEXT NOT NULL,
      category TEXT NOT NULL,
      slot TEXT NOT NULL,
      kind TEXT NOT NULL,
      title TEXT NOT NULL,
      path TEXT NOT NULL,
      thumb TEXT,
      media TEXT NOT NULL DEFAULT '[]',
      refs TEXT NOT NULL DEFAULT '[]',
      meta TEXT NOT NULL DEFAULT '{}',
      pipeline_status TEXT NOT NULL DEFAULT '',
      pipeline_notes TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL DEFAULT 'to_review',
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL,
      present INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS reviews (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      item_id TEXT NOT NULL REFERENCES items(id),
      verdict TEXT NOT NULL,
      comment TEXT NOT NULL DEFAULT '',
      at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS reviews_item ON reviews(item_id);
  `);
  const cols = db.prepare("PRAGMA table_info(reviews)").all() as { name: string }[];
  if (!cols.some((c) => c.name === "author")) db.exec("ALTER TABLE reviews ADD COLUMN author TEXT NOT NULL DEFAULT 'owner'");
  return db;
}

type Row = Record<string, unknown>;

export function toItem(r: Row): Item {
  return {
    ...(r as unknown as Item),
    media: JSON.parse(String(r.media)),
    refs: JSON.parse(String(r.refs)),
    meta: JSON.parse(String(r.meta)),
  };
}

export interface Filter {
  status?: string;
  category?: string;
  asset?: string;
  kind?: string;
}

export function listItems(f: Filter = {}): (Item & { last_comment: string | null; reviews: number })[] {
  const where = ["i.present = 1"];
  const args: string[] = [];
  for (const [col, v] of [["status", f.status], ["category", f.category], ["asset_id", f.asset?.toUpperCase()], ["kind", f.kind]] as const) {
    if (v) {
      where.push(`i.${col} = ?`);
      args.push(v);
    }
  }
  const rows = getDb()
    .prepare(
      `SELECT i.*,
         (SELECT comment FROM reviews r WHERE r.item_id = i.id AND r.comment <> '' ORDER BY r.id DESC LIMIT 1) AS last_comment,
         (SELECT COUNT(*) FROM reviews r WHERE r.item_id = i.id) AS reviews
       FROM items i WHERE ${where.join(" AND ")}
       ORDER BY i.category, i.asset_id, i.slot, i.created_at DESC`,
    )
    .all(...args) as Row[];
  return rows.map((r) => ({ ...toItem(r), last_comment: (r.last_comment as string) ?? null, reviews: Number(r.reviews) }));
}

export function getItem(id: string): Item | null {
  const r = getDb().prepare("SELECT * FROM items WHERE id = ?").get(id) as Row | undefined;
  return r ? toItem(r) : null;
}

export function history(id: string): Review[] {
  return getDb().prepare("SELECT * FROM reviews WHERE item_id = ? ORDER BY id DESC").all(id) as unknown as Review[];
}
