#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright>=1.49", "pillow>=11"]
# ///
"""Drive the ChatGPT web UI (your own logged-in Chrome) to generate reference candidates.

Prompts come from the asset briefs (`### <ASSET-ID> — <Name>` + ```text block), the shared
blocks in the prompt standard and the reference kinds in `references.toml`. Results land in
`art-production/` as `review` candidates with a JSON sidecar recording prompt and provenance.

Subcommands:
  chrome   launch Chrome with a dedicated profile + remote debugging (log in once by hand)
  list     list asset IDs and candidate counts per reference kind
  kinds    list reference kinds from references.toml
  prompt   print the composed prompt for one asset ID and kind
  run      generate candidates (asset IDs/globs or --all, one or more --kinds)
  chats    list or forget remembered chats
  gallery  write a local HTML contact sheet of all candidates for review
  docs     write WebP previews and embed candidate galleries in the brief pages
"""
from __future__ import annotations

import argparse
import base64
import fnmatch
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BRIEFS_DIR = REPO / "website/content"  # one page per unit and building, plus the environment and UI briefs
STANDARD = REPO / "website/content/art-direction/comfyui-prompt-standard.mdx"
ART = REPO / "art-production"
CHATS_FILE = HERE / "chats.json"
KINDS_FILE = HERE / "references.toml"
BUILDING_STATS = REPO / "website/content/game-design/buildings/building-stat-baseline.mdx"
IMAGE_EXT = (".png", ".webp", ".jpg")

DEFAULT_CONFIG = {
    "project_url": "",
    "cdp_url": "http://127.0.0.1:9222",
    "chrome_binary": "google-chrome",
    "chrome_profile": str(Path.home() / ".local/share/cohors-chatgpt-chrome"),
    "delay_min": 60,
    "delay_max": 150,
    "max_jobs": 10,
    "chat_mode": "single",
    "rest_every": 8,
    "rest_minutes": 20,
    "limit_wait_minutes": 0,
    "limit_retries": 3,
    "limit_max_wait_hours": 14,
    "timeout": 900,
    "settle": 8,
    "min_image_px": 512,
    "prompt_prefix": "Generate one image. Landscape 3:2.",
    "selectors": {
        "composer": "#prompt-textarea, div.ProseMirror[contenteditable='true']",
        "send": "[data-testid='send-button'], button[aria-label='Send' i]",
        "stop": "[data-testid='stop-button'], button[aria-label*='Stop' i]",
        "file_input": "input[type='file'][accept='image/*'][multiple]",
        "assistant_turn": "[data-message-author-role='assistant'], [data-transcript-key='assistant-item']",
        "generated_image": "img[alt*='Generated image' i]",
    },
    "rate_limit_patterns": [
        "hit the limit", "hit the free plan limit", "plan limit", "reached our limit",
        "reached your limit", "limit for image", "image generation limit", "limit resets",
        "create more images", "try again later", "usage cap", "not enough usage",
        "more will be available",
    ],
}

CATEGORY_DIR = {"units": "characters", "buildings": "buildings", "vehicles": "vehicles",
                "environments": "concept-art", "ui": "ui"}


class RateLimited(RuntimeError):
    pass


# ---------------------------------------------------------------- config / briefs

def load_config(path: Path) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if path.exists():
        user = tomllib.loads(path.read_text())
        sel = user.pop("selectors", {})
        cfg.update(user)
        cfg["selectors"].update(sel)
    return cfg


@dataclass
class Kind:
    key: str
    slot: str
    title: str
    categories: list[str]
    needs: str | None = None
    prompt: str = ""
    category_prompt: dict[str, str] = field(default_factory=dict)
    category_suffix: dict[str, str] = field(default_factory=dict)
    exclude: list[str] = field(default_factory=list)
    also: list[str] = field(default_factory=list)  # more kinds whose newest image is attached too


def load_kinds() -> dict[str, Kind]:
    data = tomllib.loads(KINDS_FILE.read_text())
    return {k: Kind(key=k, **v) for k, v in data["kinds"].items()}


@dataclass
class Asset:
    id: str
    name: str
    prompt: str
    brief: Path
    category: str
    out_dir: Path = field(init=False)

    @property
    def group(self) -> str:  # e.g. H-units, O-buildings, ENV-environments, UI-ui
        return f"{self.id.split('-')[0]}-{self.category}"

    def __post_init__(self):
        sub = CATEGORY_DIR.get(self.category, "concept-art")
        self.out_dir = ART / sub / self.id.lower() / "chatgpt"

    def images(self, kind: str) -> list[Path]:
        return sorted(p for p in self.out_dir.glob(f"*-{kind}-*") if p.suffix in IMAGE_EXT)


ASSET_RE = re.compile(r"^###\s+([A-Z0-9-]+)\s+[—-]+\s+(.+?)\s*(?:\[!toc\])?\s*\n+```text\n(.+?)\n```", re.M | re.S)


