"use client";

import { AppHeader } from "@/components/app-header";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Box, Check, Image as ImageIcon, Music, RefreshCw, RotateCcw, Search, X, MessageSquareWarning } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Media, fileUrl } from "@/components/media";
import type { Item, Review, Status } from "@/lib/db";

type Row = Item & { last_comment: string | null; reviews: number };

const COLUMNS: { status: Status; title: string; hint: string }[] = [
  { status: "to_review", title: "To review", hint: "Waiting for your verdict" },
  { status: "changes_requested", title: "Changes requested", hint: "Sent back with a note" },
  { status: "approved", title: "Approved", hint: "May go into assets/ and the docs" },
  { status: "rejected", title: "Rejected", hint: "Will not be used" },
];

const KIND_ICON = { image: ImageIcon, model: Box, audio: Music, video: ImageIcon };
const KINDS = [
  { key: "all", label: "All" },
  { key: "image", label: "2D" },
  { key: "model", label: "3D" },
  { key: "audio", label: "Audio" },
];

function fmt(v: unknown): string {
  if (Array.isArray(v)) return v.length ? v.map((x) => (typeof x === "number" ? +x.toFixed(2) : String(x))).join(" × ") : "none";
  if (typeof v === "number") return v > 1 && Number.isInteger(v) ? v.toLocaleString() : String(+v.toFixed(3));
  return String(v);
}

