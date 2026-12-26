import fs from "node:fs";
import path from "node:path";
import { parse } from "smol-toml";
import { ART, REPO, rel } from "./paths";
import { getDb, type Kind, type Status } from "./db";

/** Asset categories under art-production/ that hold one folder per asset ID. */
const CATEGORIES = ["buildings", "characters", "vehicles", "concept-art", "ui", "materials", "library"];

/** Authored reference kinds (ChatGPT) and the brief slot each fills. Retired kinds are skipped. */
const REF_SLOTS: Record<string, [string, string]> = {
  con01: ["CON-01", "Concept sheet"],
  hero01: ["CON-02", "Hero view"],
  ort01: ["CON-03", "Orthographic views"],
  mat01: ["CON-04", "Material board"],
  parts01: ["CON-08", "Parts sheet"],
};
const RETIRED = /^(cad0\d|wire01|mass01)$/;

/** Local 2D jobs (qwen_edit.py) and the slot they propose. */
const LOCAL_SLOTS: Record<string, [string, string]> = {
  turnaround: ["CON-03", "Turnaround (local)"],
  parts: ["CON-08", "Parts sheet (local)"],
  line: ["CON-06", "Line drawing (local)"],
  tile: ["TEX-01", "Tileable texture (local)"],
};

const AUDIO = /\.(wav|ogg|mp3|flac)$/i;
const ID_HEADING = /^###\s+([A-Z]+(?:-[A-Z0-9]+)+)\s+[—–-]\s+(.+?)\s*$/gm;

function exists(p: string) {
  return fs.existsSync(p);
}

function newest(dir: string, re: RegExp): string | null {
  if (!exists(dir)) return null;
  const files = fs.readdirSync(dir).filter((f) => re.test(f)).sort();
  return files.length ? path.join(dir, files[files.length - 1]) : null;
}

function walk(dir: string, out: string[] = []): string[] {
  if (!exists(dir)) return out;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    if (e.name.startsWith(".") || e.name === "node_modules" || e.name === "superseded") continue;
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, out);
    else out.push(p);
  }
  return out;
}

