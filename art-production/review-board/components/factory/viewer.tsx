"use client";

import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { fileUrl } from "@/components/media";

const LIGHTS = { studio: "Studio light", game: "Game light", rim: "Back light", flat: "Flat light" } as const;
const MAPS = { lit: "Textured", map: "Base colour", normalMap: "Normal", roughnessMap: "Roughness", metalnessMap: "Metallic", aoMap: "Occlusion", clay: "Clay" } as const;
type Light = keyof typeof LIGHTS;
type MapView = keyof typeof MAPS;

interface Stage3D {
  scene: THREE.Scene; camera: THREE.PerspectiveCamera; controls: OrbitControls; renderer: THREE.WebGLRenderer; lights: THREE.Group;
  environment: THREE.Texture; model?: THREE.Object3D; skeleton?: THREE.SkeletonHelper; mixer?: THREE.AnimationMixer; clips: THREE.AnimationClip[];
}

function setLight(s: Stage3D, preset: Light) {
  s.lights.clear();
  const sun = (color: number, power: number, x: number, y: number, z: number) => {
    const l = new THREE.DirectionalLight(color, power);
    l.position.set(x, y, z);
    s.lights.add(l);
  };
  s.scene.environment = s.environment;
  s.scene.environmentIntensity = preset === "studio" ? 0.7 : preset === "game" ? 0.45 : preset === "rim" ? 0.12 : 1.2;
  if (preset === "studio") { sun(0xffffff, 1.6, 3, 5, 4); sun(0xbcd0ff, 0.5, -4, 2, 2); }
  if (preset === "game") sun(0xffe2b8, 3, -4, 7, 3);
  if (preset === "rim") { sun(0xffc58a, 4, 4, 4, -4); sun(0x8fb4ff, 4, -4, 4, -4); }
}

/** One channel of the material as a flat picture. ORM packs occlusion, roughness and metallic in R, G and B. */
function mapMaterial(source: THREE.MeshStandardMaterial, view: MapView): THREE.Material {
  if (view === "clay") return new THREE.MeshStandardMaterial({ color: 0xb8b2a8, roughness: 0.8 });
  const texture = source[view as "map"];
  if (!texture) return new THREE.MeshBasicMaterial({ color: 0x552233 });
  const channel = { roughnessMap: "g", metalnessMap: "b", aoMap: "r" }[view as string];
  const m = new THREE.MeshBasicMaterial({ map: texture, toneMapped: false });
  if (channel) m.onBeforeCompile = (sh) => {
    sh.fragmentShader = sh.fragmentShader.replace("#include <map_fragment>", `#include <map_fragment>\n diffuseColor.rgb = vec3(texture2D(map, vMapUv).${channel});`);
  };
  m.customProgramCacheKey = () => view;
  return m;
}

function dispose(o: THREE.Object3D) {
  o.traverse((c) => {
    const mesh = c as THREE.Mesh;
    mesh.geometry?.dispose();
    for (const m of [mesh.material, mesh.userData.original].flat().filter(Boolean) as THREE.Material[]) {
      for (const v of Object.values(m)) if (v instanceof THREE.Texture) {
        v.dispose();
        if (v.image instanceof ImageBitmap) v.image.close(); // decoded pictures stay in memory otherwise
      }
      m.dispose();
    }
  });
}

/** GLB viewer for production work: wireframe, single texture maps, levels of detail, skeleton and clips. */
/** How far a building leans that was made from one picture taken from above, in radians. The next step stands it upright;
 *  here only the view is corrected. Floors and roofs should face up, and walls stand at a right angle to that. */
