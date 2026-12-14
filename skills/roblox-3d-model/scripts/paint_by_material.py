"""Paint a flat-colour atlas from PER-PART material names, then export one-material GLB.

    Blender --background --python paint_by_material.py -- \\
        --blend work/Pump/build.blend --outdir work/Pump --name BalloonPump [--uv-margin 0.02]

DEFECT THIS EXISTS FOR. paint_texture.py colours a texel by where its 3D point
sits in the mesh's normalised BOUNDING BOX (bands, blobs). On a code-authored
hard-surface prop the parts interpenetrate and overlap in every axis: a pump's
handle sits inside the barrel's footprint, a flag's pole runs through the
pennant's z-range, a gauge face is 0.03 studs in front of a steel bezel. A
bbox stamp cannot separate them, so colour bleeds onto the wrong part - and the
measured-colour check still passes because the right hex IS in the file, just on
the wrong surface. Here the colour comes from the triangle's OWN material, so it
cannot land on another part.

Material naming: Label_RRGGBB (sRGB hex). A label starting with TEAM marks a
runtime-recolour area: painted pure #FFFFFF in color.png, and alpha 0 in
color_teammask.png. WARNING (measured in Studio 2026-11-07): alpha 0 in a MeshPart
TextureID renders TRANSPARENT and does NOT reveal MeshPart.Color, so the teammask
file does not give you a team colour. Split TEAM faces into their own untextured
mesh instead (see references/traps.md).

Writes sRGB BYTES explicitly (the 2026-09-02 linear-in-sRGB-PNG trap): the hex
byte goes into the file unchanged, image is Non-Color so Blender cannot encode
it a second time. Run check_colours.py on the output to measure, not trust.

Also: --mesh <glb> is accepted, and WELDS on import (trap 0, triangle soup).
Outputs: <name>.glb (one material, no embedded image, Y-up, studs),
<name>.obj, color.png, [color_teammask.png], paint_report.json.
"""
import argparse, json, re, sys
from pathlib import Path
import bpy, bmesh, numpy as np


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--blend")
    g.add_argument("--mesh")
    p.add_argument("--outdir", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--size", type=int, default=1024)
    p.add_argument("--uv-margin", type=float, default=0.02)
    p.add_argument("--angle", type=float, default=66.0)
    p.add_argument("--dilate", type=int, default=16)
    return p.parse_args(a)


HEX = re.compile(r"_([0-9A-Fa-f]{6})(\.\d+)?$")


def load(a):
    if a.blend:
        bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(Path(a.mesh).resolve()))
    obs = [o for o in bpy.data.objects if o.type == "MESH"]
    if len(obs) != 1:
        raise SystemExit("expected one mesh object, got {}".format(len(obs)))
    ob = obs[0]
    if a.mesh:  # weld the glTF triangle soup before unwrapping
        me = ob.data
        if me.has_custom_normals:
            bpy.context.view_layer.objects.active = ob
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        bm = bmesh.new(); bm.from_mesh(me)
        n0 = len(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        print("[paint] welded {} -> {} verts".format(n0, len(bm.verts)))
        bm.to_mesh(me); bm.free()
    return ob


def unwrap(ob, a):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=np.radians(a.angle), island_margin=a.uv_margin,
                             scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def colours(ob):
    out = []
    for m in ob.data.materials:
        mm = HEX.search(m.name)
        if not mm:
            raise SystemExit("material {!r} has no _RRGGBB suffix".format(m.name))
        h = mm.group(1).upper()
        out.append((m.name, "#" + h, m.name.upper().startswith("TEAM"),
                    np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float64) / 255.0))
    return out