def category_of(aid: str) -> str:
    """H-DOM-UNIT-04 -> vehicles: units 04 to 06 of each faction are tanks, ships and aircraft."""
    if "-UNIT-" in aid:
        return "vehicles" if int(aid.rsplit("-", 1)[1]) > 3 else "units"
    return "buildings" if "-BLD-" in aid else "environments" if aid.startswith("ENV-") else "ui"


def load_assets() -> dict[str, Asset]:
    assets: dict[str, Asset] = {}
    for mdx in sorted(BRIEFS_DIR.rglob("*.mdx")):
        for m in ASSET_RE.finditer(mdx.read_text()):
            aid, name, prompt = m.group(1), m.group(2), " ".join(m.group(3).split())
            assets[aid] = Asset(aid, name, prompt, mdx.relative_to(REPO), category_of(aid))
    return assets


def load_blocks() -> dict[str, str]:
    text = STANDARD.read_text()

    def inline_after(label: str) -> str:
        m = re.search(rf"\*\*{re.escape(label)}\*\*\s*\n+`([^`]+)`", text)
        return m.group(1).strip() if m else ""

    def fenced_after(heading: str) -> str:
        m = re.search(rf"^## {re.escape(heading)}\s*\n+```text\n(.+?)\n```", text, re.S | re.M)
        return " ".join(m.group(1).split()) if m else ""

    return {
        "style": inline_after("Cohors style block"),
        "H": inline_after("Human Dominion"),
        "O": inline_after("Orc Clans"),
        "ui": inline_after("Cohors UI block"),
        "negative": fenced_after("Negative prompt"),
        "ui_negative": fenced_after("UI negative prompt"),
    }


def load_footprints() -> dict[str, tuple[int, int]]:
    """Building name -> footprint cells (W, D) from the stat baseline table."""
    out = {}
    for m in re.finditer(r"^\|\s*([^|]+?)\s*\|(?:[^|\n]*\|)*?\s*(\d+)\s*[×x]\s*(\d+)\s*\|",
                         BUILDING_STATS.read_text(), re.M):
        out[m.group(1).lower()] = (int(m.group(2)), int(m.group(3)))
    return out


def fields(asset: Asset) -> dict[str, str]:
    f = {"id": asset.id, "name": asset.name, "footprint": "", "fw": "", "fd": "", "hmax": ""}
    fp = load_footprints().get(asset.name.lower()) if asset.category == "buildings" else None
    if fp:
        w, d = fp
        f.update(footprint=f"{w}×{d}", fw=str(w), fd=str(d), hmax=f"{0.8 * max(w, d):.0f}")
    return f


def applies(kind: Kind, asset: Asset) -> bool:
    return asset.category in kind.categories and asset.id not in kind.exclude


def compose(asset: Asset, kind: Kind, blocks: dict[str, str], prefix: str, extra: str = "") -> str:
    head = [prefix]
    fmt = fields(asset)
    suffix = kind.category_suffix.get(asset.category, "")
    if kind.needs is None:
        head.append(f"Asset {asset.id} ({asset.name}). Create the image now from this description; "
                    "do not ask questions or request uploads.")
        body = [asset.prompt]
    else:
        tpl = kind.category_prompt.get(asset.category, kind.prompt)
        head.append(f"Asset {asset.id} ({asset.name}). Create the image now; do not ask questions.")
        body = [" ".join(tpl.format(**fmt).split())]
    if suffix and (fmt["footprint"] or "{footprint}" not in suffix):
        body.append(" ".join(suffix.format(**fmt).split()))
    if extra:
        body.append(extra)
    tail = []
    if asset.id.startswith(("UI-SHOT", "UI-LOAD")):  # scene illustrations, not interface
        tail.append("Original Cohors design; do not imitate existing games, units, logos or recognizable IP.")
        tail.append("Avoid: any interface or HUD elements, text, letters, numbers, watermark, cartoon or anime "
                    "style, generic medieval fantasy, recognizable franchise designs.")
    elif asset.category == "ui":
        if blocks["ui"]:
            tail.append(f"Interface style: {blocks['ui']}.")
        tail.append("Original Cohors interface; do not imitate existing game UIs, logos or recognizable IP.")
        if blocks["ui_negative"]:
            tail.append(f"Avoid: {blocks['ui_negative']}.")
    else:
        if kind.needs is None:
            tail.append(f"Style: {blocks['style']}.")
            faction = blocks.get(asset.id[:1], "") if asset.id[:2] in ("H-", "O-") else ""
            if faction:
                tail.append(f"Faction visual language: {faction}.")
        tail.append("Original Cohors design; do not imitate existing game units, logos or recognizable IP.")
        if blocks["negative"]:
            tail.append(f"Avoid: {blocks['negative']}.")
    return " ".join(p.strip() for p in head + body + tail if p.strip())


