"""One stack's flat as a dollhouse GLB, from tools/extract_plan3d.py's JSON.

usage: blender -b --factory-startup -P blender/build_plan3d.py -- <plan.json> <out.glb>

Plan coordinates are metres, x right and z down the brochure page. Blender is Z-up, so a plan point (x, z) is
written as (x, -z, height); the glTF exporter turns that into three.js (x, height, z).
Walls: mesh `walls` (solid walls, plus sill and head pieces around each window opening) and mesh `partitions`, a
lighter shade. Windows: frame rails at sill and head (`frames`) and a see-through pane (`glass`). Floors: one mesh per
room, named `room:<type>:<i>`, timber or tile by room type.
"""
import json, sys
from pathlib import Path

import bmesh
import bpy

SRC, OUT = (Path(a) for a in sys.argv[sys.argv.index('--') + 1:][:2])
J = json.loads(SRC.read_text())

WALL_H, SILL, HEAD, SLAB, MIN_T = 2.8, 1.0, 2.1, 0.05, 0.08
TIMBER, TILE = (0.42, 0.24, 0.12), (0.52, 0.56, 0.58)
COLOURS = {'bedroom': TIMBER, 'living': TIMBER, 'other': TIMBER, 'kitchen': TILE, 'bath': TILE, 'yard': TILE,
           'shelter': (0.45, 0.45, 0.47), 'ledge': (0.60, 0.60, 0.58)}
WALL, PARTITION, FRAME, RAIL = (0.82, 0.81, 0.78), (0.95, 0.94, 0.91), (0.15, 0.15, 0.16), 0.05


def material(name, rgb, rough=0.9):
    m = bpy.data.materials.new(name)
    bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = (*rgb, 1)
    bsdf.inputs['Roughness'].default_value = rough
    return m


def box(bm, x0, z0, x1, z1, h0, h1):
    if x1 - x0 < MIN_T:
        c = (x0 + x1) / 2; x0, x1 = c - MIN_T / 2, c + MIN_T / 2
    if z1 - z0 < MIN_T:
        c = (z0 + z1) / 2; z0, z1 = c - MIN_T / 2, c + MIN_T / 2
    v = [bm.verts.new((x, -z, h)) for h in (h0, h1) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([v[i] for i in f])


def obj(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


bpy.ops.wm.read_factory_settings(use_empty=True)

bm, part, frames, glass = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
for w in J['walls']:
    x0, z0, x1, z1 = w['rect']
    if w['kind'] == 'window':
        box(bm, x0, z0, x1, z1, 0, SILL); box(bm, x0, z0, x1, z1, HEAD, WALL_H)
        box(frames, x0, z0, x1, z1, SILL, SILL + RAIL); box(frames, x0, z0, x1, z1, HEAD - RAIL, HEAD)
        box(glass, x0, z0, x1, z1, SILL + RAIL, HEAD - RAIL)
    else:
        box(bm if w['kind'] == 'solid' else part, x0, z0, x1, z1, 0, WALL_H)
obj('walls', bm, material('wall', WALL, 0.95))
obj('partitions', part, material('partition', PARTITION, 0.95))
obj('frames', frames, material('frame', FRAME, 0.4))
g = material('glass', (0.75, 0.88, 0.95), 0.05)
next(n for n in g.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Alpha'].default_value = 0.25
g.surface_render_method = 'BLENDED'                       # exported as alphaMode BLEND
obj('glass', glass, g)

mats = {t: material(f'floor-{t}', c) for t, c in COLOURS.items()}
for i, r in enumerate(J['rooms']):
    if len(r['poly']) < 3:                                 # degenerate outline: no floor
        continue
    bm = bmesh.new()
    top = [bm.verts.new((x, -z, SLAB)) for x, z in r['poly']]
    try:
        face = bm.faces.new(top)
    except (ValueError, TypeError):                        # self-touching outline: skip this floor
        bm.free(); continue
    if face.normal.z < 0:
        face.normal_flip()
    bmesh.ops.extrude_face_region(bm, geom=[face])
    for v in bm.verts:
        if v not in top:
            v.co.z = 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj(f"room:{r['type']}:{i}", bm, mats.get(r['type'], mats['other']))

OUT.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=str(OUT), export_format='GLB', export_apply=False, export_yup=True,
                          export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7)
print(f'wrote {OUT} ({OUT.stat().st_size // 1024} KB), walls {len(J["walls"])}, rooms {len(J["rooms"])}')
