"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Check, ChevronRight, CircleAlert, CircleCheck, Cpu, Loader2, Pin, Play, Plus, RotateCcw, Settings2, Trash2, Undo2, Upload } from "lucide-react";
import { AppHeader } from "@/components/app-header";
import { fileUrl } from "@/components/media";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import type { Status } from "@/lib/db";
import { RunForm } from "./run-form";
import { api, type Asset, type AssetRow, type Diagnostics, type Job, type Recipe, type Setup, type Stage, type Version } from "./types";
import { FactoryViewer } from "./viewer";

const LABEL: Record<Status, string> = { to_review: "Waiting for you", approved: "Approved", changes_requested: "Changes requested", rejected: "Rejected" };
const TONE: Record<string, string> = {
  approved: "text-emerald-400", to_review: "text-primary", changes_requested: "text-orange-400", rejected: "text-red-400", stale: "text-muted-foreground",
};

/** Short names for the steps, what each one does, and what the button that starts it says. */
const STEP: Record<string, { name: string; about: string; go: string }> = {
  references: { name: "References", about: "Choose the pictures of the asset. They are cut out and put on one scale.", go: "Choose pictures" },
  generate: { name: "3D model", about: "ComfyUI builds several 3D candidates from the references. You choose one.", go: "Generate 3D candidates" },
  weapon: { name: "Weapon", about: "The weapon is generated on its own, so that it can be held and swapped. Optional.", go: "Generate the weapon" },
  inspect: { name: "Inspection", about: "Checks the chosen model for holes, broken surfaces and loose pieces.", go: "Inspect this model" },
  retopo: { name: "Topology", about: "Rebuilds the surface with an even mesh that is light enough for the game.", go: "Build the game mesh" },
  bake: { name: "Materials", about: "Unwraps the mesh and bakes colour, normals, roughness, metal and occlusion.", go: "Bake materials" },
  body: { name: "Rigging body", about: "A plain body without armour, clothes or weapon, for an outside rigger such as Mixamo. Optional: rigging on this machine does not need it.", go: "Make the rigging body" },
  rig: { name: "Rig", about: "Adds a skeleton, skin weights and the sockets for the weapon.", go: "Add the skeleton" },
  animate: { name: "Animation", about: "Gives the figure its idle, walk, run, attack, hit and death clips, from the library or as placeholders.", go: "Animate" },
  lod: { name: "Detail levels", about: "Makes lighter versions for figures that are far away.", go: "Make detail levels" },
  export: { name: "Export", about: "Writes the final file and tests it in Godot.", go: "Export and test" },
};
const SHEETS: [role: string, label: string][] = [["sheet", "All sides"], ["wire", "Wireframe"], ["poses", "Test poses"], ["uv", "UV layout"]];

/** What ComfyUI is doing, for people who do not know its nodes. */
const doing = (m: string) => (/^[A-Z][A-Za-z0-9]+$/.test(m) ? (/KSampler/.test(m) ? "shaping the model" : /Loader/.test(m) ? "loading the AI models" : /Texture|Bake|Color/.test(m) ? "painting the surface"
  : /VAE|Decode/.test(m) ? "building the surface" : /Render|Camera|Save/.test(m) ? "taking pictures" : /Mesh|Remesh|Voxel/.test(m) ? "cleaning the mesh" : "preparing") : m);
