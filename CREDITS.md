# Credits

Cohors: Age of the Rift is made by its community. This file credits people and the third-party work
the project builds on. Asset-level credit also lives in each asset's manifest
(`assets/manifests/<asset-id>.json`).

To be credited, or to correct your entry, open a pull request editing this file, or ask in your
contribution's issue.

## Project

- **Repository owner and maintainer:** [@rluders](https://github.com/rluders)
- **Code and documentation contributors:** see the
  [contributors graph](https://github.com/rluders/cohors-game-demo/graphs/contributors) and git history.

## Art, audio and animation

Credited by asset ID once a deliverable is approved. Use one row per person per asset.

Art, audio and animation are licensed [CC BY 4.0](./LICENSE-ASSETS.md) unless a row says otherwise.

| Asset ID | Slot | Contributor | Link | License |
| --- | --- | --- | --- | --- |
| _none yet_ | | | | |

**Project reference art** is the approved 2D concept, hero, orthographic and material images on the
brief pages. It was generated with OpenAI's ChatGPT image generation from project-written briefs and
directed and reviewed by the maintainer. Prompts and provenance are recorded next to each image in
`art-production/**/chatgpt/*.json`.

## Community

People whose bug reports, playtests, reviews or design ideas shaped the game.

| Name | Contribution |
| --- | --- |
| _none yet_ | |

## Built with

| Project | Used for | License |
| --- | --- | --- |
| [Cohors Framework](https://github.com/rluders/cohors) | simulation and RTS systems | see its repository |
| [Godot Engine](https://godotengine.org) 4.8 .NET | game engine | MIT |
| [.NET](https://dotnet.microsoft.com) | game code runtime | MIT |
| [Next.js](https://nextjs.org), [React](https://react.dev), [Fumadocs](https://fumadocs.dev), [Tailwind CSS](https://tailwindcss.com) | documentation site | MIT |
| [model-viewer](https://modelviewer.dev) | 3D previews in the docs | Apache-2.0 |
| [Blender](https://www.blender.org) | modelling, review renders, exports (tool; not distributed) | GPL |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | local image-to-3D and image generation (tool; not distributed) | GPL-3.0 |

### Workflows and models

- **Pixaroma** ([YouTube](https://www.youtube.com/@Pixaroma), [workflows](https://workflows.pixaroma.com/)):
  - original ComfyUI workflow collection and tutorials;
  - the Cohors Qwen-Image edit graph is adapted from the Ep36 character sheet workflow;
  - included with the maintainer's authorization; the graphs remain Pixaroma's work.
- **PixelArtistry** ([YouTube](https://www.youtube.com/@PixelArtistry_)):
  - original image-to-3D workflows (TRELLIS.2, Pixal3D);
  - the Pixal3D multi-view turnaround approach.
- **Model weights,** each under its publisher's license (see the model cards):
  - [TRELLIS.2](https://huggingface.co/Comfy-Org/TRELLIS.2);
  - [Pixal3D](https://huggingface.co/Comfy-Org/Pixal3D);
  - [MoGe](https://huggingface.co/Comfy-Org/MoGe);
  - [BiRefNet](https://huggingface.co/fashn-ai/BiRefNet);
  - [Qwen-Image 2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1), Qwen Research License (non-commercial), local 2D
    reference generation for this non-commercial demo. Built with Qwen.
  - [Stable Audio 3](https://huggingface.co/stabilityai/stable-audio-3-medium), Stability AI Community License,
    local sound and music candidates; the graph is adapted from the Ep19 text-to-audio workflow. Powered by Stability AI.

### Optional downloads (not in the repository)

The optional VFX packs fetched by `godot/tools/sync_vfx.py` are free to use in a game but not to
redistribute. Each pack's license is recorded in that script and installed with its files.

The project does not claim authorship of upstream tools, workflows or model weights. Keep attribution
and follow each license when you redistribute modified workflows or generated assets.