def rasterise(ob, cols, size):
    me = ob.data
    me.calc_loop_triangles()
    nl = len(me.loops)
    uv = np.empty(nl * 2); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
    rgb = np.zeros((size, size, 3)); alpha = np.ones((size, size)); hit = np.zeros((size, size), bool)
    owner = -np.ones((size, size), np.int32)
    conflicts = 0
    for lt in me.loop_triangles:
        mi = lt.material_index
        t = uv[list(lt.loops)] * size
        a_, b_, c_ = t
        x0 = max(int(np.floor(t[:, 0].min())) - 1, 0); x1 = min(int(np.ceil(t[:, 0].max())) + 1, size)
        y0 = max(int(np.floor(t[:, 1].min())) - 1, 0); y1 = min(int(np.ceil(t[:, 1].max())) + 1, size)
        if x1 <= x0 or y1 <= y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        d = (b_[1] - c_[1]) * (a_[0] - c_[0]) + (c_[0] - b_[0]) * (a_[1] - c_[1])
        if abs(d) < 1e-14:
            continue
        w0 = ((b_[1] - c_[1]) * (gx - c_[0]) + (c_[0] - b_[0]) * (gy - c_[1])) / d
        w1 = ((c_[1] - a_[1]) * (gx - c_[0]) + (a_[0] - c_[0]) * (gy - c_[1])) / d
        w2 = 1 - w0 - w1
        m = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
        sl = (slice(y0, y1), slice(x0, x1))
        prev = owner[sl][m]
        conflicts += int(((prev >= 0) & (prev != mi)).sum())
        rgb[sl][m] = cols[mi][3]
        alpha[sl][m] = 0.0 if cols[mi][2] else 1.0
        hit[sl][m] = True
        owner[sl][m] = mi
    return rgb, alpha, hit, conflicts


def dilate(img, hit, rounds):
    out, filled = img.copy(), hit.copy()
    for _ in range(rounds):
        acc = np.zeros_like(out); cnt = np.zeros(filled.shape)
        for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)):
            acc += np.roll(np.where(filled[..., None], out, 0), sh, axis=ax)
            cnt += np.roll(filled.astype(float), sh, axis=ax)
        grow = (~filled) & (cnt > 0)
        if not grow.any():
            break
        out[grow] = acc[grow] / cnt[grow][:, None]
        filled |= grow
    return out


def save_png(path, rgba):
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(path.stem, width=w, height=h, alpha=True)
    img.colorspace_settings.name = "Non-Color"   # bytes are ALREADY sRGB
    img.pixels = rgba.reshape(-1).tolist()
    img.filepath_raw = str(path); img.file_format = "PNG"; img.save()


def main():
    a = args()
    out = Path(a.outdir).resolve(); out.mkdir(parents=True, exist_ok=True)
    ob = load(a)
    unwrap(ob, a)
    cols = colours(ob)
    rgb, alpha, hit, conflicts = rasterise(ob, cols, a.size)
    rgb_d = dilate(rgb, hit, a.dilate)
    al_d = dilate(alpha[..., None], hit, a.dilate)[..., 0]
    rgb_d[~hit & (rgb_d.sum(axis=2) == 0)] = 1.0       # far gutter: white, harmless
    save_png(out / "color.png", np.concatenate([rgb_d, np.ones((*hit.shape, 1))], axis=2))
    has_team = any(c[2] for c in cols)
    if has_team:
        al_d = np.where(hit | (al_d < 1), np.round(al_d), 1.0)
        save_png(out / "color_teammask.png", np.concatenate([rgb_d, al_d[..., None]], axis=2))

    # one material for the shipped mesh: Roblox gets geometry + UVs, colour is the Image
    me = ob.data
    for p in me.polygons:
        p.material_index = 0
    keep = bpy.data.materials.new(a.name + "_Atlas")
    me.materials.clear(); me.materials.append(keep)
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    glb = out / (a.name + ".glb")
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True,
                              export_apply=True, export_yup=True, export_materials="PLACEHOLDER")
    bpy.ops.wm.obj_export(filepath=str(out / (a.name + ".obj")), export_selected_objects=True,
                          forward_axis="NEGATIVE_Z", up_axis="Y", export_materials=False)
    me.calc_loop_triangles()
    rep = {"name": a.name, "tris_blender": len(me.loop_triangles), "uv_coverage": round(float(hit.mean()), 4),
           "texel_material_conflicts": conflicts,
           "materials": [{"name": n, "hex": h, "team": t} for n, h, t, _ in cols],
           "color_png": str(out / "color.png"),
           "teammask_png": str(out / "color_teammask.png") if has_team else None, "glb": str(glb)}
    (out / "paint_report.json").write_text(json.dumps(rep, indent=2))
    print("PAINT " + json.dumps(rep))


main()