const small = (s: string) => (/^\d/.test(s) ? s : s.toLowerCase());
const words = (s: string) => s.toLowerCase().replaceAll("_", " ");
const size = (n: number) => (n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.round(n / 1e6)} MB`);
const show = (v: unknown) => (Array.isArray(v) ? v.join(", ") : typeof v === "object" ? JSON.stringify(v) : typeof v === "number" ? v.toLocaleString() : String(v));
const active = (j: Job) => j.state === "running" || j.state === "queued";
const refused = (v: Version) => v.status === "rejected" || v.status === "changes_requested";
const nameOf = (id: string) => { const [, stage, n] = id.split("/"); return `${STEP[stage]?.name ?? stage} v${Number(n.slice(1))}`; };
type Act = (path: string, body: unknown, done: string) => Promise<unknown>;

const SOLID: Record<string, Partial<(typeof STEP)[string]>> = {
  retopo: { name: "Game mesh", about: "Sizes and places the model for the game, and removes triangles until it is light enough.", go: "Build the game mesh" },
};
/** Steps beside the line: nothing waits for them. */
const optional = (id: string) => id === "weapon" || id === "body";
const stepsOf = (asset: Asset, setup: Setup) => asset.route.map((id) => setup.stages.find((s) => s.id === id)!);
const step = (asset: Asset, id: string) => (asset.route.includes("rig") ? STEP[id] : { ...STEP[id], ...SOLID[id] });
/** What a step needs. Without a skeleton the detail levels follow the materials. */
const needsOf = (asset: Asset, s: Stage) => (s.id === "lod" && !asset.route.includes("animate") ? ["bake"] : s.needs);

/** The version that stands for a step: approved, else waiting, else the newest. */
function lead(asset: Asset, stage: string): Version | undefined {
  const all = asset.versions.filter((v) => v.stage === stage).sort((a, b) => b.n - a.n);
  return all.find((v) => v.status === "approved" && !v.stale) ?? all.find((v) => v.status === "to_review" && !v.stale) ?? all[0];
}

/** One sentence that says what happens now or what the owner can do, and the step it is about. */
function todo(asset: Asset, setup: Setup): { text: string; stage: string; busy?: boolean; bad?: boolean } {
  const job = asset.jobs.find((j) => j.state === "running") ?? asset.jobs.find((j) => j.state === "queued");
  if (job) return { text: `Working on ${small(step(asset, job.stage).name)}${job.message ? `: ${doing(job.message)}` : ""}`, stage: job.stage, busy: true };
  const last = asset.jobs[0];
  if (last?.state === "failed") return { text: `${step(asset, last.stage).name} failed. Open the step to see why and try again.`, stage: last.stage, bad: true };
  for (const s of stepsOf(asset, setup)) {
    const all = asset.versions.filter((v) => v.stage === s.id && !v.stale);
    if (all.some((v) => v.status === "approved")) continue;
    const open = all.filter((v) => v.status === "to_review").length;
    if (open) return { text: open > 1 ? `${step(asset, s.id).name}: compare ${open} candidates and approve one.` : `${step(asset, s.id).name}: ready for your verdict.`, stage: s.id };
    if (!optional(s.id)) return { text: all.length ? `${step(asset, s.id).name}: sent back. Make a new version.` : `Next: ${small(step(asset, s.id).name)}. ${step(asset, s.id).about}`, stage: s.id };
  }
  return { text: "Every step is approved. The asset can go into the game.", stage: "export" };
}

function Bar({ value }: { value: number }) {
  return (
    <div className="h-1 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-full rounded-full bg-primary transition-[width] duration-500" style={{ width: `${Math.max(3, value * 100)}%` }} />
    </div>
  );
}

export function Factory() {
  const [rows, setRows] = useState<AssetRow[]>([]);
  const [free, setFree] = useState<{ id: string; name: string | null; category: string; references: number }[]>([]);
  const [setup, setSetup] = useState<Setup | null>(null);
  const [asset, setAsset] = useState<Asset | null>(null);
  const [machine, setMachine] = useState<Diagnostics | null>(null);
  const [down, setDown] = useState("");
  const [current, setCurrent] = useState<string | null>(null);
  const [picked, setStage] = useState<string | null>(null);
  const [versionId, setVersionId] = useState<string | null>(null);
  const [settings, setSettings] = useState(false);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState<{ stage: Stage; from: Version | null } | null>(null);
  const open = useRef<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api<{ assets: AssetRow[]; available: typeof free }>("assets");
      setRows([...list.assets].sort((a, b) => a.category.localeCompare(b.category) || a.name.localeCompare(b.name)));
      setFree(list.available);
      if (!open.current && list.assets.length) {
        open.current = new URLSearchParams(location.search).get("asset") ?? list.assets[0].id;
        setCurrent(open.current);
      }
      if (open.current) setAsset(await api<Asset>(`assets/${open.current}`));
      setDown("");
    } catch (e) {
      setDown((e as Error).message);
    }
  }, []);

  // The factory announces changes; the page then asks for what it shows. One request at a time.
  useEffect(() => {
    let source: EventSource | null = null, timer: ReturnType<typeof setTimeout> | undefined, again = false, running = false, closed = false;
    const load = async () => {
      if (running) { again = true; return; }
      running = true;
      await refresh();
      running = false;
      if (again && !closed) { again = false; timer = setTimeout(load, 400); }
    };
    const connect = () => {
      source = new EventSource("/api/factory/events");
      source.onmessage = load;
      source.onerror = () => { source?.close(); load(); if (!closed) timer = setTimeout(connect, 5000); };
    };
    api<Setup>("stages").then(setSetup).catch(() => {});
    connect();
    return () => { closed = true; source?.close(); clearTimeout(timer); };
  }, [refresh]);

  useEffect(() => {
    if (!setup && !down) api<Setup>("stages").then(setSetup).catch(() => {});
  }, [down, setup]);

  useEffect(() => {
    const ask = () => { if (document.visibilityState === "visible") api<Diagnostics>("diagnostics").then(setMachine).catch(() => setMachine(null)); };
    ask();
    const t = setInterval(ask, 8000);
    return () => clearInterval(t);
  }, []);

  const act = async (path: string, body: unknown, done: string) => {
    try {
      const r = await api(path, body);
      toast.success(done);
      await refresh();
      return r;
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const choose = (id: string) => {
    open.current = id;
    setCurrent(id);
    setAsset(null);
    setVersionId(null);
    setStage(null);
    history.replaceState(null, "", `?asset=${id}`);
    refresh();
  };

  const add = async (id: string) => {
    const a = free.find((f) => f.id === id);
    if (a && await act("assets", { id: a.id, category: a.category }, `${a.id} added`)) { setAdding(false); choose(a.id); }
  };

  const now = asset && setup ? todo(asset, setup) : null;
  const stage = picked ?? now?.stage ?? "references";
  const versions = asset?.versions.filter((v) => v.stage === stage).sort((a, b) => b.n - a.n) ?? [];
  const version = versions.find((v) => v.id === versionId) ?? (asset && lead(asset, stage)) ?? null;
  const info = setup?.stages.find((s) => s.id === stage);
  const jobs = asset?.jobs.filter((j) => j.stage === stage) ?? [];
  const go = (id: string) => { setStage(id); setVersionId(null); };

  return (
    <main className="flex h-screen flex-col">
      <AppHeader page="factory">{machine && <Machine d={machine} />}</AppHeader>
      {down && <p role="alert" className="flex items-center gap-2 bg-destructive/15 px-5 py-2 text-sm"><CircleAlert className="size-4 shrink-0 text-destructive" /> {down}</p>}

      <div className="grid min-h-0 flex-1 grid-cols-[232px_minmax(0,1fr)]">
        <nav aria-label="Assets" className="flex min-h-0 flex-col border-r">
          <div className="flex items-center justify-between py-2 pl-4 pr-2">
            <h2 className="text-xs font-medium text-muted-foreground">In production</h2>
            <Button variant="ghost" size="sm" onClick={() => setAdding(true)}><Plus className="size-4" /> Add</Button>
          </div>
          <div className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2 pb-2">
            {rows.map((r, i) => (<div key={r.id}>
              {r.category !== rows[i - 1]?.category && <h3 className="px-2 pb-1 pt-3 text-xs capitalize text-muted-foreground">{r.category}</h3>}
              <button onClick={() => choose(r.id)} aria-current={r.id === current} className={`flex w-full items-center gap-3 rounded-lg p-2 text-left transition ${r.id === current ? "bg-secondary" : "hover:bg-muted/60"}`}>
                <span className="size-11 shrink-0 overflow-hidden rounded-md bg-black/40">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {r.thumb && <img src={fileUrl(r.thumb)} alt="" className="h-full w-full object-cover" />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium">{r.name}</span>
                  <span className="block truncate text-xs text-muted-foreground">{r.job && active(r.job) ? "Working…" : r.pending ? `${r.pending} waiting for you` : words(r.state)}</span>
                </span>
                {r.job?.state === "running" ? <Loader2 className="size-4 animate-spin text-primary" /> : r.pending > 0 && <span className="size-2 rounded-full bg-primary" />}
              </button>
            </div>))}
            {rows.length === 0 && !down && <p className="p-2 text-sm text-muted-foreground">No assets yet. Press Add.</p>}
          </div>
        </nav>

        {asset && setup && info && now ? (
          <div className="flex min-h-0 flex-col">
            <div className="flex items-center gap-4 px-5 pt-4">
              <div className="min-w-0 flex-1">
                <h1 className="text-xl font-semibold tracking-tight">{asset.name}</h1>
                <p className={`mt-0.5 flex items-center gap-1.5 text-sm ${now.bad ? "text-red-400" : "text-muted-foreground"}`} aria-live="polite">
                  {now.busy ? <Loader2 className="size-3.5 shrink-0 animate-spin text-primary" /> : <ChevronRight className="size-3.5 shrink-0 text-primary" />}
                  <span className="truncate">{now.text}</span>
                  {picked && picked !== now.stage && <button className="shrink-0 text-primary underline-offset-4 hover:underline" onClick={() => go(now.stage)}>Show</button>}
                </p>
              </div>
              {asset.state === "COMPLETED" && <PublishButton asset={asset} act={act} />}
              <Button variant="ghost" size="icon" aria-label="Asset settings" title="Asset settings" onClick={() => setSettings(true)}><Settings2 className="size-4" /></Button>
            </div>

            <Steps asset={asset} setup={setup} stage={stage} go={go} />

            {version ? (
              <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_320px] border-t">
                <section className="flex min-h-0 min-w-0 flex-col p-4">
                  <Pictures key={version.id} v={version} asset={asset} all={versions} pick={setVersionId} />
                </section>
                <aside className="min-h-0 space-y-5 overflow-y-auto border-l p-4">
                  {versions.length > 1 && <Versions all={versions} v={version} pick={setVersionId} />}
                  <Verdict key={version.id} v={version} refresh={refresh} />
                  <Next v={version} asset={asset} setup={setup} run={(s) => setForm({ stage: s, from: version })} go={go} />
                  <KeepRecipe v={version} asset={asset} act={act} />
                  <Working jobs={jobs} act={act} />
                  <Checks v={version} />
                  <Button variant="ghost" size="sm" className="-ml-2 text-muted-foreground" onClick={() => setForm({ stage: info, from: null })}><RotateCcw className="size-4" /> {stage === "references" ? "Choose other pictures" : "Make another version"}</Button>
                  <Details v={version} />
                  <Jobs jobs={jobs} act={act} />
                </aside>
              </div>
            ) : <Empty asset={asset} stage={info} jobs={jobs} act={act} run={() => setForm({ stage: info, from: null })} go={go} />}
          </div>
        ) : !down && <div className="flex items-center justify-center text-sm text-muted-foreground">{current ? "Loading…" : rows.length ? "Choose an asset." : ""}</div>}
      </div>

      {form && asset && setup && <RunForm key={form.stage.id} asset={asset} stage={form.stage} title={step(asset, form.stage.id).go} about={step(asset, form.stage.id).about} from={form.from} setup={setup} onClose={() => { setForm(null); go(form.stage.id); refresh(); }} />}
      {settings && asset && <SettingsDialog asset={asset} act={act} onClose={() => setSettings(false)} />}
      {adding && <AddDialog free={free} add={add} onClose={() => setAdding(false)} />}
    </main>
  );
}

function Steps({ asset, setup, stage, go }: { asset: Asset; setup: Setup; stage: string; go: (id: string) => void }) {
  return (
    <ol className="flex overflow-x-auto px-3 pb-3 pt-4">
      {stepsOf(asset, setup).map((s, i) => {
        const v = lead(asset, s.id), job = asset.jobs.find((j) => j.stage === s.id && active(j));
        const failed = !job && asset.jobs.find((j) => j.stage === s.id)?.state === "failed";
        const done = v?.status === "approved" && !v.stale, waiting = v?.status === "to_review" && !v.stale;
        const [note, tone] = job ? [job.state === "queued" ? "Queued" : `${Math.round(job.progress * 100)}%`, "text-primary"] : failed ? ["Failed", "text-red-400"]
          : !v ? [optional(s.id) ? "Optional" : "", "text-muted-foreground"] : v.stale ? ["Out of date", TONE.stale] : [waiting ? "Your verdict" : LABEL[v.status], TONE[v.status]];
        return (
          <li key={s.id} className="min-w-[84px] flex-1">
            <button onClick={() => go(s.id)} aria-current={s.id === stage ? "step" : undefined} title={step(asset, s.id).about}
              className={`flex w-full flex-col items-center gap-1.5 rounded-lg px-1 py-2 transition ${s.id === stage ? "bg-secondary" : "hover:bg-muted/50"}`}>
              <span className={`flex size-7 items-center justify-center rounded-full border text-xs font-medium tabular-nums ${done ? "border-emerald-500 bg-emerald-500/20 text-emerald-300" : waiting || job ? "border-primary bg-primary/15 text-primary" : failed || (v && refused(v)) ? "border-red-400 text-red-400" : "text-muted-foreground"}`}>
                {job?.state === "running" ? <Loader2 className="size-3.5 animate-spin" /> : done ? <Check className="size-3.5" /> : failed ? "!" : i + 1}
              </span>
              <span className={`whitespace-nowrap text-xs ${v || job || s.id === stage ? "font-medium" : "text-muted-foreground"}`}>{step(asset, s.id).name}</span>
              <span className={`h-4 whitespace-nowrap text-[11px] ${tone}`}>{note}</span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

/** A step without a result: what it does, and either its button or what it waits for. */
function Empty({ asset, stage, jobs, act, run, go }: { asset: Asset; stage: Stage; jobs: Job[]; act: Act; run: () => void; go: (id: string) => void }) {
  const job = jobs.find(active), failed = !job && jobs[0]?.state === "failed" ? jobs[0] : null;
  const need = needsOf(asset, stage).find((n) => { const v = lead(asset, n); return !v || v.stale || refused(v) || (!asset.run_ahead && v.status !== "approved"); });
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-4 border-t p-6 text-center">
      <div className="max-w-md space-y-1">
        <h2 className="text-lg font-semibold">{step(asset, stage.id).name}</h2>
        <p className="text-sm text-muted-foreground">{step(asset, stage.id).about}</p>
      </div>
      {job ? (
        <div className="w-80 space-y-2 text-sm">
          <Bar value={job.progress} />
          <p className="text-muted-foreground">{job.state === "queued" ? "Queued. It starts when the machine is free." : doing(job.message) || "Starting"}</p>
          <Button size="sm" variant="ghost" onClick={() => act(`jobs/${job.id}/cancel`, {}, "Cancelling")}>Cancel</Button>
        </div>
      ) : failed ? (
        <div className="max-w-lg space-y-3">
          <p className="break-words rounded-lg border border-red-400/40 p-3 text-left text-sm">{failed.error}</p>
          <Button onClick={() => act(`jobs/${failed.id}/retry`, {}, "Started again")}><RotateCcw className="size-4" /> Try again</Button>
          <LocalRig job={failed} act={act} />
        </div>
      ) : need ? (
        <p className="text-sm">First {lead(asset, need) ? "approve" : "finish"} <button className="font-medium text-primary underline-offset-4 hover:underline" onClick={() => go(need)}>{step(asset, need).name}</button>.</p>
      ) : <Button size="lg" onClick={run}><Play className="size-4" /> {step(asset, stage.id).go}</Button>}
    </div>
  );
}

function Machine({ d }: { d: Diagnostics }) {
  const m = d.machine, blocked = d.blocked_by.length > 0;
  return (
    <details className="group relative">
      <summary className="flex h-8 cursor-pointer list-none items-center gap-2 rounded-md px-2 text-xs text-muted-foreground hover:bg-muted hover:text-foreground">
        <Cpu className="size-4" /> {blocked ? "Machine is busy" : "Machine is ready"} <span className={`size-2 rounded-full ${blocked ? "bg-primary" : "bg-emerald-500"}`} />
      </summary>
      <div className="absolute right-0 z-30 mt-1 w-72 space-y-3 rounded-lg border bg-popover p-3 text-xs shadow-xl">
        {blocked && <p>Short of room for a new 3D model: {d.blocked_by.join("; ")}. The factory first frees its own memory, then waits.</p>}
        <dl className="grid grid-cols-2 gap-y-1.5">
          {[["Video memory free", `${m.vram_free_gb} of ${m.vram_total_gb} GB`], ["Memory free", `${m.ram_free_gb} of ${m.ram_total_gb} GB`], ["Disk free", `${Math.round(m.disk_free_gb)} GB`],
            ["GPU / CPU", `${Math.round(m.gpu_c)} / ${Math.round(m.cpu_c)} °C`], ["ComfyUI", d.comfyui.running ? `running, ${d.comfyui.comfyui}` : d.comfyui.can_start ? "starts when needed" : "not found"]].map(([k, v]) => (
              <div key={k} className="contents"><dt className="text-muted-foreground">{k}</dt><dd className="text-right tabular-nums">{v}</dd></div>
            ))}
        </dl>
      </div>
    </details>
  );
}

function PublishButton({ asset, act }: { asset: Asset; act: Act }) {
  const publish = async () => {
    try {
      await api(`assets/${asset.id}/publish`, {});
      toast.success("The model is in the game");
    } catch (e) {
      const m = (e as Error).message;
      if (!m.includes("confirm the replacement")) toast.error(m);
      else if (confirm("The game already has another model for this asset. Replace it?")) await act(`assets/${asset.id}/publish`, { replace: true }, "Replaced in the game");
    }
  };
  return <Button onClick={publish}><Upload className="size-4" /> Put into the game</Button>;
}

function SettingsDialog({ asset, act, onClose }: { asset: Asset; act: Act; onClose: () => void }) {
  const clean = async () => {
    try {
      const r = await api<{ versions: { id: string }[]; bytes: number }>(`assets/${asset.id}/cleanup`);
      if (!r.versions.length) return toast.info("Nothing to delete: only versions that were sent back, or are out of date, can go.");
      if (confirm(`Delete ${r.versions.length} versions and free ${size(r.bytes)}? This cannot be undone.\n\n${r.versions.map((v) => nameOf(v.id)).join("\n")}`))
        await act(`assets/${asset.id}/cleanup`, { versions: r.versions.map((v) => v.id) }, "Deleted");
    } catch (e) { toast.error((e as Error).message); }
  };
  const option = (key: "run_ahead" | "auto_advance", title: string, about: string) => (
    <label className="flex cursor-pointer gap-3 rounded-lg border p-3">
      <input type="checkbox" className="mt-0.5 size-4 accent-primary" checked={!!asset[key]} onChange={(e) => act(`assets/${asset.id}`, { [key]: e.target.checked }, "Saved")} />
      <span><span className="block text-sm font-medium">{title}</span><span className="block text-xs text-muted-foreground">{about}</span></span>
    </label>
  );
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>{asset.name}</DialogTitle><DialogDescription className="font-mono text-xs">{asset.id}</DialogDescription></DialogHeader>
        {option("auto_advance", "Continue when I approve", "Approving a step starts the next one.")}
        {option("run_ahead", "Work ahead of my verdicts", "Later steps may run before you approve the earlier ones. If you send a step back, everything made from it is marked out of date.")}
        <div className="flex items-center justify-between rounded-lg border p-3 text-sm">
          <span>{size(asset.bytes)} on disk</span>
          <Button size="sm" variant="secondary" onClick={clean}><Trash2 className="size-4" /> Delete refused versions…</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function AddDialog({ free, add, onClose }: { free: { id: string; name: string | null; category: string; references: number }[]; add: (id: string) => void; onClose: () => void }) {
  const [all, setAll] = useState(false);
  const list = free.filter((f) => all || f.references > 0);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader><DialogTitle>Add asset</DialogTitle><DialogDescription>{all ? "Every asset folder." : "Assets that already have reference pictures."}</DialogDescription></DialogHeader>
        <div className="max-h-[50vh] space-y-0.5 overflow-y-auto">
          {[...new Set(list.map((f) => f.category))].map((c) => (
            <section key={c} className="pb-2">
              <h3 className="px-3 py-1.5 text-xs font-medium capitalize text-muted-foreground">{c}</h3>
              {list.filter((f) => f.category === c).map((f) => (
                <button key={f.id} onClick={() => add(f.id)} className="flex w-full items-center justify-between gap-3 rounded-md px-3 py-2 text-left text-sm hover:bg-muted">
                  <span>{f.name ?? f.id}</span><span className="font-mono text-xs text-muted-foreground">{f.name ? f.id : ""}</span>
                </button>
              ))}
            </section>
          ))}
          {!list.length && <p className="p-3 text-sm text-muted-foreground">Nothing left to add.</p>}
        </div>
        {!all && <Button variant="ghost" size="sm" onClick={() => setAll(true)}>Show folders without pictures</Button>}
      </DialogContent>
    </Dialog>
  );
}

function Versions({ all, v, pick }: { all: Version[]; v: Version; pick: (id: string) => void }) {
  return (
    <div className="grid grid-cols-4 gap-1.5" role="group" aria-label="Versions">
      {all.map((x) => (
        <button key={x.id} onClick={() => pick(x.id)} aria-pressed={x.id === v.id} title={x.stale ? "Out of date" : LABEL[x.status]}
          className={`overflow-hidden rounded-md border text-center text-[11px] transition ${x.id === v.id ? "border-primary" : "opacity-70 hover:opacity-100"}`}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <span className="block aspect-square bg-black/40">{x.files.thumb && <img src={fileUrl(`${x.dir}/${x.files.thumb}`)} alt="" className="h-full w-full object-cover" />}</span>
          <span className={`block py-0.5 ${x.stale ? TONE.stale : TONE[x.status]}`}>v{x.n}{x.status === "approved" ? " ✓" : refused(x) ? " ✗" : ""}</span>
        </button>
      ))}
    </div>
  );
}

function Pictures({ v, asset, all, pick }: { v: Version; asset: Asset; all: Version[]; pick: (id: string) => void }) {
  const file = (role: string) => `${v.dir}/${v.files[role]}`;
  const levels = Object.keys(v.files).filter((r) => /^lod\d$/.test(r)).sort();
  const models = levels.length ? levels.map((r, i) => ({ label: ["Near", "Middle", "Far"][i] ?? r, path: file(r) })) : v.files.main?.endsWith(".glb") ? [{ label: "Model", path: file("main") }] : [];
  const sheets = SHEETS.filter(([r]) => v.files[r]);
  let source: Version | undefined = v; // the prepared references that this version was made from
  while (source && source.stage !== "references") {
    const up: string[] = Object.values(source.parents);
    source = asset.versions.find((x) => up.includes(x.id) && x.stage !== "weapon");
  }
  const candidates = all.filter((x) => x.files.sheet && !x.stale && !refused(x));
  const compare = (v.stage === "generate" || v.stage === "weapon") && candidates.length > 1;
  return (
    <Tabs defaultValue={models.length ? "model" : "main"} className="flex min-h-0 flex-1 flex-col gap-3">
      <TabsList>
        {models.length > 0 ? <TabsTrigger value="model">3D view</TabsTrigger> : <TabsTrigger value="main">Result</TabsTrigger>}
        {compare && <TabsTrigger value="compare">Compare candidates</TabsTrigger>}
        {sheets.map(([r, l]) => <TabsTrigger key={r} value={r}>{l}</TabsTrigger>)}
        {source && source.id !== v.id && !compare && <TabsTrigger value="refs">References</TabsTrigger>}
      </TabsList>
      {models.length > 0 ? <TabsContent value="model" className="min-h-0 flex-1"><FactoryViewer models={models} /></TabsContent>
        : <TabsContent value="main" className="min-h-0 flex-1"><References v={v} /></TabsContent>}
      {compare && (
        <TabsContent value="compare" className="min-h-0 flex-1 space-y-4 overflow-y-auto">
          {source && <figure><figcaption className="mb-1 text-xs text-muted-foreground">References</figcaption>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={fileUrl(`${source.dir}/${source.files.main}`)} alt="References" className="w-full rounded-lg bg-black" /></figure>}
          {candidates.map((x) => (
            <figure key={x.id} className={`overflow-hidden rounded-lg border ${x.id === v.id ? "border-primary" : ""}`}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={fileUrl(`${x.dir}/${x.files.sheet}`)} alt={`Candidate ${x.n} from four sides`} className="w-full" />
              <figcaption className="flex items-center gap-3 px-3 py-2 text-sm"><span className="font-medium">v{x.n}</span><span className="text-xs text-muted-foreground">{show(x.report.stats?.method ?? "")}, seed {show(x.params.seed ?? "")}</span>
                {x.id === v.id ? <span className="ml-auto text-xs text-primary">Selected</span> : <Button size="sm" variant="secondary" className="ml-auto" onClick={() => pick(x.id)}>Select</Button>}</figcaption>
            </figure>
          ))}
        </TabsContent>
      )}
      {sheets.map(([r, l]) => <TabsContent key={r} value={r} className="min-h-0 flex-1"><Picture src={file(r)} alt={l} /></TabsContent>)}
      {source && <TabsContent value="refs" className="min-h-0 flex-1"><References v={source} /></TabsContent>}
    </Tabs>
  );
}

/** The prepared pictures, large enough to judge the cut-out. */
function References({ v }: { v: Version }) {
  const roles = ["front", "right", "back", "left", "hero", "weapon"].filter((r) => v.files[r]);
  return (
    <div className="grid h-full grid-cols-3 gap-2 overflow-y-auto">
      {roles.map((r) => (
        <figure key={r} className="relative min-h-44 overflow-hidden rounded-lg bg-black">
          <a href={fileUrl(`${v.dir}/${v.files[r]}`)} target="_blank" rel="noreferrer" title="Open in full size">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={fileUrl(`${v.dir}/${v.files[r]}`)} alt={`${r} reference`} className="absolute inset-0 h-full w-full object-contain" />
          </a>
          <figcaption className="pointer-events-none absolute left-3 top-2 text-xs capitalize text-muted-foreground">{r}</figcaption>
        </figure>
      ))}
    </div>
  );
}

function Picture({ src, alt }: { src: string; alt: string }) {
  return (
    <a href={fileUrl(src)} target="_blank" rel="noreferrer" title="Open in full size" className="block h-full rounded-lg bg-black/40 p-2">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={fileUrl(src)} alt={alt} className="h-full w-full object-contain" />
    </a>
  );
}

/** The verdict of the art critic: the reason first, scores and fixes on request. */
function Critique({ text }: { text: string }) {
  const [head, summary = "", ...rest] = text.split("\n");
  const more = rest.join("\n").trim();
  return (
    <div className="border-l-2 border-primary pl-3 text-sm">
      <p className="font-medium">{head}</p>
      <p className="mt-1">{summary}</p>
      {more && <details className="mt-1 text-xs"><summary className="cursor-pointer text-muted-foreground hover:text-foreground">Scores and fixes</summary><p className="mt-2 whitespace-pre-line">{more}</p></details>}
    </div>
  );
}

function Verdict({ v, refresh }: { v: Version; refresh: () => Promise<void> }) {
  const [comment, setComment] = useState("");
  const [back, setBack] = useState(false);
  const [busy, setBusy] = useState(false);
  const decide = async (verdict: Status) => {
    setBusy(true);
    try {
      const r = await fetch(`/api/items/${encodeURIComponent(v.item!)}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ verdict, comment, actor: "owner" }) });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error);
      toast.success(`${nameOf(v.id)}: ${LABEL[verdict].toLowerCase()}`);
      setComment("");
      setBack(false);
      await new Promise((ok) => setTimeout(ok, 500)); // the factory reads the verdict from the board
      await refresh();
    } catch (e) { toast.error((e as Error).message); }
    setBusy(false);
  };
  return (
    <section className="space-y-3">
      <div>
        <h2 className="text-base font-semibold">{nameOf(v.id)}</h2>
        <p className={`text-sm ${v.stale ? TONE.stale : TONE[v.status]}`}>{v.stale ? `Out of date: ${v.stale_because.map(nameOf).join(", ")} was sent back or not chosen` : LABEL[v.status]}</p>
        {!v.stale && v.provisional && <p className="mt-1 text-xs text-muted-foreground">Provisional until you also approve {v.waiting_for.map(nameOf).join(", ")}.</p>}
      </div>
      {v.comment && (v.comment.startsWith("Art critic: ") ? <Critique text={v.comment} /> : <blockquote className="border-l-2 border-primary pl-3 text-sm">{v.comment}</blockquote>)}
      {!v.item ? <p className="text-xs text-muted-foreground">Verdicts open as soon as this version is on the board, within a minute.</p>
        : v.status !== "to_review" ? <Button size="sm" variant="ghost" className="-ml-2" disabled={busy} onClick={() => decide("to_review")}><Undo2 className="size-4" /> Undo verdict</Button>
          : back ? (
            <div className="space-y-2">
              <Textarea autoFocus rows={3} aria-label="What is wrong" placeholder="What is wrong? The next version should fix this." value={comment} onChange={(e) => setComment(e.target.value)} />
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={busy || !comment.trim()} onClick={() => decide("changes_requested")}>Request changes</Button>
                <Button size="sm" variant="destructive" disabled={busy || !comment.trim()} onClick={() => decide("rejected")}>Reject</Button>
                <Button size="sm" variant="ghost" onClick={() => setBack(false)}>Cancel</Button>
              </div>
            </div>
          ) : (
            <div className="flex gap-2">
              <Button className="flex-1" disabled={busy} onClick={() => decide("approved")}><Check className="size-4" /> Approve</Button>
              <Button variant="secondary" disabled={busy} onClick={() => setBack(true)}>Send back…</Button>
            </div>
          )}
    </section>
  );
}

