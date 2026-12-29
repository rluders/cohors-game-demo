#!/usr/bin/env python3
"""Mixes the sounds of the game (assets/audio) from three CC0 sound packs by Kenney. The recipes below are also the
record of what each file is made of. Needs git and ffmpeg.

  build_audio.py            make every sound
  build_audio.py weapon     only the events whose name contains the word
"""
import concurrent.futures
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "audio"
# Name in the recipes -> repository, commit, folder of the sounds.
PACKS = {
    "interface": ("https://github.com/Calinou/kenney-interface-sounds", "4596a49", "wav"),
    "impact": ("https://github.com/Boyquotes/kenney-impact-sounds-for-godot", "999dd16", "ogg"),
    "scifi": ("https://github.com/Boyquotes/kenney-sci-fi-sounds-for-godot", "c094967", "ogg"),
}
# Event -> (loudness of the peak in dB, variants). A variant is a mix of layers: (pack/sound, speed, seconds, gain).
# A lower speed is also a lower pitch.


def each(numbers, *layers):
    """One variant for each number; `#` in a sound name becomes the number."""
    return [[(name.replace("#", f"{n:03d}"), speed, seconds, gain) for name, speed, seconds, gain in layers] for n in numbers]


SOUNDS = {
    "ui_click": (-14, each([1], ("interface/click_#", 1.0, 0.2, 1.0))),
    "ui_refused": (-10, each([4], ("interface/error_#", 1.0, 0.5, 1.0))),
    "ui_place": (-8, each([1], ("impact/impact_plate_heavy_#", 0.9, 0.5, 1.0), ("interface/drop_#", 1.0, 0.3, 0.5))),
    "ui_alert": (-8, each([1], ("interface/bong_#", 0.8, 0.6, 1.0))),
    "ui_news": (-10, each([2], ("interface/confirmation_#", 1.0, 0.6, 1.0))),

    "weapon_infantry_fire": (-6, each([0, 1, 2], ("scifi/explosion_crunch_000", 1.8, 0.16, 1.0), ("impact/impact_generic_light_#", 1.0, 0.1, 0.6))),
    "weapon_engineer_fire": (-9, each([0, 1, 2], ("scifi/explosion_crunch_000", 2.3, 0.11, 1.0), ("impact/impact_generic_light_#", 1.3, 0.1, 0.6))),
    "weapon_marksman_fire": (-4, each([0, 1, 2], ("scifi/explosion_crunch_001", 1.5, 0.5, 1.0), ("impact/impact_metal_light_#", 1.2, 0.2, 0.4))),
    "weapon_field_medic_fire": (-9, each([0, 1, 2], ("scifi/explosion_crunch_000", 2.1, 0.12, 1.0), ("impact/impact_generic_light_#", 1.2, 0.1, 0.6))),
    "weapon_bonemender_fire": (-8, each([0, 1, 2], ("impact/impact_plank_medium_#", 1.2, 0.3, 1.0), ("impact/impact_generic_light_#", 0.8, 0.2, 0.6))),
    "heal": (-14, each([0, 1, 2], ("scifi/force_field_#", 2.2, 0.35, 1.0))),
    "weapon_heavy_tank_fire": (-1, each([1, 2, 3], ("scifi/low_frequency_explosion_001", 1.0, 0.9, 1.0), ("scifi/explosion_crunch_#", 0.9, 0.9, 0.8))),
    "weapon_patrol_cutter_fire": (-4, each([1, 2, 3], ("scifi/explosion_crunch_#", 1.3, 0.45, 1.0), ("impact/impact_plate_medium_#", 1.0, 0.4, 0.4))),
    "weapon_interceptor_fire": (-7, each([0, 1, 2], ("scifi/explosion_crunch_000", 1.6, 0.14, 1.0), ("impact/impact_plate_medium_#", 1.3, 0.12, 0.5))),
    "weapon_builder_fire": (-8, each([0, 1, 2], ("impact/impact_tin_medium_#", 0.9, 0.2, 1.0), ("scifi/explosion_crunch_000", 1.7, 0.14, 0.7))),
    "weapon_warrior_fire": (-6, each([0, 1, 2], ("impact/impact_plate_light_#", 0.9, 0.5, 0.7), ("scifi/force_field_#", 1.8, 0.3, 0.6))),
    "weapon_annihilator_fire": (-3, each([0, 1, 2], ("impact/impact_plank_medium_#", 0.7, 0.8, 1.0), ("impact/impact_metal_heavy_#", 0.7, 0.4, 0.9))),
    "weapon_colossus_fire": (-1, each([0, 1, 2], ("scifi/low_frequency_explosion_000", 0.8, 1.6, 1.0), ("scifi/explosion_crunch_#", 0.6, 1.2, 0.6))),
    "weapon_war_barge_fire": (-2, each([2, 3, 4], ("scifi/explosion_crunch_#", 0.7, 1.4, 1.0), ("impact/impact_wood_heavy_#", 0.7, 0.4, 0.7))),
    "weapon_storm_roc_fire": (-6, each([0, 1, 2], ("impact/impact_plank_medium_#", 1.1, 0.3, 0.8), ("scifi/force_field_#", 1.3, 0.5, 0.6))),

    "impact_kinetic": (-12, each([0, 1, 2], ("impact/impact_metal_light_#", 1.0, 0.25, 1.0))),
    "impact_piercing": (-9, each([0, 1, 3], ("impact/impact_metal_medium_#", 0.9, 0.3, 1.0))),
    "impact_explosive": (-3, each([1, 2, 3], ("scifi/explosion_crunch_#", 1.0, 1.0, 1.0))),
    "impact_siege": (-2, each([0, 1, 2], ("scifi/explosion_crunch_003", 0.7, 1.4, 1.0), ("impact/impact_mining_#", 0.7, 1.0, 0.8))),
    "impact_melee": (-8, each([0, 1, 2], ("impact/impact_punch_heavy_#", 1.0, 0.4, 1.0), ("impact/impact_plate_medium_#", 1.0, 0.4, 0.4))),
    "impact_aether": (-8, each([0, 1, 2], ("impact/impact_glass_medium_#", 0.9, 0.5, 0.6), ("scifi/force_field_#", 1.4, 0.5, 1.0))),
    "impact_deflected": (-12, each([0, 1, 2], ("impact/impact_tin_medium_#", 1.2, 0.2, 1.0))),

    "death_infantry": (-9, each([0, 1], ("impact/impact_soft_heavy_#", 0.9, 0.5, 1.0))),
    "death_vehicle": (-1, each([2, 4], ("scifi/explosion_crunch_#", 0.8, 1.6, 1.0), ("impact/impact_plate_heavy_#", 0.7, 0.6, 0.6))),
    "collapse_dominion": (0, each([0, 1], ("scifi/low_frequency_explosion_000", 0.8, 2.2, 1.0), ("scifi/explosion_crunch_004", 0.6, 2.2, 0.8), ("impact/impact_plate_heavy_#", 0.5, 1.0, 0.7))),
    "collapse_clans": (0, each([0, 1], ("scifi/low_frequency_explosion_000", 0.7, 2.4, 1.0), ("scifi/explosion_crunch_004", 0.6, 2.2, 0.6), ("impact/impact_plank_medium_#", 0.5, 1.4, 1.0))),

    "harvest_materials": (-12, each([0, 1, 2], ("impact/impact_mining_#", 1.0, 0.8, 1.0))),
    "harvest_aether": (-13, each([0, 1, 2], ("impact/impact_glass_light_#", 0.8, 0.3, 1.0), ("scifi/force_field_#", 1.6, 0.5, 0.4))),
    "build_done_dominion": (-7, each([0], ("scifi/door_close_#", 0.8, 0.6, 1.0), ("impact/impact_bell_heavy_#", 1.2, 0.8, 0.3))),
    "build_done_clans": (-7, each([1], ("impact/impact_wood_heavy_#", 0.7, 0.4, 1.0), ("impact/impact_bell_heavy_#", 0.6, 1.5, 0.4))),
    "produce_done_dominion": (-10, each([0], ("scifi/door_open_#", 1.0, 0.5, 1.0))),
    "produce_done_clans": (-10, each([2], ("impact/impact_wood_medium_#", 0.8, 0.4, 1.0), ("impact/impact_metal_light_#", 0.8, 0.3, 0.5))),
    "rift_captured": (-3, each([0], ("impact/impact_bell_heavy_001", 0.5, 2.6, 0.9), ("scifi/force_field_#", 0.5, 1.8, 1.0))),
    "ambience_rift": (-14, each([0], ("scifi/space_engine_low_#", 0.7, 6.8, 1.0))),
}
# These repeat: the end is blended into the start over this many seconds.
LOOP_BLEND = {"ambience_rift": 1.5}