def select(assets: dict[str, Asset], patterns: list[str]) -> list[Asset]:
    out = [a for aid, a in assets.items() if any(fnmatch.fnmatch(aid, p.upper()) for p in patterns)]
    if not out:
        sys.exit(f"No asset IDs match {patterns}. Try `list`.")
    return out


def rel(p: Path) -> str:
    return str(p.relative_to(REPO)) if p.is_relative_to(REPO) else str(p)


# ---------------------------------------------------------------- browser

def cmd_chrome(cfg, _args):
    binary = shutil.which(cfg["chrome_binary"]) or sys.exit(f"Chrome not found: {cfg['chrome_binary']}")
    port = cfg["cdp_url"].rsplit(":", 1)[-1]
    Path(cfg["chrome_profile"]).mkdir(parents=True, exist_ok=True)
    cmd = [binary, f"--remote-debugging-port={port}", "--remote-debugging-address=127.0.0.1",
           f"--user-data-dir={cfg['chrome_profile']}", "--no-first-run",
           cfg["project_url"] or "https://chatgpt.com/"]
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    print(f"Chrome started (profile {cfg['chrome_profile']}, CDP {cfg['cdp_url']}).\n"
          "Log in to ChatGPT in that window once; the profile keeps the session.")


JS_IMAGES = """([sel, minPx]) => [...document.querySelectorAll(sel)]
  .filter(i => i.complete && i.naturalWidth >= minPx)
  .map(i => i.currentSrc || i.src)"""

JS_ALL_SRCS = """(sel) => [...document.querySelectorAll(sel)].map(i => i.currentSrc || i.src)"""

JS_FETCH = """async (src) => {
  const r = await fetch(src, {credentials: 'include'});
  if (!r.ok) throw new Error('HTTP ' + r.status);
  const b = new Uint8Array(await r.arrayBuffer());
  let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
  return {type: r.headers.get('content-type') || '', data: btoa(s)};
}"""


def assistant_turns(page, cfg) -> int:
    return page.locator(cfg["selectors"]["assistant_turn"]).count()


def new_reply_text(page, cfg, turns_before: int) -> str:
    """Text of the newest assistant turn, only if it appeared after our prompt."""
    turns = page.locator(cfg["selectors"]["assistant_turn"])
    if turns.count() <= turns_before:
        return ""
    return turns.last.inner_text(timeout=2000)


def wait_for_images(page, cfg, before: set[str], turns_before: int) -> tuple[list[str], str]:
    sel, deadline = cfg["selectors"], time.time() + cfg["timeout"]
    stable_since, last = None, None
    page.wait_for_timeout(3000)
    while time.time() < deadline:
        generating = page.locator(sel["stop"]).count() > 0 and page.locator(sel["stop"]).first.is_visible()
        srcs = [s for s in page.evaluate(JS_IMAGES, [sel["generated_image"], cfg["min_image_px"]]) if s not in before]
        text = new_reply_text(page, cfg, turns_before)
        if not srcs and not generating and any(p in text.lower() for p in cfg["rate_limit_patterns"]):
            raise RateLimited(text[:400])
        if generating:
            stable_since, last = None, None
        else:
            key = (tuple(srcs), len(text))
            if key != last:
                stable_since, last = time.time(), key
            elif srcs and time.time() - stable_since >= cfg["settle"]:
                return list(dict.fromkeys(srcs)), text
            elif text.strip() and time.time() - stable_since >= max(45, cfg["settle"] * 5):
                return [], text  # text-only answer, stable long enough to be final
        page.wait_for_timeout(2000)
    raise TimeoutError("No finished image before timeout")


def send_prompt(page, cfg, prompt: str, refs: list[Path]):
    sel = cfg["selectors"]
    composer = page.locator(sel["composer"]).first
    try:
        composer.wait_for(state="visible", timeout=90000)  # long single chats load slowly
    except Exception:
        sys.exit("Composer not found: log in to ChatGPT in the debug Chrome window, or update selectors.composer.")
    if refs:
        page.locator(sel["file_input"]).first.set_input_files([str(r) for r in refs])
        page.wait_for_timeout(3000)
    composer.click()
    page.keyboard.insert_text(prompt)
    send = page.locator(sel["send"]).first
    send.wait_for(state="visible", timeout=60000)
    deadline = time.time() + 180  # uploads keep send disabled
    while not send.is_enabled() and time.time() < deadline:
        page.wait_for_timeout(1000)
    page.wait_for_timeout(1000)
    send.click()


def save_image(page, src: str, dest_stem: Path) -> Path:
    res = page.evaluate(JS_FETCH, src)
    ext = {"image/webp": ".webp", "image/jpeg": ".jpg"}.get(res["type"].split(";")[0], ".png")
    path = dest_stem.with_suffix(ext)
    path.write_bytes(base64.b64decode(res["data"]))
    return path


