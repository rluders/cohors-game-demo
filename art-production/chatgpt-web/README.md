# ChatGPT web image generation

Optional tool that drives **your own logged-in ChatGPT web session** (Chrome, via the
DevTools protocol) to generate concept candidates from the asset briefs. It does not use
the OpenAI API, Codex or any stored credentials: you log in by hand once in a dedicated
Chrome profile and the script types prompts into your ChatGPT project.

> **Terms of use.** OpenAI's terms restrict automated or programmatic extraction of output
> from its services. Driving the web UI with a script may violate them and can get the
> account rate-limited or suspended. Use is at the account owner's discretion; keep runs
> small and human-paced (the defaults throttle 60–150 s between jobs, 10 jobs per run).

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs Playwright for the script automatically)
- Google Chrome (no Playwright browser download is needed; the script attaches to Chrome)

## Setup

```bash
cd art-production/chatgpt-web
cp config.example.toml config.toml   # set project_url to your ChatGPT project page
./cohors_chatgpt.py chrome           # opens Chrome with a dedicated profile + CDP on 127.0.0.1:9222
```

Log in to ChatGPT in that window once. The profile lives outside the repository
(`~/.local/share/cohors-chatgpt-chrome` by default) and keeps the session.

Put the project-wide instructions (art direction, consistency rules) in the ChatGPT
project's own instructions/files; the script only sends the per-asset prompt.

## Usage

```bash
./cohors_chatgpt.py list                          # asset IDs from the briefs + candidate counts
./cohors_chatgpt.py prompt H-DOM-UNIT-01          # print the composed prompt
./cohors_chatgpt.py run 'H-DOM-UNIT-0*' --dry-run # preview jobs without opening the browser
./cohors_chatgpt.py run H-DOM-UNIT-01 --variants 2

# Generate everything still missing, slowly (resumable: finished assets are skipped)
./cohors_chatgpt.py run --all --dry-run
./cohors_chatgpt.py run --all                                  # 60-150 s between, 20 min rest every 8
./cohors_chatgpt.py run --all --delay 120-300 --wait-on-limit 90

# Consistency: attach an approved sheet and ask for a derived view
./cohors_chatgpt.py run H-DOM-UNIT-01 --force \
  --ref ../characters/h-dom-unit-01/chatgpt/<file>.png \
  --extra "Use the attached sheet as the approved design; produce only the orthographic side view."

# Iterate in an existing chat (image-edit style follow-ups)
./cohors_chatgpt.py run --chat https://chatgpt.com/c/<id> --prompt-file edit.txt \
  --out ../characters/h-dom-unit-01/chatgpt
```

Chats are remembered. By default (`chat_mode = "single"`) every job goes to one chat in the
project, so the project is not flooded with chats; each derived kind attaches the asset's own
master sheet, so consistency does not depend on chat history. The first job creates the chat;
its URL is stored in `chats.json` (git-ignored) and later jobs continue it. `--chat-mode asset`
gives each asset its own chat; `--chat-mode group` shares one chat per faction+category (later
assets tend to copy earlier shapes); `--chat-mode new` opens a fresh chat every job;
`--chat <url>` forces one chat.

```bash
./cohors_chatgpt.py chats                    # list remembered chats
./cohors_chatgpt.py chats --forget O-units   # next O-units job starts a new chat (or: all)
```

Each job waits until the generated image is finished and stable, downloads it, and writes
a sidecar JSON with the prompt, chat URL, attached references and assistant reply. Assets
that already have candidates are skipped unless `--force`, so an interrupted `--all` run (Ctrl+C, usage
limit, closed laptop) resumes where it stopped. Jobs run one at a time with a random
delay between them and a longer rest every few jobs. A usage-limit reply stops the run,
or with `--wait-on-limit N` sleeps N minutes and retries the same asset.

## Reference kinds

`references.toml` defines what is generated per asset (documented on the website in
*Reference Set and AI Generation*):

| Kind | Slot | What | Source |
|---|---|---|---|
| `con01` | CON-01 | Master concept sheet / UI mockup | brief prompt |
| `hero01` | CON-02 | Isolated three-quarter view, image-to-3D input | attaches newest `con01` |
| `ort01` | CON-03 | Orthographic modeling views (A-pose turnaround for units) | attaches newest `con01` |
| `mat01` | CON-04 | PBR material board | attaches newest `con01` |

```bash
./cohors_chatgpt.py kinds
./cohors_chatgpt.py run --all --kinds con01,hero01,ort01,mat01   # kind-major order
./cohors_chatgpt.py prompt H-DOM-UNIT-01 --kind ort01
```

Derived kinds are skipped for an asset until it has a `con01` image. Each derived kind gets
its own remembered chat per group (`H-units-ort01`, ...). If a master sheet is replaced,
regenerate its derived kinds with `--force`.

## Review and documentation

```bash
./cohors_chatgpt.py gallery   # local contact sheet: chatgpt-web/review.html (git-ignored)
./cohors_chatgpt.py docs      # WebP previews in website/public/assets/previews/<id>/<kind>.webp
                              # + "Reference candidates · review" blocks in the brief pages
```

`docs` is idempotent: it replaces its own marked blocks (`{/* ref-candidates:... */}`) and
always shows the newest image per kind. Remove a candidate file and rerun to change what the
docs show.

## Prompt composition

The prompt is assembled from repository sources, so the briefs stay authoritative:

1. `prompt_prefix` from config (asks for one landscape image);
2. the asset's ```` ```text ```` block in its brief under `website/content/` (the page of the unit or building, `maps/rift-basin/environment`, `asset-production/ui`);
3. optional `--extra`;
4. the Cohors style block and faction block from the
   [prompt standard](../../website/content/art-direction/comfyui-prompt-standard.mdx);
5. the originality line and the negative prompt rewritten as `Avoid: ...`.

Derived kinds replace step 2 with the kind's template and skip the style/faction blocks (the
attached master carries them). UI briefs use the *Cohors UI block* and *UI negative prompt*
instead; UI-SHOT/UI-LOAD scenes use only an originality line and a no-interface exclusion.

## Output

| Brief folder | Output |
|---|---|
| `units/` | `art-production/characters/<asset-id>/chatgpt/` |
| `buildings/` | `art-production/buildings/<asset-id>/chatgpt/` |
| `vehicles/` | `art-production/vehicles/<asset-id>/chatgpt/` |
| `environments/` | `art-production/concept-art/<asset-id>/chatgpt/` |
| `ui/` | `art-production/ui/<asset-id>/chatgpt/` |

Files are `<UTC timestamp>-<kind>-<n>.png` plus `<UTC timestamp>-<kind>.json` with
`"status": "review"`. They are unapproved candidates. Follow the
[Asset Library](../../website/content/asset-production/asset-library.mdx) rules to review,
promote to `assets/` and record a manifest.

## When it breaks

ChatGPT's page structure changes without notice. If the composer is not found, images are
not detected or the run times out, open DevTools in the debug Chrome window, find the
changed element and override it under `[selectors]` in `config.toml`.
