<div align="center">
  <img src="https://rluders.github.io/cohors-game-demo/brand/cohors-wordmark.webp" alt="COHORS: Age of the Rift" width="72%">

  <h1>COHORS: AGE OF THE RIFT</h1>
  <p><strong>A real-time strategy tech demo built with the Cohors Framework</strong></p>
  <p>
    <a href="https://rluders.github.io/cohors-game-demo/"><strong>Game Documentation</strong></a>
    ·
    <a href="https://github.com/rluders/cohors"><strong>Framework Repository</strong></a>
    ·
    <a href="https://rluders.github.io/cohors/"><strong>Framework Documentation</strong></a>
    ·
    <a href="https://github.com/rluders/cohors-game-demo/issues"><strong>Issues & Contributions</strong></a>
  </p>

  <p>
    <img src="https://img.shields.io/badge/Project-Playable_Tech_Demo-2563eb?style=for-the-badge" alt="Playable tech demo">
    <img src="https://img.shields.io/badge/Engine-Godot_4.8_.NET-478CBF?style=for-the-badge&logo=godotengine&logoColor=white" alt="Godot 4.8 .NET">
    <img src="https://img.shields.io/badge/Framework-Cohors-7c3aed?style=for-the-badge" alt="Cohors Framework">
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-64748b?style=for-the-badge" alt="MIT License"></a>
  </p>

  <p>
    <a href="https://github.com/rluders/cohors-game-demo/actions/workflows/deploy-pages.yml"><img src="https://github.com/rluders/cohors-game-demo/actions/workflows/deploy-pages.yml/badge.svg" alt="Documentation deployment"></a>
    <a href="https://github.com/rluders/cohors-game-demo/stargazers"><img src="https://img.shields.io/github/stars/rluders/cohors-game-demo?style=social" alt="GitHub stars"></a>
    <a href="https://github.com/rluders/cohors-game-demo/issues"><img src="https://img.shields.io/github/issues/rluders/cohors-game-demo" alt="GitHub issues"></a>
    <a href="https://github.com/rluders/cohors-game-demo/pulls"><img src="https://img.shields.io/github/issues-pr/rluders/cohors-game-demo" alt="GitHub pull requests"></a>
  </p>
</div>

---

![Two tanks and infantry fire at a group of orc warriors](./website/public/screenshots/combat.webp)