@dataclass
class Job:
    asset: Asset | None
    kind: Kind | None
    prompt: str
    out: Path
    label: str


def run_job(page, cfg, job: Job, refs: list[Path], chat_url: str | None) -> list[Path]:
    page.goto(chat_url or cfg["project_url"], wait_until="domcontentloaded")
    page.locator(cfg["selectors"]["composer"]).first.wait_for(state="visible", timeout=45000)
    if chat_url:  # let the existing conversation render so its images count as "before"
        page.wait_for_timeout(6000)
    before = set(page.evaluate(JS_ALL_SRCS, cfg["selectors"]["generated_image"]))
    turns_before = assistant_turns(page, cfg)
    prompt = job.prompt
    if chat_url and job.kind and job.kind.needs is None:
        prompt += (" This is a new, separate asset: do not reuse the shapes, massing or components of any "
                   "earlier image in this chat; only the rendering style may match.")
    elif chat_url and job.kind and job.kind.needs:
        prompt += " Use only the attached image as the design source; ignore other designs in this chat."
    send_prompt(page, cfg, prompt, refs)
    srcs, reply = wait_for_images(page, cfg, before, turns_before)
    if not srcs and reply.strip():  # text-only answer (question, refusal to proceed): nudge once
        print(f"  text reply, nudging: {reply.strip()[:140]!r}")
        before |= set(page.evaluate(JS_ALL_SRCS, cfg["selectors"]["generated_image"]))
        turns_before = assistant_turns(page, cfg)
        send_prompt(page, cfg, "Generate the image now exactly as described in my previous message, using "
                    "only the information given (and the attached image if any). No questions.", [])
        srcs, reply2 = wait_for_images(page, cfg, before, turns_before)
        reply = reply + "\n---\n" + reply2
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    job.out.mkdir(parents=True, exist_ok=True)
    a, k = job.asset, job.kind
    meta = {
        "asset_id": a.id if a else None,
        "asset_name": a.name if a else None,
        "kind": k.key if k else job.label,
        "kind_title": k.title if k else None,
        "slot": f"{a.id}-{k.slot}" if a and k else None,
        "status": "review",
        "brief": str(a.brief) if a else None,
        "tool": "ChatGPT web image generation (browser automation)",
        "chat_url": page.url,
        "generated_at": stamp,
        "prompt": prompt,
        "references": [rel(r.resolve()) for r in refs],
        "assistant_reply": reply.strip()[:2000],
        "license_note": "AI-generated candidate; review OpenAI terms and originality before approval.",
        "files": [],
    }
    saved = []
    for i, src in enumerate(srcs, 1):
        p = save_image(page, src, job.out / f"{stamp}-{job.label}-{i}")
        saved.append(p)
        meta["files"].append(p.name)
    (job.out / f"{stamp}-{job.label}.json").write_text(json.dumps(meta, indent=2) + "\n")
    if not saved:
        print(f"  ! no image returned; reply: {reply.strip()[:160]!r}")
    return saved


def load_chats() -> dict[str, str]:
    return json.loads(CHATS_FILE.read_text()) if CHATS_FILE.exists() else {}


def save_chat(key: str, url: str):
    chats = load_chats()
    if "/c/" in url and chats.get(key) != url:
        chats[key] = url
        CHATS_FILE.write_text(json.dumps(chats, indent=2, sort_keys=True) + "\n")
        print(f"  remembered chat for {key}")


def chat_key(job: Job, mode: str) -> str | None:
    if job.asset is None or mode == "new":
        return None
    if mode == "single":  # everything in one shared chat
        return "single"
    if mode == "asset":  # one chat per asset: master sheet and all its derived references
        return job.asset.id
    base = job.asset.group
    return base if job.kind is None or job.kind.needs is None else f"{base}-{job.kind.key}"


def limit_wait_seconds(text: str, cfg) -> float:
    """Use the reset time ChatGPT states ("resets in 3 hours"), else the configured wait."""
    # clock time: "more will be available after 4:14 PM" (local time, next occurrence)
    c = re.search(r"\b(\d{1,2}):(\d{2})\s*([AP]\.?M\.?)?", text.replace("\u202f", " "), re.I)
    if c:
        from datetime import datetime, timedelta

        h, mi = int(c.group(1)), int(c.group(2))
        if c.group(3):
            h = h % 12 + (12 if c.group(3).upper().startswith("P") else 0)
        now = datetime.now()
        at = now.replace(hour=h, minute=mi, second=0, microsecond=0)
        if at <= now:
            at += timedelta(days=1)
        return (at - now).total_seconds() + 300
    m = re.search(r"(\d+)\s*(hour|hr|minute|min)", text, re.I)
    if m:
        n = int(m.group(1))
        return (n * 3600 if m.group(2).lower().startswith("h") else n * 60) + 300
    return cfg["limit_wait_minutes"] * 60


