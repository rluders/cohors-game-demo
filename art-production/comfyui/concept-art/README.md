# Cohors ComfyUI — Concept Art Workflows

This catalogue selects useful workflows from the user-supplied **Pixaroma All Workflows** archive for Cohors concept development. The archive contains many unrelated workflows; Cohors intentionally selects a small set for game-asset design.

## Credits and source

Workflow collection and tutorials: [Pixaroma](https://www.youtube.com/@Pixaroma) / [Pixaroma All Workflows](https://www.youtube.com/@Pixaroma). The supplied archive did not include an explicit redistribution license. Therefore this repository documents the selected workflow names and dependencies but does **not** redistribute or modify their JSON files. Import the original JSON from the archive you obtained from its creator. Keep creator attribution and follow the creator's current terms.

The selected workflows are:

| Cohors use | Original archive workflow | Recommended purpose |
| --- | --- | --- |
| Text-to-image | Ep04 / Flux 2 Klein 9B FP8 (Distilled) / Image Generation | Create initial vehicle, unit, structure, and prop concepts from a written brief. |
| Image editing | Ep04 / Flux 2 Klein 9B FP8 (Distilled) / One Image Edit | Iterate on an approved silhouette or existing concept without restarting from text. |
| Sketch-to-concept (experimental) | Ep36 / Qwen Image 2.1 / Image Edit - Sketch | Develop a hand sketch into a more finished concept while retaining its composition. |
| Character/unit sheet (experimental) | Ep36 / Qwen Image 2.1 / Character Sheet | Explore consistent character or infantry design presentations. |
| Structure-guided generation (optional) | Ep01 / Z-Image Turbo FP8 AIO txt2img + ControlNet | Explore composition guided by a control image. Requires additional ControlNet/preprocessor assets. |

## Dependency notes

- The Flux 2 Klein 9B text-to-image and one-image-edit graphs use core ComfyUI node types in the supplied versions. They still require the exact model files and a ComfyUI version supporting the Flux 2 Klein nodes.
- The Qwen Image 2.1 sketch and character-sheet workflows include Pixaroma-specific nodes (for example `PixaromaSketch`, `PixaromaPreview`, and related UI nodes). They are **not standalone core-ComfyUI workflows**. Install the creator's currently documented custom-node package and dependencies; if unavailable, use the Flux workflows instead.
- The Z-Image ControlNet workflow includes `AIO_Preprocessor`, `QwenImageDiffsynthControlnet`, and `ModelPatchLoader`. It requires its corresponding preprocessor, ControlNet, and model assets. Treat it as optional until those dependencies are installed and verified.
- Model filenames, quantization, and folder paths can change between archive revisions. Use the model names and notes embedded in the original workflow as the source of truth; do not assume the Image-to-3D downloader installs these models.

## Cohors production recipe

1. Start from the written asset brief and faction visual language.
2. Generate several silhouette/concept candidates with Flux 2 Klein 9B.
3. Select one direction based on gameplay role, faction identity, scale, and readability.
4. Use image editing or sketch-to-concept to refine the selected direction.
5. Produce one complete master concept sheet and separate isolated component references using the Cohors [3D Concept Sheet Standard](/docs/art-direction/concept-sheet-standard).
6. Only after design approval, pass a clean single-subject image to the Image-to-3D workflows.
7. Treat generated geometry as a blockout requiring professional cleanup and in-engine validation.

## Important limitations

Concept generation does not guarantee orthographic accuracy, multi-view consistency, or mechanically valid geometry. Do not treat multiple independently generated views as a consistent 3D design unless they have been checked against the master design. Text labels and dimensions should be added during layout, not trusted to image generation.

## Credits and licensing

- Original workflow collection: [Pixaroma YouTube channel](https://www.youtube.com/@Pixaroma).
- Runtime: [ComfyUI](https://github.com/Comfy-Org/ComfyUI).
- Model licenses and terms are governed by each model publisher. Review them before commercial use or redistribution.

Cohors claims no authorship of the source workflow collection or its custom nodes. This catalogue is a project-specific selection and usage guide.
