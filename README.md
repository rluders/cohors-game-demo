# Cohors: Age of the Rift

An open-source, playable real-time strategy **tech demo for the [Cohors Framework](https://github.com/rluders/cohors)**, set in an original science-fantasy military universe.

## Project purpose

**Cohors: Age of the Rift is a playable technology demonstration, not a finished or full-featured commercial game.** Its primary purpose is to show how Cohors Framework systems can work together in a coherent RTS experience: simulation, navigation, movement, combat, economy, construction, production, vision, formations, abilities, progression and presentation.

The project intentionally keeps its initial scope focused. It is not intended to deliver a complete campaign, broad content catalogue, multiplayer service, or long-term live game. The demonstration provides a concrete reference implementation and a playable environment in which the framework's capabilities, constraints and integration patterns can be evaluated.

The project is open source and welcomes community contributions, corrections, extensions and improvements. Contributors are welcome to take the demo further — including turning it into a larger or more complete game — should they wish to do so. Such expansion is community-driven and is not a promise that the maintainers will develop a full game.

## Framework

- **Cohors Framework repository:** https://github.com/rluders/cohors
- **Cohors Framework documentation:** https://rluders.github.io/cohors/

The framework is the underlying technology; this repository contains the game-specific demonstration, design and integration documentation.

## Project layout

- `godot/` — the Godot game project.
- `website/` — the official Fumadocs website and all published game/design documentation.
- `art-production/` — ComfyUI workflows, asset specifications, generation prompts and production references. No game art is generated as part of the documentation-only design workflow.
- `assets/` — approved assets intended for use by the game.
- `design/` — design decisions, research, and production planning.

The Fumadocs application lives directly in `website/`; published MDX content lives in `website/content/`. Do not duplicate the GDD, world bible, or art direction documents at the repository root.

## Official project website

https://rluders.github.io/cohors-game-demo/

Every push to `main`, including merges, triggers the GitHub Actions workflow that builds and deploys the static website to GitHub Pages. Pull requests targeting `main` validate website changes without deploying them.

## Initial demonstration scope

The current target is a focused single-player skirmish: two factions, one map, a compact roster, an economy and construction loop, combat, an AI opponent, and clear victory and defeat conditions. Additional framework systems are included when they demonstrate meaningful gameplay rather than being added as disconnected feature checkboxes.

## Contributions

Community contributions are welcome. See the [game documentation](https://rluders.github.io/cohors-game-demo/) for the design baseline and the [framework repository](https://github.com/rluders/cohors) for the underlying APIs, examples and technical constraints. Issues and pull requests that improve the demonstration, documentation, accessibility, balance, visuals or framework integration are encouraged.
