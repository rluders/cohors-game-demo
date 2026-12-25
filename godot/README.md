# Cohors: Age of the Rift, the game

A Godot 4.8 .NET project: a skirmish between two factions on one map against an AI.

## Set up

You need Godot 4.8 **.NET**, the .NET 10 SDK, Python 3 and Git.

```bash
cd godot
python3 tools/sync_addons.py          # installs the pinned Cohors into addons/
dotnet build AgeOfTheRift.csproj
godot --headless --path . --import    # once, and after adding assets
godot --path .                        # play
```

Build before you open the editor the first time: the Cohors plugin needs its C# classes.

## Get the full effects

```bash
python3 tools/sync_vfx.py             # explosions, fire, lightning, wind and splats, about 6 MB
python3 tools/build_audio.py          # sounds, mixed from CC0 packs; needs ffmpeg
godot --headless --path . --import
```

These free packs may be used in a game but not redistributed, so Git ignores them. Without them the game draws simpler effects.

## See the 3D models in progress

```bash
python3 tools/preview_assets.py       # needs Pillow and numpy
godot --headless --path . --import
```

This copies unapproved models from the website folder into `assets/preview/`, which Git ignores. Without it buildings are plain shapes and units are flat pictures. With `--art` it remakes the committed pictures from the approved reference art instead. Run it again after the art changes; `--clear` removes it.

## Work

| Command | Purpose |
|---|---|
| `tools/check.sh` | Everything that has to pass: addons, content, build, import, tests |
| `python3 tools/run_tests.py [word …]` | All test suites, or those whose name contains a word |
| `python3 tools/build_content.py` | Regenerates `content/` after a design table changed |
| `godot --path . res://tests/sandbox/sandbox.tscn` | One of every unit and building, no opponent |
| `godot --path . --resolution 1600x900 res://tests/screenshots/screenshots.tscn` | Takes the screenshots of the documentation again. Install the effects first, and remove the previews with `python3 tools/preview_assets.py --clear`: published pictures show approved art only |

Set `GODOT` to the binary if `godot` is not on your `PATH`.

## Learn more

- [How it works](../website/content/development/how-it-works.mdx): the main systems explained, with pictures
- [Architecture](../website/content/development/godot-architecture.mdx): folders, layers, how to add things
- [Cohors dependency](../website/content/development/cohors-dependency.mdx): pin, update, migrate to 0.1.0
- [Assets](assets/README.md): conventions for models and sounds
- [Game design](../website/content/game-design/index.mdx): the rules the game implements
