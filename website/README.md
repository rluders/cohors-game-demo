# Cohors documentation website

The official Cohors: Age of the Rift website is built directly in this directory with [Fumadocs](https://www.fumadocs.dev/), Next.js, React, and Tailwind CSS.

## Local development

Requirements: Node.js 24.

```bash
npm install
npm run dev
```

Open http://localhost:3000.

## Build

```bash
npm run typecheck
npm run build
```

The static site is generated in `out/`.

## GitHub Pages

The site is published at https://rluders.github.io/cohors-game-demo/.

The GitHub Actions workflow at `.github/workflows/deploy-pages.yml` validates website changes on pull requests and deploys after every push to `main`. The build sets `NEXT_PUBLIC_BASE_PATH=/cohors-game-demo` for the repository's project-site URL.

GitHub Pages is static hosting. This site uses Next.js static export and Fumadocs static search; it does not run a Next.js server at runtime. Server-only features such as AI chat, runtime API routes, and MCP endpoints are not available in this deployment.