export default function Board() {
  const [items, setItems] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState("all");
  const [kind, setKind] = useState("all");
  const [query, setQuery] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [tab, setTab] = useState<Status>("to_review");
  const [askComment, setAskComment] = useState(false);
  const [dragId, setDragId] = useState<string | null>(null);
  const [overCol, setOverCol] = useState<Status | null>(null);

  const load = useCallback(async () => {
    const r = await fetch("/api/items", { cache: "no-store" });
    setItems((await r.json()).items);
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, 30_000); // pick up new candidates while the page is open
    return () => clearInterval(t);
  }, [load]);

  const rescan = async () => {
    const r = await (await fetch("/api/scan", { method: "POST" })).json();
    toast.success(`Scanned: ${r.found} items, ${r.added} new${r.gone ? `, ${r.gone} no longer on disk` : ""}`);
    load();
  };

  /** Drag and drop: a card dropped on a column is a verdict. "Changes requested" needs a note, so it opens the card. */
  const moveTo = async (id: string, status: Status, undoable = true) => {
    const it = items.find((i) => i.id === id);
    if (!it || it.status === status) return;
    if (status === "changes_requested") {
      setAskComment(true);
      setOpenId(id);
      toast.info("Write what should change, then press Request changes.");
      return;
    }
    const before = it.status;
    setItems((all) => all.map((x) => (x.id === id ? { ...x, status } : x)));
    const r = await fetch(`/api/items/${encodeURIComponent(id)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ verdict: status, comment: "", actor: "owner" }),
    });
    const d = await r.json();
    if (!r.ok) {
      setItems((all) => all.map((x) => (x.id === id ? { ...x, status: before } : x)));
      return toast.error(d.error);
    }
    setItems((all) => all.map((x) => (x.id === id ? { ...x, ...d.item } : x)));
    toast.success(`${it.asset_id} ${it.slot}: ${status.replace("_", " ")}`, {
      action: undoable && before !== "changes_requested" ? { label: "Undo", onClick: () => moveTo(id, before, false) } : undefined,
      duration: undoable ? 10_000 : undefined,
    });
  };

  const categories = useMemo(() => ["all", ...Array.from(new Set(items.map((i) => i.category)))], [items]);
  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter(
      (i) =>
        (category === "all" || i.category === category) &&
        (kind === "all" || i.kind === kind) &&
        (!q || `${i.asset_id} ${i.asset_name} ${i.slot} ${i.title}`.toLowerCase().includes(q)),
    );
  }, [items, category, kind, query]);

  const open = items.find((i) => i.id === openId) ?? null;
  const column = open ? visible.filter((i) => i.status === open.status) : [];

  const shown = visible.filter((i) => i.status === tab);
  const groups = useMemo(() => {
    const by = new Map<string, Row[]>();
    for (const i of shown) by.set(i.asset_id, [...(by.get(i.asset_id) ?? []), i]);
    return [...by.values()].sort((a, b) => Number(a[0].kind === "audio") - Number(b[0].kind === "audio")); // pictures first
  }, [shown]);

  return (
    <main className="flex h-screen flex-col">
      <AppHeader page="review">
        <div className="relative w-64">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input aria-label="Search" placeholder="Search name, ID or slot" value={query} onChange={(e) => setQuery(e.target.value)} className="pl-8" />
        </div>
        <Button size="sm" variant="ghost" onClick={rescan} title="Look for new files on disk"><RefreshCw className="size-4" /> Rescan</Button>
      </AppHeader>

      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b px-5 py-3">
        <div role="tablist" aria-label="Status" className="flex gap-1 rounded-lg bg-muted/50 p-1">
          {COLUMNS.map((col) => {
            const count = visible.filter((i) => i.status === col.status).length, on = tab === col.status;
            return (
              <button key={col.status} role="tab" aria-selected={on} title={dragId ? `Drop here: ${col.title.toLowerCase()}` : col.hint} onClick={() => setTab(col.status)}
                onDragOver={(e) => { if (!dragId) return; e.preventDefault(); e.dataTransfer.dropEffect = "move"; if (overCol !== col.status) setOverCol(col.status); }}
                onDragLeave={() => setOverCol(null)}
                onDrop={(e) => {
                  e.preventDefault();
                  const id = e.dataTransfer.getData("text/x-review-item") || dragId;
                  setOverCol(null);
                  setDragId(null);
                  if (id) moveTo(id, col.status);
                }}
                className={`flex h-8 items-center gap-2 rounded-md px-3 text-sm font-medium transition ${on ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"} ${overCol === col.status ? "ring-2 ring-primary" : ""}`}>
                {col.title}
                <span className={`rounded-full px-1.5 text-xs tabular-nums ${col.status === "to_review" && count ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"}`}>{count}</span>
              </button>
            );
          })}
        </div>
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Category">
          {categories.map((c) => (
            <button key={c} aria-pressed={c === category} onClick={() => setCategory(c)}
              className={`h-7 rounded-full px-3 text-[13px] capitalize transition ${c === category ? "bg-secondary text-foreground" : "text-muted-foreground hover:text-foreground"}`}>
              {c === "ui" ? "UI" : c.replace("-", " ")}
            </button>
          ))}
        </div>
        <select aria-label="Kind of file" value={kind} onChange={(e) => setKind(e.target.value)} className="ml-auto h-8 rounded-md border bg-background px-2 text-sm">
          {KINDS.map((k) => <option key={k.key} value={k.key}>{k.key === "all" ? "Every kind" : k.label}</option>)}
        </select>
      </div>

      <section role="tabpanel" className="min-h-0 flex-1 overflow-y-auto px-5 py-5">
        {loading && <p className="text-sm text-muted-foreground">Loading…</p>}
        {!loading && !shown.length && (
          <div className="flex h-full flex-col items-center justify-center gap-1 text-center">
            <p className="font-medium">{query || category !== "all" || kind !== "all" ? "Nothing matches these filters" : tab === "to_review" ? "Nothing is waiting for you" : "Nothing here"}</p>
            <p className="text-sm text-muted-foreground">{COLUMNS.find((c) => c.status === tab)!.hint}</p>
          </div>
        )}
        <div className="space-y-8">
          {groups.map((g) => (
            <section key={g[0].asset_id}>
              <h2 className="mb-3 flex items-baseline gap-2 text-sm font-semibold">
                <span className="inline-block first-letter:uppercase">{g[0].asset_name}</span>
                {g[0].kind !== "audio" && <span className="font-mono text-xs font-normal text-muted-foreground">{g[0].asset_id}</span>}
              </h2>
              <div className={g[0].kind === "audio" ? "space-y-2" : "grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-3"}>
                {g.map((i) => (
                  <Card key={i.id} item={i} dragging={dragId === i.id} onOpen={() => setOpenId(i.id)} onDecide={(s) => moveTo(i.id, s)}
                    onDragStart={() => setDragId(i.id)} onDragEnd={() => { setDragId(null); setOverCol(null); }} />
                ))}
              </div>
            </section>
          ))}
        </div>
      </section>

      {open && (
        <ReviewDialog
          key={open.id}
          item={open}
          focusComment={askComment}
          onClose={() => {
            setOpenId(null);
            setAskComment(false);
          }}
          onStep={(d) => {
            const at = column.findIndex((i) => i.id === open.id);
            const next = column[at + d];
            if (next) setOpenId(next.id);
          }}
          onChanged={(updated) => {
            if (open.status === "to_review" && updated.status !== "to_review") {
              const at = column.findIndex((i) => i.id === open.id);
              setAskComment(false);
              setOpenId((column[at + 1] ?? column[at - 1])?.id ?? null); // straight on to the next one that waits
            }
            setItems((all) => all.map((x) => (x.id === updated.id ? { ...x, ...updated } : x)));
          }}
        />
      )}
    </main>
  );
}

