"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Download, Loader2, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "./types";

export interface Choice { clip: string; in_place: boolean; mirror: boolean; trim: [number, number]; speed: number }
export type Choices = Record<string, Choice>;
interface Clip { id: string; title: string; provider: string; source?: { params?: string } }
interface Provider { id: string; title: string; ready: boolean; about: string }
export interface Library { slots: string[]; providers: Provider[]; clips: Clip[]; incoming: string[]; incoming_folder: string }

const field = "h-8 w-full rounded-md border bg-background px-2 text-sm";
const SLOT: Record<string, string> = { idle: "Stand", move: "Walk", run: "Run", attack: "Attack", hit: "Get hit", death: "Fall" };
const LOOPS = ["idle", "move", "run"];

export function useLibrary() {
  const [library, setLibrary] = useState<Library | null>(null);
  const load = useCallback(() => api<Library>("animations").then(setLibrary).catch((e: Error) => { toast.error(e.message); }), []);
  useEffect(() => { load(); }, [load]);
  return { library, load };
}

/** Which clip each movement uses. A movement without one gets the placeholder that is made by formula. */
export function ClipChooser({ value, onChange }: { value: Choices; onChange: (v: Choices) => void }) {
  const { library, load } = useLibrary();
  if (!library) return <p className="text-sm text-muted-foreground" role="status">Reading the animation library…</p>;
  const set = (slot: string, change: Partial<Choice> | null) => {
    const next = { ...value };
    if (!change || change.clip === "") delete next[slot];
    else next[slot] = { ...(value[slot] ?? { clip: "", in_place: LOOPS.includes(slot), mirror: false, trim: [0, 100], speed: 1 }), ...change };
    onChange(next);
  };
  return (
    <div className="space-y-5 text-sm">
      <fieldset className="space-y-2">
        <legend className="mb-2 font-medium">Clip for each movement</legend>
        {library.slots.map((slot) => {
          const c = value[slot];
          return (
            <div key={slot} className={`rounded-lg border p-3 ${c ? "border-primary/60 bg-primary/5" : ""}`}>
              <label className="flex items-center gap-3">
                <span className="w-20 font-medium">{SLOT[slot] ?? slot}</span>
                <select aria-label={`Clip for ${SLOT[slot] ?? slot}`} className={field} value={c?.clip ?? ""} onChange={(e) => set(slot, { clip: e.target.value })}>
                  <option value="">Placeholder</option>
                  {library.clips.map((x) => <option key={x.id} value={x.id}>{x.title}{x.provider === "mixamo" ? " (Mixamo)" : ""}</option>)}
                </select>
              </label>
              {c && (
                <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 pl-[92px] text-xs">
                  <label className="flex items-center gap-1.5" title="Takes out the way that the figure walks. The game moves the unit itself."><input type="checkbox" className="accent-primary" checked={c.in_place} onChange={(e) => set(slot, { in_place: e.target.checked })} /> On the spot</label>
                  <label className="flex items-center gap-1.5"><input type="checkbox" className="accent-primary" checked={c.mirror} onChange={(e) => set(slot, { mirror: e.target.checked })} /> Mirrored</label>
                  <span className="flex items-center gap-1.5">Use
                    <Input aria-label={`${SLOT[slot]}: start in percent`} type="number" min={0} max={98} className="h-7 w-16 text-xs" value={c.trim[0]} onChange={(e) => set(slot, { trim: [Number(e.target.value), c.trim[1]] })} /> to
                    <Input aria-label={`${SLOT[slot]}: end in percent`} type="number" min={2} max={100} className="h-7 w-16 text-xs" value={c.trim[1]} onChange={(e) => set(slot, { trim: [c.trim[0], Number(e.target.value)] })} /> %</span>
                  <label className="flex items-center gap-1.5">Speed <Input type="number" min={0.25} max={4} step={0.05} className="h-7 w-16 text-xs" value={c.speed} onChange={(e) => set(slot, { speed: Number(e.target.value) })} /></label>
                </div>
              )}
            </div>
          );
        })}
      </fieldset>
      <AddClips library={library} load={load} />
    </div>
  );
}