def build_jobs(cfg, args) -> list[Job]:
    assets, blocks, kinds = load_assets(), load_blocks(), load_kinds()
    if args.prompt_file:
        text = " ".join(Path(args.prompt_file).read_text().split())
        out = Path(args.out) if args.out else ART / "concept-art/adhoc/chatgpt"
        return [Job(None, None, f"{cfg['prompt_prefix']} {text}", out, "adhoc")] * args.variants
    wanted = [k.strip() for k in args.kinds.split(",")]
    for k in wanted:
        if k not in kinds:
            sys.exit(f"Unknown kind {k}; see `kinds`.")
    chosen = select(assets, args.ids)
    jobs = []
    for k in wanted:  # kind-major order: all master sheets before derived references
        kind = kinds[k]
        for a in chosen:
            if not applies(kind, a):
                continue
            if a.images(k) and not args.force:
                continue
            p = compose(a, kind, blocks, cfg["prompt_prefix"], args.extra or "")
            jobs += [Job(a, kind, p, Path(args.out) if args.out else a.out_dir, k)] * args.variants
    return jobs


def cmd_run(cfg, args):
    from playwright.sync_api import sync_playwright

    refs = [Path(r) for r in args.ref]
    for r in refs:
        if not r.is_file():
            sys.exit(f"Reference not found: {r}")
    jobs = build_jobs(cfg, args)
    cap = args.limit or (None if args.all else cfg["max_jobs"])
    jobs = jobs[:cap]
    if args.delay:
        lo, _, hi = args.delay.partition("-")
        cfg["delay_min"], cfg["delay_max"] = float(lo), float(hi or lo)
    for k in ("rest_every", "rest_minutes", "limit_wait_minutes", "limit_retries"):
        if getattr(args, k, None) is not None:
            cfg[k] = getattr(args, k)

    if args.dry_run:
        for j in jobs:
            need = f" (attaches latest {j.kind.needs})" if j.kind and j.kind.needs else ""
            print(f"--- {j.asset.id if j.asset else 'adhoc'} [{j.label}] -> {rel(j.out)}{need}\n{j.prompt}\n")
        print(f"{len(jobs)} job(s)")
        return
    if not jobs:
        print("Nothing to do.")
        return
    if not cfg["project_url"] and not args.chat:
        sys.exit("Set project_url in config.toml (your ChatGPT project page URL) or pass --chat.")

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(cfg["cdp_url"])
        page = browser.contexts[0].new_page()
        try:
            avg = (cfg["delay_min"] + cfg["delay_max"]) / 2 + 120
            rests = (len(jobs) - 1) // cfg["rest_every"] if cfg["rest_every"] else 0
            eta = (len(jobs) * avg + rests * cfg["rest_minutes"] * 60) / 3600
            print(f"{len(jobs)} job(s); delay {cfg['delay_min']:.0f}-{cfg['delay_max']:.0f}s, "
                  f"rest {cfg['rest_minutes']} min every {cfg['rest_every']} jobs; ~{eta:.1f} h. Ctrl+C stops safely.")
            n = retries = done = fails = 0
            while n < len(jobs):
                job = jobs[n]
                name = job.asset.id if job.asset else "adhoc"
                job_refs = list(refs)
                if job.kind and job.kind.needs:
                    src = job.asset.images(job.kind.needs)
                    if not src:
                        print(f"[{n + 1}/{len(jobs)}] skip {name} [{job.label}]: no {job.kind.needs} image yet")
                        n += 1
                        continue
                    job_refs.insert(0, src[-1])
                    for extra_kind in job.kind.also:  # e.g. the ortho sheet next to the hero
                        more = job.asset.images(extra_kind)
                        if more:
                            job_refs.insert(1, more[-1])
                print(f"[{n + 1}/{len(jobs)}] {datetime.now():%H:%M} {name} [{job.label}] ...", flush=True)
                try:
                    key = None if args.chat else chat_key(job, args.chat_mode or cfg["chat_mode"])
                    url = args.chat or (load_chats().get(key) if key else None)
                    if key:
                        print(f"  chat {key}: {'continue' if url else 'new'}")
                    files = run_job(page, cfg, job, job_refs, url)
                    if key:
                        save_chat(key, page.url)
                    for f in files:
                        print(f"  saved {rel(f)}")
                    done += 1
                    fails = 0 if files else fails + 1
                except RateLimited as e:
                    wait = limit_wait_seconds(str(e), cfg)
                    print(f"  usage limit: {str(e)[:200]!r}")
                    if not cfg["limit_wait_minutes"] or retries >= cfg["limit_retries"] \
                            or wait > cfg["limit_max_wait_hours"] * 3600:
                        print("  stopping (rerun later; finished assets are skipped)")
                        break
                    retries += 1
                    print(f"  sleeping {wait / 60:.0f} min then retrying ({retries}/{cfg['limit_retries']})")
                    time.sleep(wait)
                    continue
                except TimeoutError as e:
                    print(f"  timeout: {e}")
                    fails += 1
                except Exception as e:  # page/selector error: skip this job, keep pacing
                    print(f"  error, skipping: {type(e).__name__}: {str(e).splitlines()[0][:200]}")
                    fails += 1
                if fails >= 3 and key and key in load_chats():  # chat may be too long or broken
                    chats = load_chats(); chats.pop(key)
                    CHATS_FILE.write_text(json.dumps(chats, indent=2, sort_keys=True) + "\n")
                    print(f"  {fails} failures in a row: next job starts a new chat for {key}")
                    fails = 0
                retries = 0
                n += 1
                if n >= len(jobs):
                    break
                if cfg["rest_every"] and done and done % cfg["rest_every"] == 0:
                    print(f"  resting {cfg['rest_minutes']} min after {done} generations")
                    time.sleep(cfg["rest_minutes"] * 60)
                else:
                    wait = random.uniform(cfg["delay_min"], cfg["delay_max"])
                    print(f"  waiting {wait:.0f}s")
                    time.sleep(wait)
        except KeyboardInterrupt:
            print("\nInterrupted; finished assets are kept and skipped on the next run.")
        finally:
            page.close()
            browser.close()  # disconnects only; your Chrome stays open


