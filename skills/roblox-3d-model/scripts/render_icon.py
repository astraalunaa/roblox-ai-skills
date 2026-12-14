"""Render a painted GLB (paint_by_material.py output) to a square TRANSPARENT icon.

    blender --background --python render_icon.py -- --mesh Spear.glb --color color.png \
        --out IconSpear.png [--rot 45,0,0] [--size 256] [--pad 0.08]

WHY (2026-11-13, Balloon Wars U3.7): a HUD that shows a tool needs an icon that
matches the tool the player actually holds. Drawing a glyph by hand gives an
icon that disagrees with the mesh; rendering the shipped GLB cannot.

Frame: the camera is orthographic, looking from Blender +X toward -X with +Z up
(after the glTF import, Roblox -Z front is Blender +Y). Use --rot (degrees,
XYZ Euler applied to the object) to present the asset: e.g. a spear along Y
reads diagonal with --rot 45,0,0; a flat boomerang faces the camera with
--rot 0,90,0 (write --rot=-20,0,0 for a negative first angle,
or argparse reads it as a flag). --zoom/--pan crop toward one end. The ortho scale fits the ROTATED bounds plus --pad on each side.

Flat, even light (a sun from the camera side plus a bright world) so the paint
colours read as painted. Film is transparent; add an outline afterwards in PIL
if the icon sits on a busy or coloured background.
"""
import argparse, math, sys
import bpy
from mathutils import Euler, Vector


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--mesh", required=True)
    p.add_argument("--color", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--rot", default="0,0,0")
    p.add_argument("--size", type=int, default=256)
    p.add_argument("--pad", type=float, default=0.08)
    p.add_argument("--zoom", type=float, default=1.0, help=">1 crops in (a long thin tool's head)")
    p.add_argument("--pan", default="0,0", help="screen right,up shift as a fraction of the fitted span")
    return p.parse_args(a)


def main():
    a = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a.mesh)
    obs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    img = bpy.data.images.load(a.color)
    mat = bpy.data.materials.new("icon")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.6
    rot = Euler([math.radians(float(x)) for x in a.rot.split(",")], "XYZ")
    for o in obs:
        o.data.materials.clear()
        o.data.materials.append(mat)
        o.rotation_mode = "XYZ"
        o.rotation_euler = rot
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    mid = (lo + hi) / 2
    span = max(hi.y - lo.y, hi.z - lo.z)

    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    bpy.context.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = span * (1 + 2 * a.pad) / a.zoom
    px, pz = (float(v) for v in a.pan.split(","))
    cam.location = (hi.x + 10, mid.y + px * span, mid.z + pz * span)  # screen right = +Y
    cam.rotation_euler = Euler((math.radians(90), 0, math.radians(90)), "XYZ")  # look -X, up +Z
    bpy.context.scene.camera = cam

    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = Euler((math.radians(60), 0, math.radians(110)), "XYZ")
    bpy.context.collection.objects.link(sun)
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
    sc = bpy.context.scene
    sc.world = world
    sc.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in [e.identifier for e in
        bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE_NEXT"
    sc.render.film_transparent = True
    sc.render.resolution_x = sc.render.resolution_y = a.size
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    sc.render.filepath = a.out
    bpy.ops.render.render(write_still=True)
    print("[icon] wrote {} span={:.2f}".format(a.out, span))


main()
