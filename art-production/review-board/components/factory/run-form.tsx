"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { fileUrl } from "@/components/media";
import { ClipChooser, RigChooser, type Choices, type RigChoice } from "./clips";
import { api, type Asset, type Setup, type Stage, type Version } from "./types";

type References = { folder: string; roles: string[]; suggested: Record<string, string>; available: string[] };

const METHOD: Record<string, [string, string]> = {
  multiview: ["From all four sides", "Pixal3D. Closest to the turnaround; the best choice for characters and vehicles."],
  pixal: ["From the hero picture", "Pixal3D. Most detail in front, the back is guessed; the best choice for buildings."],
  trellis: ["From one picture, other model", "TRELLIS.2. A second opinion, softer shapes."],
};
const field = "h-8 w-full rounded-md border bg-background px-2 text-sm";

/** Settings for one stage, and the button that queues it. */
export function RunForm({ asset, stage, title, about, setup, from, onClose }: { asset: Asset; stage: Stage; title: string; about: string; setup: Setup; from: Version | null; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [refs, setRefs] = useState<References | null>(null);
  const [sources, setSources] = useState<Record<string, string>>({});
  const recipe = asset.recipes[stage.id === "weapon" ? "weapon" : "generate"], kept = recipe.settings;
  const start = [...new Set([Number(kept.seed ?? 42), 42, 7, 123])]; // the kept seed first, then others to compare with
  const [methods, setMethods] = useState<string[]>([String(kept.method ?? (stage.id === "weapon" ? "trellis" : asset.method))]);
  const [seeds, setSeeds] = useState(kept.seed !== undefined ? String(kept.seed) : "42, 7");
  const [faces, setFaces] = useState(Number(kept.faces ?? (stage.id === "weapon" ? 120000 : 300000)));
  const [remesh, setRemesh] = useState(String(kept.remesh ?? "solid"));
  const [turn, setTurn] = useState(0);
  const [topology, setTopology] = useState("quads");
  const [paint, setPaint] = useState("references");
  const [until, setUntil] = useState("");
  const [corrected, setCorrected] = useState("");
  const last = asset.versions.filter((v) => v.stage === "animate" && v.status !== "rejected").sort((a, b) => b.n - a.n)[0];
  const [clips, setClips] = useState<Choices>((last?.params.clips as Choices) ?? {});
  const [rig, setRig] = useState<RigChoice>({ provider: "rigify", upload: "plain", rigged: "" });
  const hasBody = asset.versions.some((v) => v.stage === "body" && !v.stale && v.status !== "rejected" && v.status !== "changes_requested");
  const generates = stage.id === "generate" || stage.id === "weapon";
  const line = asset.route.filter((s) => s !== "weapon" && s !== "body");
  const later = line.slice(line.indexOf(stage.id) + 1).map((id) => setup.stages.find((s) => s.id === id)!);

  useEffect(() => {
    if (stage.id !== "references") return;
    api<References>(`assets/${asset.id}/references`).then((r) => { setRefs(r); setSources(r.suggested); }).catch((e: Error) => toast.error(e.message));
  }, [asset.id, stage.id]);

  const seedList = seeds.split(/[\s,]+/).filter(Boolean).map(Number);
  const seedsOk = seedList.length > 0 && seedList.every((n) => Number.isInteger(n) && n >= 0);
  const count = generates ? methods.length * seedList.length : 1;

  const run = async () => {
    setBusy(true);
    const body: Record<string, unknown> = { stage: stage.id, parents: from ? { [from.stage]: from.id } : {} };
    if (stage.id === "references") body.params = { sources };
    if (generates) body.variants = methods.flatMap((method) => seedList.map((seed) => ({ method, seed, faces, remesh })));
    if (corrected.trim()) body.params = { corrected: corrected.trim() };
    else if (stage.id === "retopo" && turn) body.params = { turn };
    else if (stage.id === "retopo" && topology !== "quads") body.params = { topology };
    else if (stage.id === "bake" && paint !== "references") body.params = { paint };
    else if (stage.id === "animate") body.params = { clips };
    else if (stage.id === "rig" && rig.provider === "mixamo") body.params = { provider: "mixamo", ...(rig.rigged.trim() ? { rigged: rig.rigged.trim() } : { upload: rig.upload }) };
    if (until) body.until = until;
    try {
      const r = await api<{ jobs: { id: number }[] }>(`assets/${asset.id}/jobs`, body);
      toast.success(`${r.jobs.length} job${r.jobs.length > 1 ? "s" : ""} queued`);
      onClose();
    } catch (e) {
      toast.error((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{about}</DialogDescription>
        </DialogHeader>

        {stage.id === "references" && !refs && <p className="text-sm text-muted-foreground" role="status">Cutting the turnaround into its views…</p>}
        {stage.id === "references" && refs && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {refs.roles.map((role) => (
              <label key={role} className="space-y-1 text-xs">
                <span className="font-medium capitalize">{role}</span>
                <span className="flex aspect-square items-center justify-center overflow-hidden rounded-md bg-black/30">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {sources[role] ? <img src={fileUrl(`${refs.folder}/${sources[role]}`)} alt={`${role} reference`} className="h-full w-full object-contain" /> : <span className="text-muted-foreground">not used</span>}
                </span>
                <select className={field} value={sources[role] ?? ""} onChange={(e) => setSources({ ...sources, [role]: e.target.value })}>
                  <option value="">Not used</option>
                  {refs.available.map((f) => <option key={f}>{f}</option>)}
                </select>
              </label>
            ))}
          </div>
        )}

        {generates && (
          <div className="space-y-4 text-sm">
            <fieldset className="space-y-2">
              <legend className="mb-2 font-medium">How to build it</legend>
              {Object.keys(setup.generate.methods).filter((k) => stage.id === "generate" || k !== "multiview").map((k) => (
                <label key={k} className={`flex cursor-pointer gap-3 rounded-lg border p-3 ${methods.includes(k) ? "border-primary/60 bg-primary/5" : ""}`}>
                  <input type="checkbox" className="mt-0.5 size-4 accent-primary" checked={methods.includes(k)} onChange={(e) => setMethods(e.target.checked ? [...methods, k] : methods.filter((m) => m !== k))} />
                  <span><span className="block font-medium">{METHOD[k]?.[0] ?? k}</span><span className="block text-xs text-muted-foreground">{METHOD[k]?.[1]}</span></span>
                </label>
              ))}
            </fieldset>
            <div>
              <p className="mb-2 font-medium">Candidates per method</p>
              <div className="flex gap-1">{[1, 2, 3].map((n) => (
                <Button key={n} type="button" variant={seedList.length === n ? "secondary" : "ghost"} aria-pressed={seedList.length === n} onClick={() => setSeeds(start.slice(0, n).join(", "))}>{n}</Button>
              ))}</div>
              <p className="mt-1 text-xs text-muted-foreground">{recipe.from ? `Seed ${kept.seed} is kept for ${recipe.from === asset.id ? asset.name : `all ${asset.category}`} and comes first. ` : ""}They run one after the other, a few minutes each.</p>
            </div>
            <details className="text-xs">
              <summary className="cursor-pointer text-muted-foreground hover:text-foreground">Advanced</summary>
              <div className="grid gap-3 pt-3 sm:grid-cols-3">
                <label className="space-y-1"><span>Seeds</span><Input value={seeds} onChange={(e) => setSeeds(e.target.value)} aria-invalid={!seedsOk} /></label>
                <label className="space-y-1"><span>Faces of the source mesh</span><Input type="number" min={setup.generate.limits.faces[0]} max={setup.generate.limits.faces[1]} step={10000} value={faces} onChange={(e) => setFaces(Number(e.target.value))} /></label>
                <label className="space-y-1"><span>Surface</span><select className={field} value={remesh} onChange={(e) => setRemesh(e.target.value)}><option value="solid">Closed and clean</option><option value="udf">Keep thin parts</option></select></label>
              </div>
            </details>
          </div>
        )}

        {stage.id === "retopo" && asset.route.includes("rig") && (
          <fieldset className="space-y-2 text-sm">
            <legend className="mb-2 font-medium">Kind of mesh</legend>
            {[["quads", "Even quads", "Bends well and is easy to edit. Small features such as the face get softer."], ["detail", "Follow the detail", "Triangles where the shape needs them: a sharper face and armour, but it bends less cleanly."]].map(([k, name, about]) => (
              <label key={k} className={`flex cursor-pointer gap-3 rounded-lg border p-3 ${topology === k ? "border-primary/60 bg-primary/5" : ""}`}>
                <input type="radio" name="topology" className="mt-0.5 size-4 accent-primary" checked={topology === k} onChange={() => setTopology(k)} />
                <span><span className="block font-medium">{name}</span><span className="block text-xs text-muted-foreground">{about}</span></span>
              </label>
            ))}
          </fieldset>
        )}
        {stage.id === "bake" && !asset.id.includes("-BLD-") && (
          <fieldset className="space-y-2 text-sm">
            <legend className="mb-2 font-medium">Colours from</legend>
            {[["references", "Your reference pictures", "Paints the four sides of the turnaround onto the model. Only places that no picture shows use the generated texture."], ["generated", "The generated model", "Uses the texture of the AI model alone."]].map(([k, name, about]) => (
              <label key={k} className={`flex cursor-pointer gap-3 rounded-lg border p-3 ${paint === k ? "border-primary/60 bg-primary/5" : ""}`}>
                <input type="radio" name="paint" className="mt-0.5 size-4 accent-primary" checked={paint === k} onChange={() => setPaint(k)} />
                <span><span className="block font-medium">{name}</span><span className="block text-xs text-muted-foreground">{about}</span></span>
              </label>
            ))}
          </fieldset>
        )}
        {stage.id === "retopo" && !asset.route.includes("rig") && (
          <label className="space-y-1 text-sm"><span className="block font-medium">Turn the front</span>
            <select className={field} value={turn} onChange={(e) => setTurn(Number(e.target.value))}>
              <option value={0}>Automatic</option><option value={90}>A quarter to its left</option><option value={180}>Half a turn</option><option value={270}>A quarter to its right</option>
            </select>
            <span className="block text-xs text-muted-foreground">Use this when the front view of the last version did not show the front.</span></label>
        )}

        {stage.id === "animate" && !corrected.trim() && <ClipChooser value={clips} onChange={setClips} />}
        {stage.id === "rig" && !corrected.trim() && <RigChooser value={rig} onChange={setRig} hasBody={hasBody} />}

        {stage.corrects && (
          <details className="text-xs">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">Use a file I corrected in Blender</summary>
            <label className="block space-y-1 pt-3">
              <span>Path inside this asset&apos;s folder</span>
              <Input placeholder="blender/my-fix.blend" value={corrected} onChange={(e) => setCorrected(e.target.value)} />
              <span className="block text-muted-foreground">Open the .blend file named in the technical details, fix it, and save it under a new name in the asset&apos;s folder. It is checked and becomes a new version.</span>
            </label>
          </details>
        )}

        {later.length > 0 && count === 1 && stage.id !== "weapon" && stage.id !== "body" && !!asset.run_ahead && (
          <label className="space-y-1 text-xs"><span className="font-medium">Afterwards</span>
            <select className={field} value={until} onChange={(e) => setUntil(e.target.value)}>
              <option value="">Stop for review</option>
              {later.map((s) => <option key={s.id} value={s.id}>Continue up to {s.title.toLowerCase()}</option>)}
            </select></label>
        )}

        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button disabled={busy || (stage.id === "references" && !Object.values(sources).some(Boolean)) || count < 1 || count > 6 || (generates && !seedsOk)} onClick={run}>
            {count > 6 ? "At most 6 candidates" : generates ? `Generate ${count} candidate${count === 1 ? "" : "s"}` : title}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