# ---------------------------------------------------------------- other commands

def cmd_chats(_cfg, args):
    chats = load_chats()
    if args.forget:
        keys = list(chats) if args.forget == ["all"] else args.forget
        for k in keys:
            print(f"forgot {k}" if chats.pop(k, None) else f"unknown {k}")
        CHATS_FILE.write_text(json.dumps(chats, indent=2, sort_keys=True) + "\n")
        return
    if not chats:
        print("No chats remembered yet.")
    for k, url in sorted(chats.items()):
        print(f"{k:28} {url}")


def cmd_list(_cfg, _args):
    kinds = load_kinds()
    print(f"{'asset':16} " + " ".join(f"{k:>6}" for k in kinds) + "  name")
    for a in load_assets().values():
        cells = [(str(len(a.images(k))) if applies(v, a) else "-") for k, v in kinds.items()]
        print(f"{a.id:16} " + " ".join(f"{c:>6}" for c in cells) + f"  {a.name}")


def cmd_kinds(_cfg, _args):
    for k in load_kinds().values():
        need = f", attaches {k.needs}" if k.needs else ", prompt from brief"
        print(f"{k.key:8} {k.slot:7} {k.title} [{', '.join(k.categories)}{need}]")


def cmd_prompt(cfg, args):
    assets, kinds = load_assets(), load_kinds()
    a = assets.get(args.id.upper()) or sys.exit(f"Unknown asset ID {args.id}")
    k = kinds.get(args.kind) or sys.exit(f"Unknown kind {args.kind}")
    print(compose(a, k, load_blocks(), cfg["prompt_prefix"], args.extra or ""))


def cmd_gallery(_cfg, args):
    out = Path(args.out) if args.out else HERE / "review.html"
    kinds = load_kinds()
    rows = []
    for a in load_assets().values():
        cells = []
        for k in kinds.values():
            if not applies(k, a):
                continue
            imgs = a.images(k.key)
            figs = "".join(
                f'<a href="{html.escape(os.path.relpath(p, out.parent))}" target="_blank">'
                f'<img loading="lazy" src="{html.escape(os.path.relpath(p, out.parent))}" '
                f'title="{html.escape(p.name)}"></a>' for p in imgs)
            cells.append(f'<div class="k"><h4>{k.slot} · {html.escape(k.title)} ({len(imgs)})</h4>'
                         f'{figs or "<p class=empty>none yet</p>"}</div>')
        rows.append(f'<section id="{a.id}"><h3>{a.id} — {html.escape(a.name)} '
                    f'<small>{html.escape(str(a.brief))}</small></h3><div class="row">{"".join(cells)}</div></section>')
    out.write_text(f"""<!DOCTYPE html><meta charset="utf-8"><title>Cohors reference candidates</title>
<style>body{{font:14px system-ui;background:#0c1118;color:#fdf7e3;margin:24px}}h3 small{{color:#8a96a3;font-weight:400}}
.row{{display:flex;gap:16px;flex-wrap:wrap}}.k{{background:#14202c;padding:8px;border-radius:6px}}
.k h4{{margin:0 0 6px;color:#68c2cb;font-weight:500}}.k img{{height:220px;margin:2px;border-radius:3px}}
.empty{{color:#8a96a3}}section{{border-bottom:1px solid #22303d;padding:12px 0}}</style>
<h1>Cohors reference candidates</h1><p>Generated {datetime.now():%Y-%m-%d %H:%M}. All images are unreviewed
<code>review</code> candidates. Click an image to open it full size.</p>{''.join(rows)}""")
    print(f"wrote {rel(out)}")