function Next({ v, asset, setup, run, go }: { v: Version; asset: Asset; setup: Setup; run: (s: Stage) => void; go: (id: string) => void }) {
  if (v.stale || refused(v) || (v.status !== "approved" && !asset.run_ahead)) return null;
  const next = stepsOf(asset, setup).filter((s) => needsOf(asset, s).includes(v.stage));
  if (!next.length) return null;
  return (
    <div className="space-y-2">
      {next.map((s) => asset.versions.some((x) => x.parents[v.stage] === v.id && x.stage === s.id)
        ? <Button key={s.id} variant="outline" className="w-full justify-between" onClick={() => go(s.id)}>{step(asset, s.id).name} <ChevronRight className="size-4" /></Button>
        : <Button key={s.id} variant={v.status === "approved" && !optional(s.id) ? "default" : "outline"} className="w-full" onClick={() => run(s)}><Play className="size-4" /> {step(asset, s.id).go}</Button>)}
    </div>
  );
}

/** Keep the method and seed of a good result, for this asset or as the start for its whole category. */
function KeepRecipe({ v, asset, act }: { v: Version; asset: Asset; act: Act }) {
  if (v.stage !== "generate" && v.stage !== "weapon") return null;
  const now = asset.recipes[v.stage], mine = v.params as Recipe["settings"];
  const same = now.from !== null && Object.entries(now.settings).every(([k, x]) => mine[k] === x);
  const keep = (scope: string, done: string) => act(`assets/${asset.id}/recipe`, { version: v.id, scope }, done);
  const link = "text-primary underline-offset-4 hover:underline";
  return (
    <section className="rounded-lg border p-3 text-xs">
      <p className="flex items-center gap-1.5 text-sm font-medium"><Pin className={`size-3.5 ${same ? "fill-primary text-primary" : "text-muted-foreground"}`} /> Seed {show(mine.seed ?? "")}</p>
      <p className="mt-1 text-muted-foreground">
        {same ? `Kept. New versions ${now.from === asset.id ? `of ${asset.name}` : `of all ${asset.category}`} start from this seed and method.`
          : now.from ? `New versions start from seed ${now.settings.seed}.` : "Approving keeps this seed and method for later versions."}
      </p>
      <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
        {(!same || now.from !== asset.id) && <button className={link} onClick={() => keep("asset", "Seed kept for this asset")}>Keep for {asset.name}</button>}
        {(!same || now.from === asset.id) && <button className={link} onClick={() => keep("category", `Seed kept for all ${asset.category}`)}>Keep for all {asset.category}</button>}
        {same && <button className={link} onClick={() => act(`assets/${asset.id}/recipe`, { forget: v.stage }, "Forgotten")}>Forget</button>}
      </p>
    </section>
  );
}

