#!/usr/bin/env python3
"""Where could smoke or fire come from? Lists the glowing places and the highest parts of a model, with their position
and width in metres as AssetLook.LOOKS wants them (Y up, +Z is the front).

    spots.py O-CLN-BLD-02
"""
import io
import json
import struct
import sys

import numpy as np
from PIL import Image

from lineup import model_of

TYPES = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def triangles(path):
    """Centres, normals, areas and colours of all triangles. Transforms of nodes are not needed: exports have none."""
    raw = path.read_bytes()
    size = struct.unpack("<I", raw[12:16])[0]
    doc, blob = json.loads(raw[20:20 + size]), raw[28 + size:]

    def data(i):
        a = doc["accessors"][i]
        v, kind, n = doc["bufferViews"][a["bufferView"]], np.dtype(TYPES[a["componentType"]]), WIDTH[a["type"]]
        start, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or kind.itemsize * n
        rows = np.lib.stride_tricks.as_strided(np.frombuffer(blob, "u1", offset=start), (a["count"], kind.itemsize * n), (step, 1))
        out = np.frombuffer(rows.tobytes(), kind).reshape(-1, n)
        return out / np.iinfo(kind).max if a.get("normalized") else out

    found = []
    for part in (p for m in doc["meshes"] for p in m["primitives"]):
        look = doc["materials"][part["material"]]["pbrMetallicRoughness"].get("baseColorTexture")
        if not look:
            continue
        v = doc["bufferViews"][doc["images"][doc["textures"][look["index"]]["source"]]["bufferView"]]
        image = np.asarray(Image.open(io.BytesIO(blob[v.get("byteOffset", 0):][:v["byteLength"]])).convert("RGB")) / 255
        f = data(part["indices"]).reshape(-1, 3).astype(int)
        p, uv = data(part["attributes"]["POSITION"])[f], data(part["attributes"]["TEXCOORD_0"])[f].mean(1) % 1
        n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        area = np.linalg.norm(n, axis=1) / 2
        c = image[(uv[:, 1] * (len(image) - 1)).astype(int), (uv[:, 0] * (image.shape[1] - 1)).astype(int)]
        found.append((p.mean(1), n / np.maximum(2 * area, 1e-9)[:, None], area, c))
    return [np.concatenate(k) for k in zip(*found)]


def groups(points, reach):
    left, out = np.arange(len(points)), []
    while len(left):
        mine, edge = [left[0]], [left[0]]
        left = left[1:]
        while edge and len(left):
            near = np.linalg.norm(points[left] - points[edge.pop()], axis=1) < reach
            edge += list(left[near])
            mine += list(left[near])
            left = left[~near]
        out.append(np.array(mine))
    return out


def main():
    path = model_of(sys.argv[1].lower())
    if not path:
        sys.exit("no model of that name")
    at, normal, area, colour = triangles(path)
    lo, hi = at.min(0), at.max(0)
    reach = 0.05 * float((hi - lo).max())
    print(f"{path}\nfrom {lo.round(2)} to {hi.round(2)}")

    def show(title, chosen):
        idx = np.flatnonzero(chosen)
        for g in sorted((idx[g] for g in groups(at[idx], reach)), key=lambda g: -area[g].sum())[:8]:
            middle, width = np.average(at[g], axis=0, weights=area[g] + 1e-9), np.ptp(at[g], axis=0)
            if area[g].sum() > 0.004:
                print(f"{title}: Vector3({middle[0]:.2f}, {middle[1]:.2f}, {middle[2]:.2f})  {width[0]:.2f} x {width[1]:.2f} x {width[2]:.2f} m, faces {np.average(normal[g], axis=0, weights=area[g] + 1e-9).round(1)}")
    c = colour
    show("glow", ((np.minimum(c[:, 1], c[:, 2]) - c[:, 0]) > 0.3) | ((c[:, 0] - c[:, 2] > 0.55) & (c[:, 1] > 0.35)))
    show("high", at[:, 1] > hi[1] - 0.12 * (hi[1] - lo[1]))


if __name__ == "__main__":
    main()