/** Asset names from the docs: page titles of unit/building pages and "### ID — Name" headings. */
function assetNames(): Map<string, string> {
  const names = new Map<string, string>();
  for (const f of walk(path.join(REPO, "website", "content")).filter((f) => f.endsWith(".mdx"))) {
    const text = fs.readFileSync(f, "utf8");
    // One page per unit and building (units/<faction>/<name>.mdx): its title is the asset name.
    const title = text.match(/^title:\s*["']?(.+?)["']?\s*$/m)?.[1];
    const id = text.match(/\b([HO]-(?:DOM|CLN)-(?:UNIT|BLD)-\d\d)\b/)?.[1];
    if (title && id && /\/(units|buildings)\/(human-dominion|orc-clans)\/[^/]+\.mdx$/.test(f)) names.set(id, title);
    else for (const m of text.matchAll(ID_HEADING)) if (!names.has(m[1]) && !/reference art/i.test(m[2])) names.set(m[1], m[2].replace(/\s*\[!toc\]/, "").replace(/\s*[—–-].*$/, ""));
  }
  return names;
}

function readToml(p: string): Record<string, { status?: string; notes?: string }> {
  if (!exists(p)) return {};
  return parse(fs.readFileSync(p, "utf8")) as Record<string, { status?: string; notes?: string }>;
}

function readJson(p: string | null): Record<string, unknown> {
  if (!p || !exists(p)) return {};
  try {
    return JSON.parse(fs.readFileSync(p, "utf8"));
  } catch {
    return {};
  }
}

interface Found {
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
  initial: Status;
  seed_note?: string;
}

export function scan(): { found: number; added: number; gone: number } {
  const names = assetNames();
  const previews = path.join(REPO, "website", "public", "assets", "previews");
  const found: Found[] = [];

  for (const category of CATEGORIES) {
    const catDir = path.join(ART, category);
    if (!exists(catDir)) continue;
    const toml = readToml(path.join(catDir, "review-status.toml"));
    for (const e of fs.readdirSync(catDir, { withFileTypes: true })) {
      if (!e.isDirectory() || !/^[a-z]+(-[a-z0-9]+)+$/.test(e.name)) continue;
      const dir = path.join(catDir, e.name);
      const asset_id = e.name.toUpperCase();
      const asset_name = names.get(asset_id) ?? asset_id;
      const base = { asset_id, asset_name, category };
      const chat = path.join(dir, "chatgpt");
      const hero = newest(chat, /-hero01-1\.png$/);
      const ort = newest(chat, /-ort01-1\.png$/);
      const heroRefs = [hero && { label: "Hero (reference)", path: rel(hero) }, ort && { label: "Orthographic (reference)", path: rel(ort) }].filter(
        Boolean,
      ) as { label: string; path: string }[];

      // 1. Authored references, newest of each kind.
      const kinds = new Set(
        (exists(chat) ? fs.readdirSync(chat) : []).map((f) => f.match(/^\d{8}T\d{6}Z-([a-z0-9]+)-\d+\.png$/)?.[1]).filter(Boolean) as string[],
      );
      for (const k of kinds) {
        if (RETIRED.test(k)) continue;
        const first = newest(chat, new RegExp(`-${k}-1\\.png$`));
        if (!first) continue;
        const stamp = path.basename(first).replace(/-1\.png$/, "");
        // every variant of the newest batch (ChatGPT sometimes returns two): the owner picks one
        const variants = fs.readdirSync(chat).filter((f) => f.startsWith(stamp + "-") && /-\d+\.png$/.test(f)).sort();
        for (const v of variants) {
        const file = path.join(chat, v);
        const n = Number(v.match(/-(\d+)\.png$/)![1]);
        const [slot, baseTitle] = REF_SLOTS[k] ?? [k.toUpperCase(), k];
        const title = variants.length > 1 ? `${baseTitle} (variant ${n})` : baseTitle;
        const onDocs = n === 1 && exists(path.join(previews, e.name, `${k}.webp`));
        found.push({
          ...base,
          id: `${asset_id}|${slot}|${rel(file)}`,
          slot,
          kind: "image",
          title,
          path: rel(file),
          thumb: onDocs ? rel(path.join(previews, e.name, `${k}.webp`)) : rel(file),
          media: [],
          refs: k === "hero01" ? [] : heroRefs.filter((r) => r.path !== rel(file)),
          meta: { tool: "ChatGPT", provenance: rel(path.join(chat, stamp + ".json")) },
          pipeline_status: "",
          pipeline_notes: "",
          initial: onDocs ? "approved" : "to_review",
          seed_note: onDocs ? "Seeded as approved: already on the docs pages, approved before the board existed." : undefined,
        });
        }
      }

      // 2. Game-ready model with its report and review sheet.
      const glb = path.join(dir, "blender", `${e.name}_ai.glb`);
      if (exists(glb)) {
        const report = readJson(path.join(dir, "blender", `${e.name}_ai.json`));
        const sheet = path.join(previews, e.name, "ai-review.webp");
        const poster = path.join(previews, e.name, "ai.webp");
        const lod1 = path.join(dir, "blender", `${e.name}_ai_lod1.glb`);
        const t = toml[asset_id] ?? {};
        const pipe = t.status ?? "";
        found.push({
          ...base,
          id: `${asset_id}|MOD-02|${rel(glb)}`,
          slot: "MOD-02",
          kind: "model",
          title: "Game-ready model",
          path: rel(glb),
          thumb: exists(poster) ? rel(poster) : exists(sheet) ? rel(sheet) : null,
          media: [
            ...(exists(sheet) ? [{ label: "Review sheet", path: rel(sheet), kind: "image" as Kind }] : []),
            ...(exists(lod1) ? [{ label: "LOD1", path: rel(lod1), kind: "model" as Kind }] : []),
          ],
          refs: heroRefs,
          meta: {
            triangles: report.tris,
            lod1_triangles: report.lod1_tris,
            size_m: report.dims,
            footprint_m: report.footprint,
            hero_fit_iou: (report.fit as { iou?: number } | undefined)?.iou,
            mesh_qa_fails: report.meshqa_fails,
            source: report.source ? rel(String(report.source)) : undefined,
          },
          pipeline_status: pipe,
          pipeline_notes: t.notes ?? "",
          initial: pipe === "approved" ? "approved" : pipe === "rejected" ? "rejected" : "to_review",
        });
      }

      // 3. Local 2D outputs (ComfyUI, Qwen-Image).
      const local = path.join(dir, "comfyui2d");
      if (exists(local)) {
        for (const f of fs.readdirSync(local).filter((f) => f.endsWith(".png")).sort()) {
          const job = f.match(/-([a-z]+)\.png$/)?.[1] ?? "image";
          const [slot, title] = LOCAL_SLOTS[job] ?? ["LOCAL", job];
          const p = path.join(local, f);
          found.push({
            ...base,
            id: `${asset_id}|${slot}|${rel(p)}`,
            slot,
            kind: "image",
            title,
            path: rel(p),
            thumb: rel(p),
            media: [],
            refs: heroRefs,
            meta: { tool: "ComfyUI, Qwen-Image 2.1", provenance: rel(p.replace(/\.png$/, ".json")) },
            pipeline_status: "",
            pipeline_notes: "",
            initial: "to_review",
          });
        }
      }
    }
  }

  // 4. Audio anywhere under art-production/audio and assets/audio.
  for (const root of [path.join(ART, "audio"), path.join(REPO, "assets", "audio")]) {
    for (const f of walk(root).filter((f) => AUDIO.test(f))) {
      const name = path.basename(f).replace(AUDIO, "");
      const event = name.split("-")[0]; // generated clips are <event>-<stamp>-s<seed>
      found.push({
        id: `AUDIO|${rel(f)}`,
        asset_id: event.toUpperCase(),
        asset_name: event.replaceAll("_", " "),
        category: "audio",
        slot: "AUDIO",
        kind: "audio",
        title: name,
        path: rel(f),
        thumb: null,
        media: [],
        refs: [],
        meta: { folder: rel(path.dirname(f)) },
        pipeline_status: "",
        pipeline_notes: "",
        initial: f.includes(`${path.sep}assets${path.sep}`) ? "approved" : "to_review",
      });
    }
  }

  const db = getDb();
  const now = new Date().toISOString();
  const has = db.prepare("SELECT 1 FROM items WHERE id = ?");
  const insert = db.prepare(
    `INSERT INTO items (id, asset_id, asset_name, category, slot, kind, title, path, thumb, media, refs, meta,
       pipeline_status, pipeline_notes, status, created_at, updated_at, present)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)`,
  );
  const update = db.prepare(
    `UPDATE items SET asset_name = ?, title = ?, thumb = ?, media = ?, refs = ?, meta = ?,
       pipeline_status = ?, pipeline_notes = ?, present = 1 WHERE id = ?`,
  );
  const seed = db.prepare("INSERT INTO reviews (item_id, verdict, comment, at) VALUES (?, ?, ?, ?)");
  let added = 0;
  db.exec("BEGIN");
  db.exec("UPDATE items SET present = 0");
  for (const f of found) {
    const j = [JSON.stringify(f.media), JSON.stringify(f.refs), JSON.stringify(f.meta)] as const;
    if (has.get(f.id)) {
      update.run(f.asset_name, f.title, f.thumb, ...j, f.pipeline_status, f.pipeline_notes, f.id);
    } else {
      insert.run(f.id, f.asset_id, f.asset_name, f.category, f.slot, f.kind, f.title, f.path, f.thumb, ...j,
        f.pipeline_status, f.pipeline_notes, f.initial, now, now);
      if (f.seed_note) seed.run(f.id, f.initial, f.seed_note, now);
      added++;
    }
  }
  // keep, while their file is on disk: agent submissions (the scan does not find them) and earlier
  // versions that already have a verdict (a newer batch must not hide what the owner judged)
  const submitted = db.prepare(
    "SELECT id, path FROM items WHERE present = 0 AND (pipeline_status = 'submitted' OR status != 'to_review')",
  ).all() as { id: string; path: string }[];
  const keep = db.prepare("UPDATE items SET present = 1 WHERE id = ?");
  for (const s of submitted) if (exists(path.join(REPO, s.path))) keep.run(s.id);
  db.exec("COMMIT");
  const gone = Number((db.prepare("SELECT COUNT(*) AS n FROM items WHERE present = 0").get() as { n: number }).n);
  return { found: found.length, added, gone };
}