PREVIEWS = REPO / "website/public/assets/previews"
PREVIEW_WIDTH = {"con01": 1400}
SECTION_MARK = "{/* ref-candidates-section */}"
MODELS = REPO / "website/public/assets/models"
# newest-first preference: baked low-poly candidate, then scripted blockout
# kit_web = hand-built kit model (blender/herofit.produce), re-encoded for the web (2K WebP textures)
# ai = Pixal3D single-image (hero-camera aligned), ComfyUI bake at budget, ai_produce.produce_lp
# The 3D models are not approved yet, so the briefs show the reference art only: no viewer, no review sheet.
SHOW_MODELS = False
MODEL_STAGES = (("ai", "MOD-04", "AI model, Pixal3D + Blender finish (candidate)"),
                ("kit_web", "MOD-03", "Kit model, hand-built and hero-baked (candidate)"),
                ("lowpoly", "MOD-02", "Low-poly baked model (candidate)"),
                ("blockout", "MOD-01", "Blender blockout (in-progress)"))


def model_viewer(a: "Asset") -> list[str]:
    import shutil

    if not SHOW_MODELS:
        return []
    for stage, slot, title in MODEL_STAGES:
        src = a.out_dir.parent / "blender" / f"{a.id.lower()}_{stage}.glb"
        if not src.exists():
            continue
        dest = MODELS / a.id.lower() / f"{stage}.glb"
        if not dest.exists() or dest.stat().st_mtime < src.stat().st_mtime:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        url = "/" + str(dest.relative_to(REPO / "website/public"))
        poster = PREVIEWS / a.id.lower() / f"{stage}.webp"
        attrs = f'src="{url}" alt="{a.id} {a.name} — {title}"'
        if poster.exists():
            attrs += f' poster="/{poster.relative_to(REPO / "website/public")}"'
        out = [f'<ModelViewer {attrs} caption="{a.id}-{slot} · {title} · drag to orbit, scroll to zoom" />', ""]
        review = PREVIEWS / a.id.lower() / f"{stage}-review.webp"
        if review.exists():
            rurl = "/" + str(review.relative_to(REPO / "website/public"))
            out += [f"![{a.id} {a.name} — hero reference beside the model through the hero camera, plus orbit and game views]({rurl})", "",
                    f"*{a.id}-{slot} review · left: hero reference, right: model through the solved hero camera; bottom: 3/4, right, rear, left, game camera*", ""]
        return out
    return []


def write_preview(src: Path, dest: Path, width: int):
    from PIL import Image

    if dest.exists() and dest.stat().st_mtime >= src.stat().st_mtime:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert("RGB")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        im.save(dest, "WEBP", quality=78, method=6)


def candidate_block(a: Asset, kinds: dict[str, Kind]) -> str | None:
    figs = []
    for k in kinds.values():
        imgs = a.images(k.key) if applies(k, a) else []
        if not imgs:
            continue
        dest = PREVIEWS / a.id.lower() / f"{k.key}.webp"
        write_preview(imgs[-1], dest, PREVIEW_WIDTH.get(k.key, 1000))
        url = "/" + str(dest.relative_to(REPO / "website/public"))
        figs.append((k, url, imgs[-1]))
    blockout = a.out_dir.parent / "blender" / f"{a.id.lower()}_blockout.png"
    if blockout.exists():
        dest = PREVIEWS / a.id.lower() / "blockout.webp"
        write_preview(blockout, dest, 900)  # poster for the 3D viewer
    lowpoly = a.out_dir.parent / "blender" / f"{a.id.lower()}_lowpoly.png"
    if lowpoly.exists():
        write_preview(lowpoly, PREVIEWS / a.id.lower() / "lowpoly.webp", 900)
    kit = a.out_dir.parent / "blender" / f"{a.id.lower()}_kit_web.png"
    if kit.exists():
        write_preview(kit, PREVIEWS / a.id.lower() / "kit_web.webp", 900)
    viewer = model_viewer(a)
    if not figs and not viewer:
        return None
    lines = [f"{{/* ref-candidates:{a.id}:start */}}",
             "> **Approved reference art**, generated with AI. The written brief remains authoritative.", ""]
    master = [f for f in figs if f[0].key == "con01"]
    derived = [f for f in figs if f[0].key != "con01"]
    for k, url, _ in master:
        lines += [f"![{a.id} {a.name} — {k.title}]({url})", "",
                  f"*{a.id}-{k.slot} · {k.title}*", ""]
    if derived:
        lines += ["| " + " | ".join(f"{a.id}-{k.slot} · {k.title}" for k, _, _ in derived) + " |",
                  "|" + "---|" * len(derived),
                  "| " + " | ".join(f"![{a.id} {a.name} — {k.title}]({url})"
                                     for k, url, _ in derived) + " |", ""]
    lines += viewer
    lines.append(f"{{/* ref-candidates:{a.id}:end */}}")
    while "" in lines[-2:-1]:
        lines.pop(-2)
    return "\n".join(lines)