function Card({ item, dragging, onOpen, onDecide, onDragStart, onDragEnd }: {
  item: Row;
  dragging: boolean;
  onOpen: () => void;
  onDecide: (s: Status) => void;
  onDragStart: () => void;
  onDragEnd: () => void;
}) {
  const Icon = KIND_ICON[item.kind] ?? ImageIcon;
  const drag = {
    draggable: true, onDragEnd,
    onDragStart: (e: React.DragEvent) => { e.dataTransfer.setData("text/x-review-item", item.id); e.dataTransfer.effectAllowed = "move"; onDragStart(); },
  };
  const buttons = item.status === "to_review" && (
    <div className="flex gap-1">
      <Button size="sm" variant="secondary" onClick={() => onDecide("approved")}><Check className="size-4" /> Approve</Button>
      <Button size="sm" variant="ghost" onClick={() => onDecide("changes_requested")}>Changes…</Button>
      <Button size="icon-sm" variant="ghost" aria-label={`Reject ${item.title}`} title="Reject" onClick={() => onDecide("rejected")}><X className="size-4" /></Button>
    </div>
  );
  const comment = item.last_comment && <p className="line-clamp-2 text-xs text-muted-foreground">“{item.last_comment}”</p>;
  if (item.kind === "audio") {
    return (
      <div {...drag} className={`flex flex-wrap items-center gap-3 rounded-lg border bg-card px-3 py-2 ${dragging ? "opacity-40" : ""}`}>
        <Icon className="size-4 shrink-0 text-muted-foreground" />
        <button onClick={onOpen} className="min-w-0 text-left hover:underline"><span className="block truncate text-sm">Take {item.title.split("-").pop()}</span></button>
        <audio controls preload="none" src={fileUrl(item.path)} className="h-8 min-w-60 flex-1" aria-label={item.title} />
        {comment}
        {buttons}
      </div>
    );
  }
  return (
    <article {...drag} className={`flex flex-col overflow-hidden rounded-lg border bg-card transition hover:border-primary/50 ${dragging ? "opacity-40" : ""}`}>
      <button onClick={onOpen} className="text-left focus-visible:outline-2 focus-visible:outline-ring">
        <span className="flex aspect-[4/3] items-center justify-center bg-black/30">
          {item.thumb ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={fileUrl(item.thumb)} alt="" loading="lazy" draggable={false} className="h-full w-full object-contain" />
          ) : <Icon className="size-8 text-muted-foreground" />}
        </span>
        <span className="flex items-baseline justify-between gap-2 px-3 pt-2.5">
          <span className="truncate text-sm font-medium">{item.title}</span>
          <span className="shrink-0 font-mono text-[11px] text-muted-foreground">{item.slot}</span>
        </span>
      </button>
      <div className="space-y-2 px-3 pb-3 pt-1">{comment}{buttons}</div>
    </article>
  );
}

