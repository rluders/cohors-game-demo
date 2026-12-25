"use client";

import { createElement, useEffect, useRef, useState } from "react";

type Obj = { name?: string; visible: boolean; traverse: (f: (o: Obj) => void) => void };

/** Hide collision helpers (Godot's "-colonly"/"-col" naming): they are not part of the look. */
function hideColliders(el: HTMLElement) {
  const sym = Object.getOwnPropertySymbols(el).find((s) => s.description === "scene");
  const scene = sym ? (el as unknown as Record<symbol, Obj>)[sym] : null;
  let hidden = 0;
  scene?.traverse((o) => {
    if (o.name && /-(colonly|convcolonly|col)$/i.test(o.name)) {
      o.visible = false;
      hidden++;
    }
  });
  if (hidden) (scene as unknown as { queueRender?: () => void })?.queueRender?.();
  return hidden;
}

/** <model-viewer> from Google, loaded on the client only. Orbit with the mouse, scroll to zoom. */
export function ModelViewer({ src, poster }: { src: string; poster?: string | null }) {
  const [ready, setReady] = useState(false);
  const [note, setNote] = useState("");
  const ref = useRef<HTMLElement | null>(null);

  useEffect(() => {
    import("@google/model-viewer").then(() => setReady(true));
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!ready || !el) return;
    const onLoad = () => {
      const n = hideColliders(el);
      setNote(n ? `${n} collision helper${n > 1 ? "s" : ""} hidden` : "");
    };
    el.addEventListener("load", onLoad);
    return () => el.removeEventListener("load", onLoad);
  }, [ready, src]);

  if (!ready) return <div className="flex h-full items-center justify-center text-sm text-muted-foreground">Loading 3D viewer…</div>;
  return (
    <div className="relative h-full w-full">
      {createElement("model-viewer", {
        ref,
        src,
        poster: poster ?? undefined,
        "camera-controls": true,
        "auto-rotate": true,
        "shadow-intensity": "1",
        exposure: "1",
        "environment-image": "neutral",
        "camera-orbit": "35deg 65deg auto",
        style: { width: "100%", height: "100%", background: "#1c1f24", borderRadius: "0.5rem" },
      })}
      {note && <span className="absolute bottom-2 left-2 rounded bg-black/60 px-2 py-0.5 text-[11px] text-muted-foreground">{note}</span>}
    </div>
  );
}