def cmd_docs(_cfg, _args):
    kinds = load_kinds()
    by_brief: dict[Path, list[Asset]] = {}
    for a in load_assets().values():
        by_brief.setdefault(REPO / a.brief, []).append(a)
    for mdx, assets in by_brief.items():
        text = original = mdx.read_text()
        cut = text.find("\n\n## Reference art\n\n" + SECTION_MARK)
        if cut >= 0:  # generated section is always last
            text = text[:cut] + "\n"
        text = re.sub(r"\n\n\{/\* ref-candidates:[A-Z0-9-]+:start \*/\}.*?\{/\* ref-candidates:[A-Z0-9-]+:end \*/\}",
                      "", text, flags=re.S)
        tail = []
        for a in assets:
            block = candidate_block(a, kinds)
            if not block:
                continue
            m = re.search(rf"^## {re.escape(a.id)} [—-].*$", text, re.M)
            if m:
                text = text[: m.end()] + "\n\n" + block + text[m.end():]
            else:
                tail.append(f"### {a.id} — {a.name}\n\n{block}")
        if tail:
            text = text.rstrip("\n") + f"\n\n## Reference art\n\n{SECTION_MARK}\n\n" + "\n\n".join(tail) + "\n"
        if text != original:
            mdx.write_text(text)
            print(f"updated {rel(mdx)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(HERE / "config.toml"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("chrome", help="launch debug Chrome with dedicated profile")
    sub.add_parser("list", help="list asset IDs and candidate counts per kind")
    sub.add_parser("kinds", help="list reference kinds")
    sub.add_parser("docs", help="write previews and embed candidate galleries in briefs")
    g = sub.add_parser("gallery", help="write a local HTML contact sheet")
    g.add_argument("--out", help="output HTML path (default chatgpt-web/review.html)")
    c = sub.add_parser("chats", help="list remembered chats, or forget them")
    c.add_argument("--forget", nargs="+", metavar="KEY", help="chat keys to forget, or 'all'")
    p = sub.add_parser("prompt", help="print composed prompt")
    p.add_argument("id")
    p.add_argument("--kind", default="con01")
    p.add_argument("--extra", help="extra instruction appended after the main prompt")
    r = sub.add_parser("run", help="generate candidates")
    r.add_argument("ids", nargs="*", default=[], help="asset IDs or globs, e.g. H-DOM-UNIT-0[1-3] 'ENV-*'")
    r.add_argument("--kinds", default="con01", help="comma-separated reference kinds, in order (see `kinds`)")
    r.add_argument("--prompt-file", help="send this prompt instead of a brief prompt")
    r.add_argument("--ref", action="append", default=[], help="attach reference image (repeatable)")
    r.add_argument("--chat", help="send every job to this chat URL (overrides --chat-mode)")
    r.add_argument("--chat-mode", choices=("single", "asset", "group", "new"),
                   help="single: one remembered chat for everything (default); asset: one chat per asset; "
                        "group: one chat per faction+category(+kind); new: fresh chat every job")
    r.add_argument("--extra", help="extra instruction appended after the main prompt")
    r.add_argument("--variants", type=int, default=1, help="separate generations per asset")
    r.add_argument("--all", action="store_true", help="every asset in the briefs (no max_jobs cap)")
    r.add_argument("--limit", type=int, help="max jobs this run (default: config max_jobs; none with --all)")
    r.add_argument("--delay", help="seconds between jobs, MIN-MAX (default from config)")
    r.add_argument("--rest-every", dest="rest_every", type=int, help="long rest after every N jobs (0 = off)")
    r.add_argument("--rest-minutes", dest="rest_minutes", type=float, help="length of the long rest")
    r.add_argument("--wait-on-limit", dest="limit_wait_minutes", type=float,
                   help="on usage-limit reply, sleep (stated reset time or N minutes) and retry")
    r.add_argument("--limit-retries", dest="limit_retries", type=int, help="max usage-limit retries")
    r.add_argument("--out", help="override output directory")
    r.add_argument("--force", action="store_true", help="generate even if candidates exist")
    r.add_argument("--dry-run", action="store_true", help="print prompts, do not open the browser")
    args = ap.parse_args()
    if args.cmd == "run":
        if args.all and not args.ids:  # --all with IDs = no job cap for those IDs
            args.ids = ["*"]
        if not args.ids and not args.prompt_file:
            ap.error("run needs asset IDs, --all or --prompt-file")
    cfg = load_config(Path(args.config))
    {"chrome": cmd_chrome, "list": cmd_list, "kinds": cmd_kinds, "prompt": cmd_prompt, "run": cmd_run,
     "chats": cmd_chats, "gallery": cmd_gallery,
     "docs": cmd_docs}[args.cmd](cfg, args)


if __name__ == "__main__":
    main()