function lean(model: THREE.Object3D) {
  const area = new Float64Array(3600);
  const p = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  model.traverse((o) => {
    const g = (o as THREE.Mesh).geometry;
    if (!g?.index) return;
    const step = 3 * Math.max(1, Math.floor(g.index.count / 3 / 60_000));
    for (let i = 0; i + 2 < g.index.count; i += step) {
      p.forEach((v, k) => v.fromBufferAttribute(g.attributes.position, g.index!.getX(i + k)));
      const n = p[1].sub(p[0]).cross(p[2].sub(p[0]));
      const flat = Math.hypot(n.y, n.z);
      if (flat > 0.98 * n.length()) area[Math.floor(((Math.atan2(n.z, n.y) / Math.PI + 2) % 2) * 1800) % 3600] += flat; // tenths of a degree
    }
  });
  let best = 0, most = 0;
  for (let t = 0; t <= 450; t++) {
    let sum = 0;
    for (let q = 0; q < 4; q++) for (let d = -8; d <= 8; d++) sum += area[(t + q * 900 + d + 3600) % 3600] * (1 - Math.abs(d) / 9);
    if (sum > most) { most = sum; best = t; }
  }
  return (best / 1800) * Math.PI;
}

export function FactoryViewer({ models }: { models: { label: string; path: string }[] }) {
  const host = useRef<HTMLDivElement>(null);
  const stage = useRef<Stage3D | null>(null);
  const framed = useRef(false);
  const [level, setLevel] = useState(0);
  const [light, setLightName] = useState<Light>("studio");
  const [view, setView] = useState<MapView>("lit");
  const [wire, setWire] = useState(false);
  const [bones, setBones] = useState(false);
  const [clip, setClip] = useState("");
  const [state, setState] = useState<{ path: string; error?: string; triangles: number; bones: number; clips: string[] } | null>(null);
  const path = models[Math.min(level, models.length - 1)].path;
  const loaded = state?.path === path && !state.error;

  useEffect(() => {
    const el = host.current!;
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x1c1f24);
    const pmrem = new THREE.PMREMGenerator(renderer);
    const environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    const camera = new THREE.PerspectiveCamera(35, 1, 0.01, 200);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    const lights = new THREE.Group();
    scene.add(lights, new THREE.GridHelper(4, 8, 0x55606e, 0x343a44));
    const s: Stage3D = { scene, camera, controls, renderer, lights, environment, clips: [] };
    stage.current = s;
    const timer = new THREE.Timer();
    renderer.setAnimationLoop(() => {
      timer.update();
      s.mixer?.update(timer.getDelta());
      controls.update();
      renderer.render(scene, camera);
    });
    const fit = () => {
      const { clientWidth: w, clientHeight: h } = el;
      if (!w || !h) return;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    const watch = new ResizeObserver(fit);
    watch.observe(el);
    return () => {
      watch.disconnect();
      renderer.setAnimationLoop(null);
      if (s.model) dispose(s.model);
      controls.dispose();
      environment.dispose();
      pmrem.dispose();
      renderer.dispose();
      renderer.forceContextLoss(); // the browser would keep the graphics memory until it collects garbage
      renderer.domElement.remove();
      stage.current = null;
      framed.current = false;
    };
  }, []);

  useEffect(() => {
    let gone = false;
    new GLTFLoader().loadAsync(fileUrl(path)).then((g) => {
      const s = stage.current;
      if (gone || !s) return dispose(g.scene);
      if (s.model) { s.scene.remove(s.model); dispose(s.model); }
      if (s.skeleton) { s.scene.remove(s.skeleton); s.skeleton.dispose(); }
      let triangles = 0;
      const joints = new Set<THREE.Bone>();
      g.scene.traverse((o) => {
        const m = o as THREE.SkinnedMesh;
        if (!m.isMesh) return;
        triangles += (m.geometry.index?.count ?? m.geometry.attributes.position.count) / 3;
        m.userData.original = m.material;
        m.frustumCulled = false;
        m.skeleton?.bones.forEach((b) => joints.add(b));
      });
      if (/\/buildings\/.*\/(generate|inspect)\//.test("/" + path)) g.scene.rotation.x = -lean(g.scene);
      s.model = g.scene;
      s.scene.add(g.scene);
      s.skeleton = new THREE.SkeletonHelper(g.scene);
      (s.skeleton.material as THREE.LineBasicMaterial).depthTest = false;
      s.skeleton.renderOrder = 5;
      s.scene.add(s.skeleton);
      s.mixer = new THREE.AnimationMixer(g.scene);
      s.clips = g.animations;
      if (!framed.current) {
        const box = new THREE.Box3().setFromObject(g.scene);
        const c = box.getCenter(new THREE.Vector3());
        const r = box.getSize(new THREE.Vector3()).length();
        s.camera.position.set(c.x + r * 0.7, c.y + r * 0.35, c.z + r * 1.35);
        s.controls.target.copy(c);
        framed.current = true;
      }
      setState({ path, triangles, bones: joints.size, clips: g.animations.map((a) => a.name) });
    }).catch((e: Error) => { if (!gone) setState({ path, error: e.message, triangles: 0, bones: 0, clips: [] }); });
    return () => { gone = true; };
  }, [path]);

  useEffect(() => { if (stage.current) setLight(stage.current, light); }, [light, state]);

  useEffect(() => {
    const s = stage.current;
    if (!s?.model) return;
    s.model.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      const original = m.userData.original as THREE.MeshStandardMaterial;
      if (m.material !== original) (m.material as THREE.Material).dispose();
      m.material = view === "lit" ? original : mapMaterial(original, view);
      (m.material as THREE.MeshStandardMaterial).wireframe = wire;
    });
    if (s.skeleton) s.skeleton.visible = bones;
  }, [view, wire, bones, state]);

  useEffect(() => {
    const s = stage.current;
    if (!s?.mixer) return;
    s.mixer.stopAllAction();
    const found = s.clips.find((c) => c.name === clip);
    if (found) s.mixer.clipAction(found).play();
  }, [clip, state]);

  const pick = "h-8 rounded-md border bg-background/80 px-2 text-xs backdrop-blur";
  const toggle = (on: boolean, set: (v: boolean) => void, label: string) => (
    <button aria-pressed={on} onClick={() => set(!on)} className={`${pick} ${on ? "border-primary text-primary" : ""}`}>{label}</button>
  );
  return (
    <div className="relative h-full overflow-hidden rounded-lg bg-[#1c1f24]">
      <div ref={host} className="absolute inset-0" />
      <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
        <select aria-label="Surface" className={pick} value={view} onChange={(e) => setView(e.target.value as MapView)}>
          {Object.entries(MAPS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select aria-label="Light" className={pick} value={light} onChange={(e) => setLightName(e.target.value as Light)}>
          {Object.entries(LIGHTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {toggle(wire, setWire, "Wireframe")}
        {loaded && state.bones > 0 && toggle(bones, setBones, "Skeleton")}
      </div>
      {models.length > 1 && (
        <div className="absolute right-3 top-3 flex gap-1.5" role="group" aria-label="Detail level">
          {models.map((m, i) => <button key={m.path} aria-pressed={i === level} onClick={() => setLevel(i)} className={`${pick} ${i === level ? "border-primary text-primary" : ""}`}>{m.label}</button>)}
        </div>
      )}
      {loaded && state.clips.length > 0 && (
        <div className="absolute inset-x-3 bottom-3 flex flex-wrap justify-center gap-1.5" role="group" aria-label="Animation">
          {["", ...state.clips].map((c) => <button key={c} aria-pressed={clip === c} onClick={() => setClip(c)} className={`${pick} capitalize ${clip === c ? "border-primary text-primary" : ""}`}>{c || "Rest pose"}</button>)}
        </div>
      )}
      {loaded && state.clips.length === 0 && <span className="absolute bottom-3 right-3 text-xs text-muted-foreground">{Math.round(state.triangles).toLocaleString()} triangles{state.bones ? `, ${state.bones} bones` : ""}</span>}
      {!loaded && <p className="absolute inset-0 flex items-center justify-center text-sm text-muted-foreground">{state?.path === path && state.error ? `The model could not be loaded: ${state.error}` : "Loading model…"}</p>}
    </div>
  );
}