/** When the outside rigger fails, the way on this machine is one click away. */
function LocalRig({ job, act }: { job: Job; act: Act }) {
  if (job.stage !== "rig" || job.params.provider !== "mixamo") return null;
  return <Button size="sm" variant="ghost" onClick={() => act(`assets/${job.asset}/jobs`, { stage: "rig" }, "Rigging on this machine")}>Rig on this machine instead</Button>;
}

/** Work on this step that is going on next to the version on screen, or that just failed. */
function Working({ jobs, act }: { jobs: Job[]; act: Act }) {
  const list = jobs.filter(active);
  if (!list.length && jobs[0]?.state === "failed") return (
    <div className="space-y-2 rounded-lg border border-red-400/40 p-3 text-sm">
      <p className="font-medium">The newest run failed</p><p className="break-words text-xs text-muted-foreground">{jobs[0].error}</p>
      <Button size="sm" variant="secondary" onClick={() => act(`jobs/${jobs[0].id}/retry`, {}, "Started again")}><RotateCcw className="size-4" /> Try again</Button>
      <LocalRig job={jobs[0]} act={act} />
    </div>
  );
  return list.map((j) => (
    <div key={j.id} className="space-y-2 rounded-lg border p-3 text-xs">
      <div className="flex items-center justify-between"><span className="truncate">{j.state === "queued" ? "Another version is queued" : doing(j.message)}</span><button className="text-muted-foreground hover:text-foreground" onClick={() => act(`jobs/${j.id}/cancel`, {}, "Cancelling")}>Cancel</button></div>
      <Bar value={j.progress} />
    </div>
  ));
}

