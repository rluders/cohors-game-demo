---
name: cohors-review-board
description: Use the local Cohors Review Board (art-production/review-board, http://localhost:3030) to put generated assets (2D references, 3D models, audio, video) in front of the owner and read the owner's verdicts. Submit candidates, read "changes requested" feedback, comment, and resubmit fixes through its HTTP API. Agents never approve, reject or publish; only the owner gives verdicts in the UI. Use after producing any asset candidate and before touching docs or assets/.
---

# Cohors Review Board

Local Next.js app with SQLite. The owner reviews every generated asset here before anything enters
`assets/` or the documentation. It runs only on this machine; nothing is published.

## Start

```bash
cd art-production/review-board
npm install          # first time
npm run dev          # http://localhost:3030
```

Check it is up: `curl -s localhost:3030/api/openapi.json | head -c 100`. If it is not running, start it in the
background; stop only the server you started.

## Rules

1. **Never give a verdict**, except as art critic through the skill `cohors-art-critique`, on factory versions only. `POST /api/items/{id}` with `actor: "owner"` is for the UI only. Agents use
   comments and submissions. Do not edit `data/review.db` or the `owner` fields of `review-status.toml` by hand.
2. **Nothing unapproved leaves the board.** Do not copy a candidate to `assets/`, the docs, a commit or a
   public issue until its status is `approved`.
3. **Every submission says who made it** (`author`) and points at real files under `art-production/`,
   `assets/` or `website/public/`. Add the reference images (`refs`) so the owner can compare side by side.
4. **Answer feedback with a new version**, not by overwriting the file under review: write the fix to a new
   path and submit it with `replaces` set to the old item's ID. The old item keeps its history.

## API (base http://localhost:3030)

Item IDs look like `O-CLN-BLD-02|MOD-02|art-production/...glb`: URL-encode them (`|` and `/`).

| Call | Use |
|---|---|
| `GET /api/openapi.json` | Full schema |
| `GET /api/items?status=&category=&asset=&kind=` | List; statuses `to_review`, `changes_requested`, `approved`, `rejected` |
| `GET /api/items/{id}` | One item with its history (verdicts and comments, with author) |
| `POST /api/items` | Submit a candidate; lands in `to_review` |
| `POST /api/items/{id}/comments` | `{ "comment", "author" }`: a note without changing the status |
| `POST /api/scan` | Rescan the asset folders (models, ChatGPT references, local 2D, audio) |
| `GET /api/file?p=<repo path>` | Read a file the board serves |

Submit example:

```bash
curl -s localhost:3030/api/items -H 'Content-Type: application/json' -d '{
  "asset_id": "O-CLN-BLD-02", "category": "buildings", "slot": "CON-03", "kind": "image",
  "path": "art-production/buildings/o-cln-bld-02/comfyui2d/20261226T101500Z-turnaround.png",
  "title": "Turnaround (local)", "author": "qwen_edit.py via claude",
  "refs": [{ "label": "Hero (reference)", "path": "art-production/buildings/o-cln-bld-02/refs/hero.png" }],
  "meta": { "tool": "ComfyUI, Qwen-Image 2.1", "seed": 7 }, "notes": "Four views, 1024 px panels."
}'
```

## Feedback loop

1. `GET /api/items?status=changes_requested` and read each item's history: the newest owner comment says
   what to change.
2. Make the fix as a new file, run the relevant QA gate (`cohors-asset-qa` for models), and compare it with
   the reference by eye.
3. Submit it with `replaces: "<old id>"`, then comment on the old item with what changed.
4. Items found by the scanner (models, references, local 2D) appear after `POST /api/scan`; files from
   other places need `POST /api/items`.

## After approval

`approved` means the owner accepts the file. Promotion is a separate, explicit step: move it into `assets/`
with a manifest (asset-library contract), update the docs page and preview, close or update the GitHub
issue, commit and push. For models, the verdict is already mirrored in `review-status.toml`
(`status = "approved"`, `owner`, `owner_comment`), which `production_table.py` reads.
