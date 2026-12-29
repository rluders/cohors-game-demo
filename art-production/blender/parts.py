"""Make a generated part (weapon, gear, moving building piece) ready to attach.

    flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/parts.py -- \
        --asset H-DOM-UNIT-02 --part rifle

Reads the newest art-production/<cat>/<id>/parts/<part>/*-trellis2-*.glb and writes
art-production/<cat>/<id>/blender/<id>_<part>.glb:
  - cleaned like repair.py (weld, normals, smooth by angle), loose fragments removed
  - longest side scaled to PARTS[part]["length"] (m), long axis on Y with the front (muzzle) towards -Y like the unit, up on +Z
  - origin at the pivot (grip for weapons, hinge for moving parts) so the engine can parent it to a socket
  - named <id>_<part>; the mesh carries extras {"socket": ...} naming the socket it attaches to
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).parent))
import lowpoly as lp  # noqa: E402

# pivot: fraction along the long axis (0 = back end) and height (0 = bottom) of the bounding box
PARTS = {
    "rifle": {"length": 0.75, "pivot": (0.38, 0.0), "socket": "hand_r"},
}


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"asset": None, "part": None}
    for i, k in enumerate(a):
        if k.startswith("--") and k[2:] in out and i + 1 < len(a):
            out[k[2:]] = a[i + 1]
    out["asset"] = out["asset"].upper()
    return out


def main():
    a = args()
    aid, part = a["asset"], a["part"]
    spec = PARTS[part]
    d = lp.out_dir(aid)
    src = sorted((d.parent / "parts" / part).glob("*-trellis2-*.glb"))[-1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for o in bpy.context.scene.objects:
        o.select_set(o in meshes)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.parent = None
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in [o for o in bpy.context.scene.objects if o.type != "MESH"]:
        bpy.data.objects.remove(o)

    # clean: weld, drop fragments under 1% of the faces, normals
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    seen, islands = set(), []
    for f in bm.faces:
        if f in seen:
            continue
        stack, isl = [f], []
        seen.add(f)
        while stack:
            g = stack.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h)
                        stack.append(h)
        islands.append(isl)
    small = [f for isl in islands if len(isl) < 0.01 * len(bm.faces) for f in isl]
    bmesh.ops.delete(bm, geom=small, context="FACES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    bpy.ops.object.shade_smooth_by_angle(angle=0.61)

    # orient: long horizontal axis to +Y
    # transform the mesh data directly: operators need a view-layer context that background runs lack
    xs = [v.co.x for v in obj.data.vertices]
    ys = [v.co.y for v in obj.data.vertices]
    if max(xs) - min(xs) > max(ys) - min(ys):
        obj.data.transform(Matrix.Rotation(-math.pi / 2, 4, "Z"))  # +X (muzzle in the side view) -> -Y, the unit's front
    obj.data.update()
    s = spec["length"] / max(obj.dimensions)
    obj.data.transform(Matrix.Scale(s, 4))
    obj.data.update()

    # pivot
    vs = [obj.matrix_world @ v.co for v in obj.data.vertices]
    lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    fy, fz = spec["pivot"]
    pivot = Vector(((lo.x + hi.x) / 2, hi.y - (hi.y - lo.y) * fy, lo.z + (hi.z - lo.z) * fz))  # back end is +Y
    obj.data.transform(Matrix.Translation(-pivot))
    obj.location = (0, 0, 0)

    obj.name = obj.data.name = f"{aid}_{part}"
    obj["socket"] = spec["socket"]
    obj["source"] = str(src.name)
    out = d / f"{aid.lower()}_{part}.glb"
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_extras=True, export_yup=True,
                              export_image_format="JPEG", export_jpeg_quality=90)
    print(f"PART {aid}_{part} tris={sum(len(p.vertices) - 2 for p in obj.data.polygons)} "
          f"size={[round(x, 2) for x in obj.dimensions]} socket={spec['socket']} -> {out}")


if __name__ == "__main__":
    main()
