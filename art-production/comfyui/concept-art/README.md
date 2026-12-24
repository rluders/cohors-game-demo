# Cohors ComfyUI — Concept Art Workflows

This catalogue selects useful workflows from the user-supplied **Pixaroma All Workflows** archive for Cohors concept development. The archive contains many unrelated workflows; Cohors intentionally selects a small set for game-asset design.

## Credits and source

Original workflow collection and tutorials: [Pixaroma](https://www.youtube.com/@Pixaroma), with the archive source at [workflows.pixaroma.com](https://workflows.pixaroma.com/). The selected workflow graphs are third-party work; Cohors does not claim authorship. Preserve the original creator attribution and metadata when using or redistributing them. The project maintainer has authorized including the supplied workflows in this project. This permission does not change the licenses or terms of the underlying AI models, custom nodes, or ComfyUI.

## Included workflow files

The following original Pixaroma workflow JSON files are included in this directory:

| Included file | Original archive workflow | Purpose |
| --- | --- | --- |
| [flux-2-klein-9b-image-generation.json](./workflows/flux-2-klein-9b-image-generation.json) | Ep04 / Flux 2 Klein 9B FP8 (Distilled) / Image Generation | Generate initial vehicle, unit, structure, and prop concepts from an asset brief. |
| [flux-2-klein-9b-one-image-edit.json](./workflows/flux-2-klein-9b-one-image-edit.json) | Ep04 / Flux 2 Klein 9B FP8 (Distilled) / One Image Edit | Refine an existing concept while retaining its source image as reference. |

These files are included from the supplied archive without changing their workflow graphs. They retain the original creator notes, prompt examples, and model references. The image-edit workflow's example input image (`BunnyExplorer.png`) is an example from the source archive and is not bundled; select your own image in the Load Image node.

## Additional recommended workflows

The supplied archive also contains useful optional workflows that are catalogued here but are not yet copied into this directory:

| Original archive workflow | Recommended purpose |
| --- | --- |
| Ep36 / Qwen Image 2.1 / Image Edit - Sketch | Develop a hand sketch into a more finished concept while retaining composition. Requires Pixaroma-specific custom nodes. |
| Ep36 / Qwen Image 2.1 / Character Sheet | Explore character/unit presentation. Requires Pixaroma-specific custom nodes. |
| Ep01 / Z-Image Turbo FP8 AIO txt2img + ControlNet | Structure-guided generation. Requires ControlNet/preprocessor assets and compatible custom nodes. |

## Dependency notes

- The Flux 2 Klein 9B text-to-image and one-image-edit graphs use core ComfyUI node types in the supplied versions. They require the exact model files and a ComfyUI version supporting the Flux 2 Klein nodes.
- The Qwen Image 2.1 sketch and character-sheet workflows include Pixaroma-specific nodes (for example `PixaromaSketch`, `PixaromaPreview`, and related UI nodes). They are **not standalone core-ComfyUI workflows**. Install the creator's currently documented custom-node package and dependencies; if unavailable, use the Flux workflows instead.
- The Z-Image ControlNet workflow includes `AIO_Preprocessor`, `QwenImageDiffsynthControlnet`, and `ModelPatchLoader`. It requires its corresponding preprocessor, ControlNet, and model assets. Treat it as optional until those dependencies are installed and verified.
- Model filenames, quantization, and folder paths can change between archive revisions. Use the model names and notes embedded in each original workflow as the source of truth; do not assume the Image-to-3D downloader installs these models.

## Cohors production recipe

1. Start from the written asset brief and faction visual language.
2. Generate several silhouette/concept candidates with Flux 2 Klein 9B.
3. Select one direction based on gameplay role, faction identity, scale, and readability.
4. Use image editing or sketch-to-concept to refine the selected direction.
5. Produce one complete master concept sheet and separate isolated component references using the Cohors [concept sheet rules](https://rluders.github.io/cohors-game-demo/docs/asset-production/workflow).
6. Only after design approval, pass a clean single-subject image to the Image-to-3D workflows.
7. Treat generated geometry as a blockout requiring professional cleanup and in-engine validation.

## Important limitations

Concept generation does not guarantee orthographic accuracy, multi-view consistency, or mechanically valid geometry. Do not treat multiple independently generated views as a consistent 3D design unless they have been checked against the master design. Text labels and dimensions should be added during layout, not trusted to image generation.

## Credits and third-party terms

- Original workflow collection/tutorials: [Pixaroma](https://www.youtube.com/@Pixaroma).
- Workflow archive: [Pixaroma All Workflows](https://workflows.pixaroma.com/).
- Runtime: [ComfyUI](https://github.com/Comfy-Org/ComfyUI).
- Model licenses and terms are governed by each model publisher. Review them before commercial use or redistribution.

Cohors claims no authorship of Pixaroma's source workflows or custom nodes. The project-specific selection, production recipe, and documentation are maintained by Cohors.
