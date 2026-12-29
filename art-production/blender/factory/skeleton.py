"""CrimsonSkeleton: the one skeleton of every humanoid in the game, and how other skeletons translate to it.

Providers (Mixamo, Rigify, clips made by hand) come and go. Whatever they deliver is turned into these bones, so nothing
after the rig has to know where a rig or a clip came from. Metres, front -Y, up Z, left is +X, sides end in .L and .R.
"""
import re

NAME = "CrimsonSkeleton"
_SIDE = {"shoulder": "chest", "upper_arm": "shoulder", "forearm": "upper_arm", "hand": "forearm", "fingers": "hand",
         "thigh": "hips", "shin": "thigh", "foot": "shin", "toe": "foot"}
PARENT = {"root": None, "hips": "root", "spine": "hips", "chest": "spine", "neck": "chest", "head": "neck",
          **{b + s: (p if p in ("chest", "hips") else p + s) for s in (".L", ".R") for b, p in _SIDE.items()}, "weapon_r": "hand.R"}
OPTIONAL = {"cloth_front": "hips", "cloth_back": "hips"}  # hanging cloth, where the figure wears some

# Direction of a limb: from its own joint to the joint of this bone. The others keep the direction they have.
TOWARDS = {b + s: t + s for s in (".L", ".R") for b, t in (("upper_arm", "forearm"), ("forearm", "hand"), ("thigh", "shin"), ("shin", "foot"))}

_MIXAMO = {"hips": "Hips", "spine": "Spine", "chest": "Spine2", "neck": "Neck", "head": "Head",
           **{b + s: side + m for s, side in ((".L", "Left"), (".R", "Right")) for b, m in
              (("shoulder", "Shoulder"), ("upper_arm", "Arm"), ("forearm", "ForeArm"), ("hand", "Hand"), ("thigh", "UpLeg"), ("shin", "Leg"),
               ("foot", "Foot"), ("toe", "ToeBase"))}}
REQUIRED = [b for b in _MIXAMO if not b.startswith(("toe", "neck", "shoulder"))]


def bare(name):
    """The bone name without the namespace that Mixamo puts in front: mixamorig:, mixamorig7: or mixamorig_."""
    return re.sub(r"^mixamorig\d*[:_]?", "", name)


def translate(names):
    """{our bone: their bone} for a foreign skeleton, by its bone names. Raises when it is no humanoid that we know."""
    ours = {n: n for n in names if n in _MIXAMO}
    theirs = {bare(n): n for n in names}
    found = ours if all(b in ours for b in REQUIRED) else {b: theirs[m] for b, m in _MIXAMO.items() if m in theirs}
    lost = [b for b in REQUIRED if b not in found]
    if lost:
        raise ValueError(f"this skeleton is neither Mixamo nor {NAME}: no bone for {', '.join(lost[:6])}")
    return found


def owner(their_bone):
    """Our bone that takes over the skin weights of a Mixamo bone. Fingers go together, small bones to their parent."""
    n = bare(their_bone)
    back = {m: b for b, m in _MIXAMO.items()}
    if n in back:
        return back[n]
    side = ".L" if n.startswith("Left") else ".R" if n.startswith("Right") else ""
    rest = n[4:] if side == ".L" else n[5:]
    if side and rest.startswith("Hand"):
        return "fingers" + side
    if side and rest.startswith("Toe"):
        return "toe" + side
    return "chest" if n.startswith("Spine") else "head" if n.startswith(("Head", "Jaw")) or n.endswith("Eye") else None


def mixamo_name(bone):
    return "mixamorig:" + _MIXAMO[bone] if bone in _MIXAMO else None


def faults(armature):
    """What makes an armature something else than the canonical skeleton."""
    has = {b.name: b.parent.name if b.parent else None for b in armature.data.bones}
    out = [f"no {b}" for b in PARENT if b not in has]
    out += [f"{b} hangs on {has[b]}, not on {p}" for b, p in {**PARENT, **OPTIONAL}.items() if b in has and has[b] != p]
    out += [f"unknown bone {b}" for b in has if b not in PARENT and b not in OPTIONAL]
    if armature.name != NAME:
        out.append(f"the skeleton is called {armature.name}")
    if any(abs(s - 1) > 1e-4 for s in armature.scale):
        out.append("the skeleton is scaled")
    return out
