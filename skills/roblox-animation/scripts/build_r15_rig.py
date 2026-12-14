"""build_r15_rig.py - build an R15 FK rig .blend the roblox-animation tooling can drive.

DEFECT IT EXISTS FOR (2026-11-07, Balloon Wars): the rig named in LOCAL.md was a
static block-R15 MESH with no armature, so calibrate_rig refused it and no clip
could be authored. This builds box parts at block-R15 sizes, skinned to an
armature whose bone frames follow the conventions anim_render.py/to_roblox.py
assume. Verified afterwards IN STUDIO on a real R15 (not only by rbx_axis_check,
which is circular against a rig built to the exporter's convention): hand
positions for Glide/Flap/Pump/Tumble/Victory matched the authored intents.

    blender --background --python build_r15_rig.py -- <out.blend>
Then point LOCAL.md's rig path at <out.blend>.
"""
import bpy, bmesh, sys
from mathutils import Vector

out = sys.argv[sys.argv.index("--") + 1]
for o in list(bpy.data.objects):
    if o.type == "MESH":
        bpy.data.objects.remove(o)

arm_data = bpy.data.armatures.new("R15Arm")
arm = bpy.data.objects.new("R15Rig", arm_data)
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones

def bone(name, head, tail, parent=None, zdir=(0, -1, 0), deform=False):
    b = eb.new(name)
    b.head, b.tail = Vector(head), Vector(tail)
    b.align_roll(Vector(zdir))
    b.use_deform = deform
    if parent:
        b.parent = eb[parent]
    return b

bone("ROOT", (0, 0, 0), (0, 1, 0), zdir=(0, 0, 1))
bone("HumanoidRootPart", (0, 0, 3.0), (0, 0, 3.5), "ROOT", deform=True)
bone("PROPERTIES", (0, 0, 6.0), (0, 0, 6.3), "ROOT")
def pair(ctrl, defn, head, tail, parent):
    bone(ctrl, head, tail, parent)
    bone(defn, head, tail, ctrl, deform=True)
pair("TORSO", "LowerTorso", (0, 0, 2.0), (0, 0, 2.4), "HumanoidRootPart")
pair("UpTorso", "UpperTorso", (0, 0, 2.4), (0, 0, 4.0), "LowerTorso")
pair("HEAD", "Head", (0, 0, 4.0), (0, 0, 5.1), "UpperTorso")
for s, sx in (("R", 1), ("L", -1)):
    side = "Right" if s == "R" else "Left"
    pair(f"FK_UpperArm.{s}", f"{side}UpperArm", (sx * 1.0, 0, 3.763), (sx * 1.0, 0, 3.03), "UpperTorso")
    pair(f"FK_LowerArm.{s}", f"{side}LowerArm", (sx * 1.5, 0, 3.03), (sx * 1.5, 0, 2.27), f"{side}UpperArm")
    pair(f"FK_Hand.{s}", f"{side}Hand", (sx * 1.5, 0, 2.27), (sx * 1.5, 0, 2.0), f"{side}LowerArm")
    pair(f"FK_UpperLeg.{s}", f"{side}UpperLeg", (sx * 0.5, 0, 2.0), (sx * 0.5, 0, 1.3), "LowerTorso")
    pair(f"FK_LowerLeg.{s}", f"{side}LowerLeg", (sx * 0.5, 0, 1.3), (sx * 0.5, 0, 0.25), f"{side}UpperLeg")
    pair(f"FK_Foot.{s}", f"{side}Foot", (sx * 0.5, 0, 0.25), (sx * 0.5, 0, 0.0), f"{side}LowerLeg")
bpy.ops.object.mode_set(mode="POSE")
for pb in arm.pose.bones:
    pb.rotation_mode = "XYZ"
P = arm.pose.bones["PROPERTIES"]
for k in ("ARM_IK_FK.L", "ARM_IK_FK.R", "LEG_IK_FK.L", "LEG_IK_FK.R"):
    P[k] = 1.0  # inert switch kept for spec compatibility; FK is always live on this rig
bpy.ops.object.mode_set(mode="OBJECT")

# ---- box parts at the measured block-R15 extents (x0,x1,y0,y1,z0,z1) ----
parts = {
    "LowerTorso": (-1, 1, -0.5, 0.5, 2.0, 2.4),
    "UpperTorso": (-1, 1, -0.5, 0.5, 2.4, 4.0),
    "Head": (-0.6, 0.6, -0.6, 0.6, 3.9, 5.1),
}
for s, sx in (("Right", 1), ("Left", -1)):
    lo, hi = sorted((sx * 1.0, sx * 2.0))
    parts[f"{s}UpperArm"] = (lo, hi, -0.5, 0.5, 2.78, 3.95)
    parts[f"{s}LowerArm"] = (lo + 0.02, hi - 0.02, -0.48, 0.48, 2.25, 3.30)
    parts[f"{s}Hand"] = (lo + 0.05, hi - 0.05, -0.45, 0.45, 2.0, 2.29)
    lo, hi = sorted((0.0, sx * 1.0))
    parts[f"{s}UpperLeg"] = (lo, hi, -0.5, 0.5, 0.97, 2.19)
    parts[f"{s}LowerLeg"] = (lo + 0.02, hi - 0.02, -0.48, 0.48, 0.2, 1.4)
    parts[f"{s}Foot"] = (lo, hi, -0.5, 0.5, 0.0, 0.3)
# orientation markers so facing and roll are readable on a plain render
parts["Head#face"] = (-0.3, 0.3, 0.6, 0.68, 4.35, 4.6)
parts["UpperTorso#chest"] = (-0.5, 0.5, 0.5, 0.55, 3.3, 3.6)

me = bpy.data.meshes.new("R15Box")
bm = bmesh.new()
groups = {}
for name, (x0, x1, y0, y1, z0, z1) in parts.items():
    grp = name.split("#")[0]
    vs = [bm.verts.new((x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    idx = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    for f in idx:
        bm.faces.new([vs[i] for i in f])
    groups.setdefault(grp, []).extend(vs)
bm.verts.index_update()
bm.to_mesh(me)
ob = bpy.data.objects.new("R15Body", me)
bpy.context.collection.objects.link(ob)
for grp, vs in groups.items():
    vg = ob.vertex_groups.new(name=grp)
    vg.add([v.index for v in vs], 1.0, "REPLACE")
bm.free()
ob.parent = arm
mod = ob.modifiers.new("Armature", "ARMATURE")
mod.object = arm

# ---- rest Action at frame 0 (the skill keys into it) ----
arm.animation_data_create()
act = bpy.data.actions.new("ArmatureAction.001")
arm.animation_data.action = act
for pb in arm.pose.bones:
    if pb.bone.use_deform:
        continue
    pb.keyframe_insert("location", frame=0)
    pb.keyframe_insert("rotation_euler", frame=0)
for k in P.keys():
    P.keyframe_insert(f'["{k}"]', frame=0)

# ---- report frames so the conventions can be checked, not assumed ----
for n in ("ROOT", "TORSO", "UpTorso", "HEAD", "FK_UpperArm.R", "FK_UpperArm.L", "FK_UpperLeg.R"):
    m = arm.data.bones[n].matrix_local.to_3x3()
    print(n, "X", tuple(round(c, 3) for c in m.col[0]), "Y", tuple(round(c, 3) for c in m.col[1]),
          "Z", tuple(round(c, 3) for c in m.col[2]))
bpy.ops.wm.save_as_mainfile(filepath=out)
print("saved", out)
