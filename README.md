# Cohors: Age of the Rift

An open-source real-time strategy game set in a science-fantasy military universe, built as a game project around the Cohors framework.

## Project layout

- `godot/` — the Godot game project.
- `website/` — the official Fumadocs website and all published game/design documentation.
- `art-production/` — working concept art, visual references, asset specifications, and production manifests.
- `assets/` — approved assets intended for use by the game.
- `design/` — design decisions, research, and production planning.

The Fumadocs application lives directly in `website/`; published MDX content lives in `website/content/`. Do not duplicate the GDD, world bible, or art direction documents at the repository root.

## Official website

https://rluders.github.io/cohors-game-demo/

Every push to `main`, including merges, triggers the GitHub Actions workflow that builds and deploys the static website to GitHub Pages. Pull requests targeting `main` validate website changes without deploying them.

## Project status

The repository structure, initial game-design baseline, and documentation website scaffold are established. The current game target is a focused single-player skirmish vertical slice with two factions, one map, and a complete match loop.

See the official project documentation under `website/content/`.