function Checks({ v }: { v: Version }) {
  const checks = v.report.checks ?? [], bad = checks.filter((c) => !c.ok), good = checks.filter((c) => c.ok);
  const row = (c: (typeof checks)[number]) => (
    <li key={c.name} className="flex gap-2 text-xs">
      {c.ok ? <CircleCheck aria-label="Passed" className="size-4 shrink-0 text-emerald-500" /> : <CircleAlert aria-label={c.level === "error" ? "Error" : "Warning"} className={`size-4 shrink-0 ${c.level === "error" ? "text-red-400" : "text-primary"}`} />}
      <span><span className="first-letter:uppercase">{c.name}</span><span className="block text-muted-foreground">{c.value}{c.limit ? `, limit ${c.limit}` : ""}</span></span>
    </li>
  );
  if (!checks.length && !v.report.notes?.length) return null;
  return (
    <section className="space-y-2">
      <h3 className="text-sm font-medium">{bad.length ? `${bad.length} of ${checks.length} checks need a look` : checks.length > 1 ? `All ${checks.length} checks passed` : checks.length ? "Check passed" : "Notes"}</h3>
      {bad.length > 0 && <ul className="space-y-2">{bad.map(row)}</ul>}
      {(v.report.notes ?? []).map((n) => <p key={n} className="text-xs text-muted-foreground">{n}</p>)}
      {good.length > 0 && <Fold title={bad.length ? `${good.length} passed` : "Show"}><ul className="space-y-2">{good.map(row)}</ul></Fold>}
    </section>
  );
}

