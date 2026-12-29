import type { Status } from "@/lib/db";

export interface Check { name: string; ok: boolean; value: string; limit?: string; level?: "error" | "warning" }
export interface Version {
  id: string; asset: string; stage: string; n: number; dir: string; files: Record<string, string>; status: Status;
  parents: Record<string, string>; params: Record<string, unknown>; item: string | null; comment: string; bytes: number; created: string;
  report: { checks?: Check[]; stats?: Record<string, unknown>; notes?: string[]; seconds?: number; models?: string[]; seeds?: Record<string, number> };
  stale: boolean; stale_because: string[]; provisional: boolean; waiting_for: string[];
}
export interface Job {
  id: number; asset: string; stage: string; state: "queued" | "running" | "done" | "failed" | "cancelled"; params: Record<string, unknown>;
  progress: number; message: string; error: string; version: string | null; attempt: number; peaks: Record<string, number>; created: string;
}
/** Generation settings that are kept, and whose they are: the asset ID, the category, or nobody's (the defaults). */
export interface Recipe { settings: Record<string, number | string>; from: string | null }
export interface Asset {
  route: string[]; method: string; recipes: Record<"generate" | "weapon", Recipe>;
  id: string; name: string; category: string; state: string; run_ahead: number; auto_advance: number; bytes: number; folder: string;
  profile: Record<string, unknown>; versions: Version[]; jobs: Job[]; pending: string[];
}
export interface AssetRow {
  id: string; name: string; category: string; state: string; pending: number; job: Job | null; version: string | null; thumb: string | null; failed_checks: number;
}
export interface Stage { id: string; title: string; needs: string[]; optional: string[]; corrects: boolean }
export interface Setup {
  stages: Stage[];
  generate: { methods: Record<string, string>; defaults: Record<string, number | string>; limits: Record<string, [number, number]> };
}
export interface Diagnostics {
  machine: Record<string, number>; blocked_by: string[]; limits: Record<string, number>;
  comfyui: { running: boolean; comfyui?: string; pytorch?: string; device?: string; can_start?: boolean; started_by_factory?: boolean };
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(`/api/factory/${path}`, body === undefined ? { cache: "no-store" } : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const d = await r.json();
  if (!r.ok) throw new Error(d.error ?? `error ${r.status}`);
  return d as T;
}