function ReviewDialog({
  item,
  focusComment,
  onClose,
  onStep,
  onChanged,
}: {
  item: Row;
  focusComment?: boolean;
  onClose: () => void;
  onStep: (d: number) => void;
  onChanged: (i: Item) => void;
}) {
  const [hist, setHist] = useState<Review[]>([]);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [ref, setRef] = useState(0);

  useEffect(() => {
    fetch(`/api/items/${encodeURIComponent(item.id)}`, { cache: "no-store" })
      .then((r) => r.json())
      .then((d) => setHist(d.history ?? []));
  }, [item.id]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "TEXTAREA") return;
      if (e.key === "ArrowRight") onStep(1);
      if (e.key === "ArrowLeft") onStep(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onStep]);

  const decide = async (verdict: Status) => {
    setBusy(true);
    const r = await fetch(`/api/items/${encodeURIComponent(item.id)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ verdict, comment, actor: "owner" }),
    });
    const d = await r.json();
    setBusy(false);
    if (!r.ok) return toast.error(d.error);
    setHist(d.history);
    setComment("");
    onChanged(d.item);
    toast.success(`${item.asset_id} ${item.slot}: ${verdict.replace("_", " ")}`);
  };

  const meta = Object.entries(item.meta).filter(([, v]) => v !== undefined && v !== null && v !== "");
  const reference = item.refs[ref];

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="flex h-[92vh] max-w-[96vw] flex-col gap-3 sm:max-w-[96vw]">
        <DialogHeader>
          <DialogTitle className="flex flex-wrap items-center gap-2">
            {item.asset_name}
            <Badge variant="outline" className="font-mono">{item.asset_id}</Badge>
            <Badge variant="secondary">{item.slot} · {item.title}</Badge>
            <Badge>{item.status.replace("_", " ")}</Badge>
          </DialogTitle>
          <DialogDescription className="font-mono text-xs">{item.path} · ← → for the previous or next card</DialogDescription>
        </DialogHeader>

        <div className="grid min-h-0 flex-1 grid-cols-[1fr_340px] gap-4">
          <Tabs defaultValue="candidate" className="flex min-h-0 flex-col">
            <TabsList>
              <TabsTrigger value="candidate">Candidate</TabsTrigger>
              {item.media.map((m) => (
                <TabsTrigger key={m.path} value={m.path}>{m.label}</TabsTrigger>
              ))}
              {item.refs.length > 0 && <TabsTrigger value="compare">Compare with reference</TabsTrigger>}
            </TabsList>
            <TabsContent value="candidate" className="min-h-0 flex-1 rounded-lg bg-black/30 p-2">
              <Media path={item.path} kind={item.kind} poster={item.thumb} />
            </TabsContent>
            {item.media.map((m) => (
              <TabsContent key={m.path} value={m.path} className="min-h-0 flex-1 rounded-lg bg-black/30 p-2">
                <Media path={m.path} kind={m.kind} />
              </TabsContent>
            ))}
            {item.refs.length > 0 && (
              <TabsContent value="compare" className="flex min-h-0 flex-1 flex-col gap-2">
                <div className="flex gap-1">
                  {item.refs.map((r, n) => (
                    <Button key={r.path} size="sm" variant={n === ref ? "secondary" : "ghost"} onClick={() => setRef(n)}>{r.label}</Button>
                  ))}
                </div>
                <div className="grid min-h-0 flex-1 grid-cols-2 gap-2">
                  <div className="min-h-0 rounded-lg bg-black/30 p-2"><Media path={item.path} kind={item.kind} poster={item.thumb} /></div>
                  <div className="min-h-0 rounded-lg bg-black/30 p-2">{reference && <Media path={reference.path} kind="image" />}</div>
                </div>
              </TabsContent>
            )}
          </Tabs>

          <aside className="flex min-h-0 flex-col gap-4 overflow-y-auto pr-1">
            <div className="space-y-2 rounded-lg border p-3">
              <Textarea
                placeholder="Comment. Required when you request changes: say what should change."
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                rows={4}
                autoFocus={focusComment}
                className={focusComment && !comment ? "ring-2 ring-primary/70" : undefined}
              />
              <div className="grid grid-cols-2 gap-2">
                <Button disabled={busy} onClick={() => decide("approved")} className="bg-emerald-600 text-white hover:bg-emerald-500">
                  <Check className="size-4" /> Approve
                </Button>
                <Button disabled={busy} variant="secondary" onClick={() => decide("changes_requested")}>
                  <MessageSquareWarning className="size-4" /> Request changes
                </Button>
                <Button disabled={busy} variant="destructive" onClick={() => decide("rejected")}>
                  <X className="size-4" /> Reject
                </Button>
                <Button disabled={busy || item.status === "to_review"} variant="ghost" onClick={() => decide("to_review")}>
                  <RotateCcw className="size-4" /> Back to review
                </Button>
              </div>
            </div>

            {meta.length > 0 && (
              <div>
                <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Details</h3>
                <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
                  {meta.map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-muted-foreground">{k.replaceAll("_", " ")}</dt>
                      <dd className="break-all font-mono">{fmt(v)}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            )}

            {item.pipeline_notes && (
              <div>
                <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Pipeline notes ({item.pipeline_status})</h3>
                <p className="text-sm">{item.pipeline_notes}</p>
              </div>
            )}

            <div>
              <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">History</h3>
              {hist.length === 0 && <p className="text-xs text-muted-foreground">No verdicts yet.</p>}
              <ol className="space-y-2">
                {hist.map((h) => (
                  <li key={h.id} className="rounded-md bg-muted/50 p-2 text-xs">
                    <div className="flex justify-between">
                      <span className="font-medium">
                        {h.verdict === "comment" ? "comment" : h.verdict.replace("_", " ")}
                        {h.author && h.author !== "owner" && <span className="ml-1 font-normal text-muted-foreground">by {h.author}</span>}
                      </span>
                      <span className="text-muted-foreground">{new Date(h.at).toLocaleString()}</span>
                    </div>
                    {h.comment && <p className="mt-1 whitespace-pre-line">{h.comment}</p>}
                  </li>
                ))}
              </ol>
            </div>
          </aside>
        </div>
      </DialogContent>
    </Dialog>
  );
}
