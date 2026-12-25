# Contributing to Cohors: Age of the Rift

Thank you for helping. This project is an open-source, playable technology demo of the
[Cohors Framework](https://github.com/rluders/cohors). It welcomes developers, artists, sound
designers, writers and game designers.

Before anything else:
- read the [Code of Conduct](./CODE_OF_CONDUCT.md);
- read [AGENTS.md](./AGENTS.md), the shared working rules for people and coding agents.

The [documentation site](https://rluders.github.io/cohors-game-demo/) is the source of truth for design
and production specifications.

- [Ways to contribute](#ways-to-contribute)
- [For developers](#for-developers)
- [For artists and sound designers](#for-artists-and-sound-designers)
- [For writers and game designers](#for-writers-and-game-designers)
- [AI-assisted contributions](#ai-assisted-contributions)
- [Pull requests and review](#pull-requests-and-review)
- [Licensing of contributions](#licensing-of-contributions)
- [Credits](#credits)

## Ways to contribute

| You can | Start here |
| --- | --- |
| Report a bug or a confusing framework API | [Bug report](https://github.com/rluders/cohors-game-demo/issues/new/choose) |
| Propose a feature, rule or balance change | [Feature or design proposal](https://github.com/rluders/cohors-game-demo/issues/new/choose) |
| Pick up work | issues labelled `good first issue`, `help wanted`, `art wanted` or `documentation` |
| Contribute art, audio or animation | [Art contribution](https://github.com/rluders/cohors-game-demo/issues/new/choose) issue first, then a PR |
| Improve documentation | edit the MDX page under `website/content/` and open a PR |
| Ask a question | [SUPPORT.md](./SUPPORT.md) |

For anything larger than a small fix, **open or comment on an issue first**. That avoids
duplicate work and lets a maintainer confirm the scope before you invest time.

Framework changes belong in the [Cohors repository](https://github.com/rluders/cohors). Game-specific
changes belong here. If you hit a framework limitation, describe it in an issue. Don't copy
framework internals into the game.

## For developers

### Set up

| Part | Needs | Guide |
| --- | --- | --- |
| Game (`godot/`) | Godot 4.8 **.NET**, .NET 10 SDK, Python 3, Git | [godot/README.md](./godot/README.md) |
| Docs site (`website/`) | Node.js 24 and npm | [website/README.md](./website/README.md) |
| Asset tools (`art-production/`) | Python 3, Blender 5.x; ComfyUI optional | [Asset Production docs](https://rluders.github.io/cohors-game-demo/docs/asset-production) |

```bash
git clone https://github.com/<you>/cohors-game-demo.git
cd cohors-game-demo/godot
python3 tools/sync_addons.py        # pinned Cohors into addons/ (never edit godot/addons/)
dotnet build AgeOfTheRift.csproj
tools/check.sh                      # everything CI runs for the game
```

### How we work

- **Manual-first, AI-welcoming.** Implement against Cohors yourself when practical. The friction you
  find is valuable feedback, so report it. Tools and agents are welcome; you own the result
  ([AGENTS.md](./AGENTS.md)).
- **Data-driven values.** Unit, building and rule numbers live in the design tables on the docs site.
  `godot/content/` is generated from them with `python3 tools/build_content.py`. Change the table,
  not the generated file.
- **One change, three places.** A rule change updates its design page, its code and its test together,
  and the traceability page when a system changes state.
- **Simulation is deterministic.** Keep presentation (VFX, UI, audio) out of authoritative simulation
  state, and follow the Cohors fixed-tick and command contracts.
- **Small, focused PRs.** Avoid unrelated refactors and new dependencies without a stated reason.

### Before you open a PR

```bash
cd godot && tools/check.sh                              # game changes
cd website && npm run typecheck && npm run build        # docs or website changes
```

CI runs both on every pull request. Say in the PR which checks you ran and what they printed.

### Branches and commits

- Fork, then branch from `main`: `feat/…`, `fix/…`, `docs/…`, `art/<asset-id>-…`.
- Write commit messages in the imperative mood, with a short subject and a body that explains why.
  Conventional prefixes (`feat:`, `fix:`, `docs:`) are welcome.
- Sign off your commits (`git commit -s`). It certifies the
  [Developer Certificate of Origin](https://developercertificate.org/): you wrote the change, or have
  the right to submit it under the project's licenses.

## For artists and sound designers

Art is produced against **briefs**. Each unit, building, map, interface element and effect has a page
on the docs site with its ID (for example `O-CLN-BLD-02`), purpose, size, style notes and a list of
**slots** (`CON-01` concept sheet, `CON-02` hero view, `MOD-02` game-ready model, `TEX-01` textures,
and so on).

### Workflow

1. **Pick a brief and a slot.** Browse
   [Game Design](https://rluders.github.io/cohors-game-demo/docs/game-design) (units, buildings),
   [Maps](https://rluders.github.io/cohors-game-demo/docs/maps) (environment) and
   [Asset Production](https://rluders.github.io/cohors-game-demo/docs/asset-production) (interface, effects).
   Slots marked `planned` are open.
2. **Claim it.** Open an [Art contribution](https://github.com/rluders/cohors-game-demo/issues/new/choose)
   issue with the asset ID, the slot and a rough sketch or plan. A maintainer confirms that the slot is
   free and answers design questions.
3. **Read the standards:**
   - [Art Direction](https://rluders.github.io/cohors-game-demo/docs/art-direction): style, faction
     language, palette, readability at RTS camera distance.
   - [Workflow](https://rluders.github.io/cohors-game-demo/docs/asset-production/workflow): what a
     concept sheet contains, and modelling and review steps.
   - [Asset Library](https://rluders.github.io/cohors-game-demo/docs/asset-production/asset-library):
     folders, file names, slot IDs and manifests.
4. **Share work in progress early.** Post images in the issue; small iterations beat one big reveal.
5. **Open a PR** with the deliverable in its canonical folder (below) and a manifest.

### Where files go

| Deliverable | Folder | Format |
| --- | --- | --- |
| Concept sheets, hero and orthographic views | `assets/concepts/<asset-id>/` | PNG, at least 1024 px on the long edge |
| Editable 3D source | `assets/models/<asset-id>/` | `.blend` (Blender 4.x or 5.x) |
| Game-ready model | `assets/models/<asset-id>/` | glTF 2.0 binary (`.glb`), 1 unit = 1 m, pivot at the base centre, front facing −Y in Blender |
| Textures | `assets/textures/<asset-id>/` | PNG; suffixes `_basecolor`, `_normal`, `_roughness`, `_metallic`, `_ao`, `_emissive` |
| Animation | `assets/animation/<asset-id>/` | glTF or FBX, clips named `<unit>_<action>` |
| Audio | `assets/audio/{sfx,music,voice}/` | WAV master (48 kHz, 24-bit) + Ogg Vorbis export |
| Interface | `assets/ui/<asset-id>/` | SVG or PNG with the scale variants the brief lists |
| Manifest (every deliverable) | `assets/manifests/<asset-id>.json` | see the Asset Library page |

Budgets come from the brief:
- triangle count by building footprint, or by unit and vehicle class;
- texture size;
- clip length.

Readability at the gameplay camera matters more than close-up detail.

### What a good art PR includes

- The files in their canonical folders, and a manifest that names you, the tools used, your sources
  and the license.
- A preview image: the asset at the gameplay camera, plus a close view, and the reference beside it
  when you worked from one.
- Any open questions or known gaps, stated plainly.

Keep large working files (high-poly sculpts, layered PSDs, DAW sessions) out of the repository unless the
brief asks for them. Link them instead. Don't commit generated caches, renders of renders, or zero-byte
placeholders.

### Review and approval

- A maintainer reviews against the brief, the art direction and the technical budget, and may ask for
  changes.
- Only the repository owner marks a slot `approved`. Approval can take a few rounds; that is normal,
  not a judgement of your skill.
- Approved deliverables are credited by asset ID in [CREDITS.md](./CREDITS.md) and in their manifest.

## For writers and game designers

- **Design proposals:** open a feature or design proposal issue. Show what it changes for the player,
  which systems it touches, and how it could be tested. Values are provisional until playtested, so
  bring evidence (a playtest note, a calculation, a comparison).
- **Lore and text:** follow the tone on the [world and faction pages](https://rluders.github.io/cohors-game-demo/docs/game-design).
  Keep all names, factions and designs original.
- **Docs:** pages are MDX in `website/content/`. Check navigation (`meta.json`) when you add, move or
  remove a page, and run `npm run typecheck` and `npm run build`.

## AI-assisted contributions

AI tools are welcome for code, docs and art, with three conditions:

1. **Disclose material use.** In the PR, and for assets in the manifest: name the tool and model, and
   for generated images the prompt and source images. The project already does this for its own
   reference art (`art-production/**/chatgpt/*.json`).
2. **You hold the rights to submit it.** Use only tools whose terms let you contribute the output under
   this project's licenses. Don't prompt with the names of living artists, or with other games' or
   studios' characters, logos or designs.
3. **You verified it.** Generated code is tested; generated art meets the brief and the review gate.
   Never present unverified output as checked.

### Labels

| Label | Meaning |
| --- | --- |
| `area:game`, `area:framework`, `area:docs`, `area:art`, `area:audio`, `area:tooling`, `area:ci` | which part of the project |
| `priority:critical` … `priority:low` | order of work |
| `good first issue`, `help wanted`, `art wanted` | open to new contributors |
| `epic` | a larger initiative split into sub-issues |
| `needs-implementation`, `amaru`, `amaru:analysis` | ready for [Amaru Light](https://github.com/amaru-oss/amaru-light), the optional coding bot, to pick up |
| `amaru:working`, `amaru:blocked`, `amaru:hold` | bot status; `amaru:hold` keeps it away |
| `needs-human` | needs a person: art, design calls, owner decisions; the bot skips it |
| `needs-review`, `needs-review:adversarial` | asks for a bot review of a pull request |

The bot is optional. Every issue stays workable by a person, and a person can claim any issue by
commenting on it.

## Pull requests and review

- Fill in the [PR template](./.github/PULL_REQUEST_TEMPLATE.md): problem, approach, Cohors versus
  game-side responsibility, AI use, validation and known limitations.
- Keep PRs focused, one topic each. Draft PRs are welcome for early feedback.
- Reviewers aim to answer within a week. Ping the PR politely if it has been longer.
- Address feedback with new commits; the maintainer may squash on merge.
- Only the repository owner merges.

## Licensing of contributions

| Contribution | License | Notes |
| --- | --- | --- |
| Code, configuration, scripts | [MIT](./LICENSE) | by submitting, you license your contribution under MIT |
| Documentation | [MIT](./LICENSE) | same |
| Original art, models, textures, animation, audio | [CC BY 4.0](./LICENSE-ASSETS.md) | you keep your copyright and are credited by asset ID |
| Third-party material | its own license | allowed only if the license permits use and redistribution in this repository; record source, license and attribution in the manifest and the folder notice |

- **The root license doesn't override more specific notices.** Some packs, such as the optional VFX
  downloaded by `godot/tools/sync_vfx.py`, may be used but not redistributed, so Git ignores them.
- **Never commit material you don't have the right to share:** ripped game assets, stock files under
  non-redistributable licenses, or fonts without an embedding licence.

## Credits

Everyone who contributes is credited:
- **Code and docs:** git history and the GitHub contributors graph.
- **Art, audio and animation:** [CREDITS.md](./CREDITS.md), by asset ID, and the asset's manifest.
  Credit appears with your preferred name and an optional link.
- **Bug reports, playtests and design ideas** that shape the game: the Community section of CREDITS.md.

Thank you for making Cohors better.
