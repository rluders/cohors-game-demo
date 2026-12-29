import fs from "node:fs";
import path from "node:path";
import { ART } from "./paths";
import { getDb, getItem, STATUSES, type Status } from "./db";
import { tellFactory } from "./factory";

const OWNER: Record<Status, string> = {
  to_review: "",
  changes_requested: "changes-requested",
  approved: "approved",
  rejected: "rejected",
};

function q(s: string) {
  return JSON.stringify(s); // a TOML basic string is a JSON string for our content
}

/** Write the owner's verdict on a model into <category>/review-status.toml, keeping comments and order. */
function syncToml(category: string, assetId: string, verdict: Status, comment: string) {
  const file = path.join(ART, category, "review-status.toml");
  if (!fs.existsSync(file)) return;
  const lines = fs.readFileSync(file, "utf8").split("\n");
  let start = lines.findIndex((l) => l.trim() === `[${assetId}]`);
  if (start < 0) {
    lines.push("", `[${assetId}]`, `status = "candidate"`);
    start = lines.length - 2;
  }
  let end = lines.findIndex((l, i) => i > start && /^\s*\[/.test(l));
  if (end < 0) end = lines.length;
  while (end > start + 1 && lines[end - 1].trim() === "") end--;
  const body = lines.slice(start + 1, end).filter((l) => !/^\s*(owner|owner_comment)\s*=/.test(l));
  const si = body.findIndex((l) => /^\s*status\s*=/.test(l));
  const cur = si >= 0 ? body[si].match(/=\s*"(.*)"/)?.[1] ?? "" : "";
  const status = verdict === "approved" ? "approved" : cur === "approved" ? "candidate" : cur;
  if (si >= 0) body[si] = `status = ${q(status)}`;
  else body.unshift(`status = ${q(status)}`);
  if (OWNER[verdict]) body.push(`owner = ${q(OWNER[verdict])}`);
  if (OWNER[verdict] && comment) body.push(`owner_comment = ${q(comment)}`);
  lines.splice(start + 1, end - start - 1, ...body);
  fs.writeFileSync(file, lines.join("\n"));
}

export const CRITIC = "art-critic";

/**
 * The owner's verdict from the UI (actor "owner"), or one of the art critic (skill cohors-art-critique). The owner lets the
 * critic decide on versions of the asset factory only. It signs with its own name and never changes a verdict of the owner.
 */
export function setVerdict(id: string, verdict: Status, comment: string, actor: string) {
  if (actor !== "owner" && actor !== CRITIC) throw new Error("only the owner and the art critic give verdicts; agents may comment or submit candidates");
  if (!STATUSES.includes(verdict)) throw new Error(`unknown verdict ${verdict}`);
  const item = getItem(id);
  if (!item) throw new Error("item not found");
  if (verdict === "changes_requested" && !comment.trim()) throw new Error("say what needs to change");
  const db = getDb();
  if (actor === CRITIC) {
    if (!item.meta.factory_version) throw new Error("the art critic decides on factory versions only; comment on this item instead");
    if (!comment.trim()) throw new Error("the art critic must say why");
    const last = db.prepare("SELECT author FROM reviews WHERE item_id = ? AND verdict IN ('approved', 'changes_requested', 'rejected', 'to_review') ORDER BY id DESC LIMIT 1").get(id) as { author: string } | undefined;
    if (item.status !== "to_review" && last?.author === "owner") throw new Error("the owner has decided on this version; comment instead");
  }
  const now = new Date().toISOString();
  db.exec("BEGIN");
  db.prepare("UPDATE items SET status = ?, updated_at = ? WHERE id = ?").run(verdict, now, id);
  db.prepare("INSERT INTO reviews (item_id, verdict, comment, author, at) VALUES (?, ?, ?, ?, ?)").run(id, verdict, comment.trim(), actor, now);
  db.exec("COMMIT");
  // Only the game-ready model stands for the whole asset. Models of single production stages do not.
  if (actor === "owner" && item.kind === "model" && item.slot === "MOD-02") syncToml(item.category, item.asset_id, verdict, comment.trim());
  if (item.meta.factory_version) tellFactory(id);
  return getItem(id);
}

/** A note on an item without changing its status, from an agent or the owner. */
export function addComment(id: string, comment: string, author: string) {
  if (!getItem(id)) throw new Error("item not found");
  if (!comment.trim()) throw new Error("empty comment");
  if (!author.trim()) throw new Error("say who you are (author)");
  getDb()
    .prepare("INSERT INTO reviews (item_id, verdict, comment, author, at) VALUES (?, 'comment', ?, ?, ?)")
    .run(id, comment.trim(), author.trim().slice(0, 80), new Date().toISOString());
  return getItem(id);
}