def fetch(name: str, folder: Path) -> dict[str, Path]:
    url, commit, suffix = PACKS[name]
    git = ["git", "-c", "core.hooksPath=/dev/null", "-C", str(folder)]
    subprocess.run(["git", "clone", "-q", url, str(folder)], check=True)
    subprocess.run([*git, "checkout", "-q", commit], check=True)
    return {f"{name}/{path.stem}": path for path in folder.rglob(f"*.{suffix}")}


def run_filter(inputs: list[Path], graph: str, *output: str) -> str:
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-y"]
    for path in inputs:
        command += ["-i", str(path)]
    done = subprocess.run([*command, "-filter_complex", graph, "-map", "[out]", *output], capture_output=True, text=True)
    if done.returncode != 0:
        sys.exit(done.stderr)
    return done.stderr


def mix(event: str, number: int, peak: float, layers: list, files: dict[str, Path]) -> None:
    missing = [layer[0] for layer in layers if layer[0] not in files]
    if missing:
        sys.exit(f"{event}: not in the packs: {', '.join(missing)}")
    parts = []
    for i, (_name, speed, seconds, gain) in enumerate(layers):
        fade = min(0.3, seconds * 0.5)
        ending = "" if event in LOOP_BLEND else f",afade=t=out:st={seconds - fade}:d={fade}"
        parts.append(f"[{i}]aresample=44100,aformat=channel_layouts=mono,asetrate={int(44100 * speed)},aresample=44100,"
                     f"atrim=0:{seconds}{ending},volume={gain}[l{i}]")
    joined = "".join(f"[l{i}]" for i in range(len(layers)))
    graph = ";".join(parts) + f";{joined}amix=inputs={len(layers)}:duration=longest:normalize=0"
    if event in LOOP_BLEND:
        blend = LOOP_BLEND[event]
        length = max(layer[2] for layer in layers)
        graph += (f",asplit[a][b];[a]atrim={blend}:{length},asetpts=PTS-STARTPTS,afade=t=out:st={length - 2 * blend}:d={blend}:curve=qsin[rest];"
                  f"[b]atrim=0:{blend},asetpts=PTS-STARTPTS,afade=t=in:d={blend}:curve=qsin,adelay={int((length - 2 * blend) * 1000)}[head];"
                  "[rest][head]amix=inputs=2:duration=longest:normalize=0")
    inputs = [files[layer[0]] for layer in layers]
    report = run_filter(inputs, graph + ",volumedetect[out]", "-f", "null", "-")
    loudest = float(report.split("max_volume:")[1].split("dB")[0])
    target = OUTPUT / f"{event}_{number}.ogg"
    run_filter(inputs, f"{graph},volume={peak - loudest - 1}dB[out]", "-map_metadata", "-1", "-c:a", "libvorbis", "-q:a", "4", str(target))


def main() -> None:
    words = sys.argv[1:]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary, concurrent.futures.ThreadPoolExecutor(3) as pool:
        files: dict[str, Path] = {}
        for found in pool.map(lambda name: fetch(name, Path(temporary) / name), PACKS):
            files |= found
        jobs = [pool.submit(mix, event, number, peak, layers, files)
                for event, (peak, variants) in SOUNDS.items() if not words or any(word in event for word in words)
                for number, layers in enumerate(variants, 1)]
        for job in jobs:
            job.result()
    print(f"{len(jobs)} sounds in {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
