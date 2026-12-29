"""For the tests: where the bones of a finished .blend point, per clip and frame, as one line PROBE {json}.

    blender -b <file.blend> --factory-startup --python art-production/blender/factory/probe.py -- <clip> <frame> [<clip> <frame> ...]
"""
import json
import sys

import bpy

args = sys.argv[sys.argv.index("--") + 1:]
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and not o.name.startswith("Rigify"))
out = []
for clip, frame in zip(args[::2], args[1::2]):
    a = bpy.data.actions[clip]
    rig.animation_data.action = a
    rig.animation_data.action_slot = a.slots[0]
    bpy.context.scene.frame_set(int(frame))
    out.append({b.name: [[round(v, 3) for v in b.head], [round(v, 3) for v in b.vector.normalized()]] for b in rig.pose.bones})
print("PROBE " + json.dumps(out))
