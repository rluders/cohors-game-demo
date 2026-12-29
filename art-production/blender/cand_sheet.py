"""Side-by-side of candidate reconstructions made by ai_produce.compare_candidates.

    python3 cand_sheet.py <ASSET-ID> <n> [out.png]

Row 0: hero reference. Rows 1..n: candN through the hero camera, 3/4 view and rear view.
"""
import os
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from review_sheet import hero  # noqa: E402

CACHE = os.path.expanduser("~/.cache/cohors-look")
W, H = 480, 320


def main():
    aid, n = sys.argv[1], int(sys.argv[2])
    out = sys.argv[3] if len(sys.argv) > 3 else os.path.join(CACHE, aid.lower(), "candidates.png")
    S = Image.new("RGB", (W * 3, H * (n + 1)), (30, 30, 30))
    S.paste(Image.open(hero(aid)).convert("RGB").resize((W, H)), (0, 0))
    d = ImageDraw.Draw(S)
    d.text((6, 4), f"{aid} hero", fill=(255, 220, 0))
    for i in range(1, n + 1):
        for j, view in enumerate(("herocam", "q34", "rear")):
            p = os.path.join(CACHE, aid.lower(), f"cand{i}", f"{view}.png")
            if os.path.exists(p):
                S.paste(Image.open(p).convert("RGB").resize((W, H)), (j * W, i * H))
        d.text((6, i * H + 4), f"cand{i}", fill=(255, 220, 0))
    S.save(out)
    print(out)


if __name__ == "__main__":
    main()
