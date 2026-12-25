# Cohors Review Board

A local tool for reviewing generated assets before they enter `assets/` or the docs. It shows images,
3D models (rotatable, with model-viewer), audio and video next to their reference art, and records the
owner's verdict: **to review → changes requested → approved / rejected**.

It runs only on your machine. Nothing is uploaded or published.

```bash
npm install
npm run dev      # http://localhost:3030
```

- **Data:** SQLite in `data/review.db` (git-ignored), through Node's built-in `node:sqlite` (Node 22.5 or newer).
- **Sources:** the scanner reads `art-production/<category>/<asset>/` (newest ChatGPT reference per kind,
  the game model `blender/<id>_ai.glb` with its report and review sheet, local 2D output in `comfyui2d/`)
  and audio in `art-production/audio/` and `assets/audio/`. Press **Rescan** after new files appear.
- **Models:** a verdict on a model is mirrored into `art-production/<category>/review-status.toml`
  (`owner`, `owner_comment`, and `status = "approved"` on approval).
- **Seeding:** reference images already shown on the docs pages start as approved, since they were
  approved before the board existed. Their history says so.
- **Agents:** an HTTP API lets agents submit candidates, comment and read feedback; only the owner gives
  verdicts. Schema at `/api/openapi.json`; usage in `.claude/skills/cohors-review-board/SKILL.md`.
- **Files:** served only from `art-production/`, `assets/` and `website/public/`.

Stack: Next.js 16, React 19, TypeScript, Tailwind CSS 4, shadcn/ui (Base UI).