The skirmish is playable from the first worker to victory or defeat. The art is not final and there is no sound yet. [See the match in pictures](https://rluders.github.io/cohors-game-demo/docs/game-design/tour).

## About the project

**Cohors: Age of the Rift is an open-source, playable technology demonstration of the [Cohors Framework](https://github.com/rluders/cohors). It is not presented as a finished game or a commitment to produce a full commercial RTS.**

The project explores how the framework's modular systems can be brought together in a cohesive real-time strategy experience. The game serves as a practical integration example, a place to validate framework capabilities, and a foundation that the community can experiment with and extend.

The intended experience is a focused, single-player RTS skirmish set in a science-fantasy world where an ancient subterranean technology awakens, the Rift opens, and Aether reshapes the balance of power.

## Design at a glance

| | Human Dominion | Orc Clans |
|---|---|---|
| **Identity** | Discipline, engineering and precision | Strength, adaptation and resilience |
| **Approach to Aether** | Studies, channels and contains it | Integrates it into machines and living matter |
| **Visual language** | Modular structures, protected reactors, clean military silhouettes | Asymmetric machinery, reinforced exposed reactors, rugged silhouettes |
| **Battlefield character** | Coordination, specialization and controlled engagements | Pressure, durability and concentrated force |

The factions are designed around different philosophies and play patterns—not a simple advanced-versus-primitive contrast.

## Demonstration goals

The initial target is a compact skirmish experience with:

- **Two playable factions** with distinct identities, units and structures.
- **One battlefield** designed around mirrored starts, contested central resources and multiple routes.
- **Two resources** — Materials and Aether — connecting gathering, construction and production.
- **Core RTS loops** — worker orders, resource collection, building placement, production queues, movement and combat.
- **Tactical systems** — formations, vision and fog of war, abilities, upgrades and control-point interactions where they meaningfully demonstrate framework integration.
- **A complete match loop** — skirmish against AI with clear victory and defeat conditions.

This is a focused demonstration scope, not a promise of campaign content, online multiplayer, a large roster or a complete technology tree. Features are included when they help demonstrate useful framework capabilities and create a coherent playable experience.

## Built on the Cohors Framework

The [Cohors Framework](https://github.com/rluders/cohors) provides reusable systems for simulation and gameplay. Age of the Rift supplies the game-specific rules, content, policies, presentation and integrations that turn those systems into an RTS.

- **Framework source:** [github.com/rluders/cohors](https://github.com/rluders/cohors)
- **Framework documentation:** [rluders.github.io/cohors](https://rluders.github.io/cohors/)
- **Game/framework integration map:** [Framework Capability Map](https://rluders.github.io/cohors-game-demo/docs/development/framework-capability-map)

The project targets **Godot 4.8 .NET**. The game project and its setup steps are in [`godot/`](./godot/README.md).

## Documentation

The [project documentation site](https://rluders.github.io/cohors-game-demo/) is the source of truth for design and production specifications.

| Area | What you'll find |
|---|---|
| [Game Design](https://rluders.github.io/cohors-game-demo/docs/game-design) | Systems, factions, interface, and one page for each unit and building. |
| [How It Works](https://rluders.github.io/cohors-game-demo/docs/development/how-it-works) | The main systems explained: what Cohors does and what the game adds. |
| [Framework Capability Map](https://rluders.github.io/cohors-game-demo/docs/development/framework-capability-map) | Framework systems, integration responsibilities and known capability gaps. |
| [Art Direction](https://rluders.github.io/cohors-game-demo/docs/art-direction) | Visual identity, style rules and art-production standards. |
| [ComfyUI Prompt Standard](https://rluders.github.io/cohors-game-demo/docs/art-direction/comfyui-prompt-standard) | Prompt conventions, generation workflows and quality gates. |
| [Asset Production](https://rluders.github.io/cohors-game-demo/docs/asset-production) | Workflow, asset library, interface and effect briefs, and tools. |
| [Development](https://rluders.github.io/cohors-game-demo/docs/development) | Roadmap, state of every system, architecture and decisions. |
| [Glossary](https://rluders.github.io/cohors-game-demo/docs/glossary) | The words of the game, the framework and asset production. |

## Contributing

Community contributions are welcome. You can help improve the framework integration, refine design and balance proposals, expand documentation, report issues, improve accessibility, or contribute art and production workflows.

You are also welcome to take the project further—add content, experiment with new systems, or evolve it toward a more complete game. That direction is community-driven; the purpose of this repository remains to provide a useful, playable demonstration of Cohors.

Developers, artists, sound designers, writers and designers are all welcome:

| Guide | For |
|---|---|
| [CONTRIBUTING.md](./CONTRIBUTING.md) | how to contribute code, art, audio, docs and design; PR process; licensing; credits |
| [CODE_OF_CONDUCT.md](./CODE_OF_CONDUCT.md) | community guidelines and how to report problems |
| [CREDITS.md](./CREDITS.md) | contributors and the third-party work the project builds on |
| [SUPPORT.md](./SUPPORT.md) | where to ask questions |
| [SECURITY.md](./SECURITY.md) | reporting vulnerabilities privately |
| [AGENTS.md](./AGENTS.md) | shared working rules for people and coding agents |

Keep framework changes in the [Cohors Framework repository](https://github.com/rluders/cohors) and game-specific changes here.

## License

The project is licensed under the [MIT License](./LICENSE).

The MIT license applies to the project code and documentation unless a more specific notice says otherwise. Art, audio and animation are licensed under [CC BY 4.0](./LICENSE-ASSETS.md); the project names and logos are not licensed as your own branding. **Some assets, files or third-party materials may have different licensing terms.** Their applicable license and attribution requirements are documented alongside them in their respective directories; always check those notices before reusing or redistributing such material.

---

<div align="center">
  <sub>Open source · Community-driven · Built to demonstrate the <a href="https://github.com/rluders/cohors">Cohors Framework</a></sub>
</div>
