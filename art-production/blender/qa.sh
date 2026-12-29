#!/usr/bin/env bash
# Score one building candidate after herofit.produce + herofit.review_renders.
#   ./qa.sh h-dom-bld-01 <hero.png>
set -euo pipefail
id=$1; hero=$2; L=~/.cache/cohors-look/$id
cd "$(dirname "$0")"
python3 score.py --hero "$hero" --render "$L/${id}_kit_herocam.png" --mask "$L/hero_mask.npy" \
  --clay "$L/clay_herocam.png" --edge-out "$L/edges.png" --sheet "$L/sheet.png" \
  --extra "$L/glb_back.png" "$L/glb_side.png" "$L/glb_left.png" "$L/glb_zoom.png" "$L/wire.png" | tee "$L/score.txt"
python3 -c "import json;r=json.load(open('$L/meshqa.json'));print('meshqa ok' if r['ok'] else 'meshqa FAIL', r['fails'], 'tris', r['tris'], 'texel', r.get('texel_px_per_m_2k'))" | tee -a "$L/score.txt"