function Fold({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <details className="group text-xs">
      <summary className="flex cursor-pointer list-none items-center gap-1 py-1 text-muted-foreground hover:text-foreground"><ChevronRight className="size-3.5 transition group-open:rotate-90" /> {title}</summary>
      <div className="pb-1 pl-4 pt-2">{children}</div>
    </details>
  );
}

function Details({ v }: { v: Version }) {
  const rows = [...Object.entries(v.report.stats ?? {}), ["created", new Date(v.created).toLocaleString()], ["took", v.report.seconds ? `${Math.round(v.report.seconds)} s` : ""], ["size", size(v.bytes)],
    ["models", v.report.models?.join(", ")], ["made from", Object.values(v.parents).map(nameOf).join(", ")], ["blend file", v.files.blend && `${v.dir}/${v.files.blend}`], ["manifest", `${v.dir}/manifest.json`]];
  return (
    <Fold title="Technical details">
      <dl className="space-y-1.5">{rows.filter(([, x]) => x !== undefined && x !== "" && x !== null).map(([k, x]) => (
        <div key={String(k)}><dt className="text-muted-foreground first-letter:uppercase">{words(String(k))}</dt><dd className="break-all">{show(x)}</dd></div>
      ))}</dl>
    </Fold>
  );
}

function Jobs({ jobs, act }: { jobs: Job[]; act: Act }) {
  const [log, setLog] = useState<{ id: number; text: string } | null>(null);
  const read = async (id: number) => {
    if (log?.id === id) return setLog(null);
    try { setLog({ id, text: (await api<{ log: string }>(`jobs/${id}/log`)).log || "Empty." }); } catch (e) { toast.error((e as Error).message); }
  };
  if (!jobs.length) return null;
  return (
    <Fold title="Runs and logs">
      <ul className="space-y-2">
        {jobs.slice(0, 8).map((j) => (
          <li key={j.id}>
            <div className="flex items-center gap-3">
              <span>Run {j.id}</span><span className="text-muted-foreground">{j.state}</span>
              <button className="ml-auto text-primary hover:underline" aria-expanded={log?.id === j.id} onClick={() => read(j.id)}>Log</button>
              {(j.state === "failed" || j.state === "cancelled") && <button className="text-primary hover:underline" onClick={() => act(`jobs/${j.id}/retry`, {}, "Started again")}>Retry</button>}
            </div>
            {j.peaks.vram_used_gb !== undefined && <p className="text-muted-foreground">Peak: VRAM {j.peaks.vram_used_gb} GB, RAM {j.peaks.ram_used_gb} GB, GPU {Math.round(j.peaks.gpu_c)} °C</p>}
            {log?.id === j.id && <pre className="mt-1 max-h-64 overflow-auto whitespace-pre-wrap rounded bg-black/40 p-2 text-[10px]">{log.text}</pre>}
          </li>
        ))}
      </ul>
    </Fold>
  );
}
