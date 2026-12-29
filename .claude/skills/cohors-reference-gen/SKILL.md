---
name: cohors-reference-gen
description: Generate Cohors authored reference images (CON-01 concept, CON-02 hero, CON-03 turnaround, CON-04 material board, CON-08 parts) through the user's ChatGPT web UI (Playwright over CDP) with art-production/chatgpt-web/cohors_chatgpt.py, one remembered chat, paced, sleeping through usage limits; reject wrong-asset images; sync brief previews. Use for new or regenerated authored references and for planning a ChatGPT batch within the quota.
---

# Cohors reference generation (ChatGPT web)

What to generate is set by the reference standard (`cohors-reference-standard`,
`art-production/standards/deliverables.toml`). This skill is how.

## Kinds to queue (`references.toml`; `./cohors_chatgpt.py kinds` lists them)

| Kind | Slot | Categories | Attaches |
|---|---|---|---|
| `con01` | CON-01 master concept sheet | all | brief prompt |
| `hero01` | CON-02 isolated hero, front-left 3/4 | units, vehicles, buildings | newest con01 |
| `ort01` | CON-03 orthographic / turnaround | units, vehicles, buildings | newest con01 |
| `mat01` | CON-04 PBR material board | units, vehicles, buildings, environments | newest con01 |
| `parts01` | CON-08 part sheet | buildings, vehicles | newest hero01 (+ ort01) |

**Retired from routine batches:** `cad01`-`cad05`, `wire01`, `mass01`. Line drawings, view splits and tiles are
derived locally (`derive_refs.py`). Queue a retired kind only when explicitly asked.

## Commands

```bash
cd art-production/chatgpt-web
./cohors_chatgpt.py prompt <ID> --kind hero01                 # print the composed prompt first
./cohors_chatgpt.py run <ID> --kinds con01,hero01,ort01,mat01,parts01 \
    --wait-on-limit 60 --limit-retries 8 >> logs/run-all.log 2>&1
./cohors_chatgpt.py run <ID> --kinds ort01 --ref <correct-image.png> \
    --extra "IMPORTANT: this is the <faction> <name> ... Ignore every earlier image in this chat." --force
./cohors_chatgpt.py list                                      # candidates per asset and kind
./cohors_chatgpt.py docs                                      # brief previews (approved reference art only)
```

## Rules

- **One remembered chat** inside the user's ChatGPT project (ids in `chats.json`, git-ignored like
  `config.toml`). Never open a chat per asset: it floods the project.
- Pace about 150 s between images; on "not enough usage" sleep until the stated time (`--wait-on-limit`).
  Finished assets are skipped on rerun, so a stopped batch just resumes.
- **Budget the quota:** at most 5 authored images per building or vehicle, 4 per unit, 2 per environment,
  1 per UI brief. Queue the most important assets first.
- **Check every image against its asset**: the right unit, faction and design. A wrong image goes to
  `superseded/` with `<stamp>-<kind>.REJECTED.txt` (why); then regenerate with `--ref` to the correct
  image and an `--extra` naming the asset and telling it to ignore earlier images.
- Prompts come from the briefs (`### <ID> — <Name>` blocks under `website/content/`). Buildings: exterior only,
  compact, sized by footprint. Orcs: bone, steel, savage, rustic. Hero: no smoke, glow halos or particles.
- No personal details in prompts. Generated images are candidates; approval is the owner's.
- `docs` writes brief galleries with `SHOW_MODELS = False` (no 3D on briefs until models are approved).
  Re-read `cohors_chatgpt.py` before editing it: other sessions change it.
- After website content changes: `npx tsc --noEmit` and `npx next build` in `website/` when the machine is free.