function AddClips({ library, load }: { library: Library; load: () => void }) {
  const [busy, setBusy] = useState("");
  const [query, setQuery] = useState("");
  const [asked, setAsked] = useState("");
  const [overdrive, setOverdrive] = useState("");
  const [found, setFound] = useState<{ id: string; title: string }[] | null>(null);
  const mixamo = library.providers.find((p) => p.id === "mixamo")!;
  const work = async <T,>(what: string, path: string, body: unknown, done?: string) => {
    setBusy(what);
    try {
      const r = await api<T>(`animations/${path}`, body);
      if (done) { toast.success(done); load(); }
      return r;
    } catch (e) { toast.error((e as Error).message, { duration: 12000 }); } finally { setBusy(""); }
  };
  const search = async () => {
    const r = await work<{ found: { id: string; title: string }[] }>("search", "search", { query });
    if (r) { setFound(r.found); setAsked(query); }
  };
  return (
    <details className="rounded-lg border p-3" open={library.clips.length === 0}>
      <summary className="cursor-pointer font-medium">Add clips to the library</summary>
      <div className="space-y-4 pt-3 text-xs">
        <section className="space-y-2">
          <p className="text-muted-foreground">Put .fbx, .glb or .blend files into <code>{library.incoming_folder}</code>. Clips for a Mixamo skeleton and clips for our own both work.</p>
          {library.incoming.map((f) => (
            <div key={f} className="flex items-center justify-between gap-3"><span className="truncate">{f}</span>
              <Button type="button" size="sm" variant="secondary" disabled={!!busy} onClick={() => work(f, "import", { file: f }, `${f} is in the library`)}>{busy === f ? <Loader2 className="size-4 animate-spin" /> : "Add"}</Button></div>
          ))}
          {!library.incoming.length && <Button type="button" size="sm" variant="ghost" onClick={load}>Look again</Button>}
        </section>
        <section className="space-y-2 border-t pt-3">
          <p className="font-medium">Search on Mixamo</p>
          {!mixamo.ready ? <p className="text-muted-foreground">{mixamo.about}</p> : (
            <>
              <div className="flex gap-2">
                <Input aria-label="Search on Mixamo" placeholder="orc walk" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); search(); } }} />
                <Button type="button" variant="secondary" disabled={!!busy || !query.trim()} onClick={search}>{busy === "search" ? <Loader2 className="size-4 animate-spin" /> : <Search className="size-4" />} Search</Button>
                <Button type="button" variant="ghost" disabled={!!busy} onClick={() => work("session", "session", {}, "Signed in, and the page answers")}>{busy === "session" ? <Loader2 className="size-4 animate-spin" /> : "Test the connection"}</Button>
              </div>
              <label className="flex items-center gap-2 text-muted-foreground">Overdrive <Input type="number" min={0} max={100} className="h-7 w-20 text-xs" placeholder="as is" value={overdrive} onChange={(e) => setOverdrive(e.target.value)} /></label>
              {found && !found.length && <p className="text-muted-foreground">Nothing found.</p>}
              <ul className="max-h-48 space-y-1 overflow-y-auto">{found?.map((f) => (
                <li key={f.id} className="flex items-center justify-between gap-3"><span className="truncate">{f.title}</span>
                  <Button type="button" size="sm" variant="ghost" aria-label={`Download ${f.title}`} disabled={!!busy}
                    onClick={() => work(f.id, "fetch", { id: f.id, title: f.title, query: asked, settings: overdrive === "" ? {} : { overdrive: Number(overdrive) } }, `${f.title} is in the library`)}>
                    {busy === f.id ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />}</Button></li>
              ))}</ul>
            </>
          )}
        </section>
      </div>
    </details>
  );
}

export interface RigChoice { provider: "rigify" | "mixamo"; upload: "plain" | "skeleton"; rigged: string }

/** Who fits the skeleton. Both ways end with the same bones. */
export function RigChooser({ value, onChange, hasBody }: { value: RigChoice; onChange: (v: RigChoice) => void; hasBody: boolean }) {
  const { library } = useLibrary();
  const mixamo = library?.providers.find((p) => p.id === "mixamo");
  const ways: [RigChoice["provider"], string, string][] = [
    ["rigify", "On this machine", "Finds the joints on the figure and adds a Rigify control rig for animators. Nothing leaves the machine."],
    ["mixamo", "Mixamo", "Sends only the plain rigging body, takes back joints and skin weights and puts them on our skeleton."]];
  return (
    <fieldset className="space-y-2 text-sm">
      <legend className="mb-2 font-medium">Who fits the skeleton</legend>
      {ways.map(([k, name, about]) => (
        <label key={k} className={`flex cursor-pointer gap-3 rounded-lg border p-3 ${value.provider === k ? "border-primary/60 bg-primary/5" : ""}`}>
          <input type="radio" name="provider" className="mt-0.5 size-4 accent-primary" checked={value.provider === k} onChange={() => onChange({ ...value, provider: k })} />
          <span><span className="block font-medium">{name}</span><span className="block text-xs text-muted-foreground">{about}</span></span>
        </label>
      ))}
      {value.provider === "mixamo" && (
        <div className="space-y-3 rounded-lg border p-3 text-xs">
          {!hasBody && <p className="text-primary">First make the rigging body: the optional step before this one.</p>}
          <label className="block space-y-1"><span>Rigged file from mixamo.com, inside this asset&apos;s folder</span>
            <Input placeholder="mixamo/rigged.fbx" value={value.rigged} onChange={(e) => onChange({ ...value, rigged: e.target.value })} />
            <span className="block text-muted-foreground">Upload the body.fbx of the rigging body by hand, download it as FBX with skin, and name it here.</span></label>
          {!value.rigged && (mixamo?.ready ? (
            <label className="block space-y-1"><span>Or let the browser upload it</span>
              <select className={field} value={value.upload} onChange={(e) => onChange({ ...value, upload: e.target.value as RigChoice["upload"] })}>
                <option value="plain">Mixamo finds the joints; it may ask for markers and then stops</option>
                <option value="skeleton">With our joints, no markers needed</option></select></label>
          ) : <p className="text-muted-foreground">Upload by itself: {mixamo?.about}</p>)}
        </div>
      )}
    </fieldset>
  );
}
