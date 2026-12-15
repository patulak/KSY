"""Render the training examples: 4 OTHER models of every item, each in the pose and size of the test object.

Run from the repository root with Blender 5.x:
    blender -b -P webpage/render_training_examples.py               # all objects
    blender -b -P webpage/render_training_examples.py -- pen rake   # only some objects
Then: python webpage/convert_images.py

All example models are public domain (CC0):
- Poly Haven models (polyhaven.com, CC0), downloaded to assets/training_models/polyhaven/<id>/ with their LICENSE.txt
  (not in git; download list in assets/training_models/README.md);
- our own procedural models from training_models.py (released as CC0).

For every example this opens the item's test scene (SCENES from render_training.py), hides the book and the
test object, lays the example model on the table as it would come to rest (rest()), turns it to the test
object's direction, scales it to the same size (longest dimension) and puts it where the test object lies – and zooms the scene camera onto it like render_training.py.
Output: renders/training/examples/<object>/<NN>_<model>.png and renders/training/examples/credits.json.
"""

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.geometry import intersect_point_tri

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_training  # noqa: E402
import training_models  # noqa: E402
from render_training import BOOK, SCENES, fix_missing_images, frame_object, object_meshes  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
POLYHAVEN = ROOT / "assets" / "training_models" / "polyhaven"
OUTPUT_DIR = ROOT / "renders" / "training" / "examples"
RESOLUTION = (1280, 720)
SAMPLES = 32
render_training.FILL = 0.85  # tighter than the single training image: examples are shown small in a 2 x 2 box

# Examples per object. ("ph", file id, [objects in that file], extra rotation in degrees) = Poly Haven model;
# ("own", variant) = training_models.BUILDERS[object](variant).
EXAMPLES = {
    "pencil": [("ph", "stationery_supplies", [f"stationery_supplies_pencil_{n}"], None) for n in ("new_a", "new_b", "used")]
              + [("own", 0)],  # own flat carpenter's pencil
    "screwdriver": [("ph", "screwdriver", ["screwdriver"], None), ("ph", "flathead_screwdriver", ["flathead_screwdriver"], None),
                    ("ph", "screwdrivers_02", ["screwdrivers_02_a"], None), ("ph", "screwdrivers_02", ["screwdrivers_02_b"], None)],
    "pen": [("ph", "stationery_supplies", [f"stationery_supplies_pen_{n}"], None) for n in ("blue", "fancy")] + [("own", 0), ("own", 1)],
    "hammer": [("ph", "cross_pein_hammer", ["cross_pein_hammer"], None), ("ph", "wooden_hammer_01", ["wooden_hammer_01"], None),
               ("ph", "sledgehammer_01", ["sledgehammer_01"], None), ("own", 0)],
    "pliers": [("ph", "pliers", ["pliers_a", "pliers_b", "pliers_pin"], None),
               ("ph", "tongue_groove_pliers", ["tongue_groove_pliers_l", "tongue_groove_pliers_r"], None), ("own", 0), ("own", 1)],
    "wrench": [("ph", "combination_wrench", ["combination_wrench"], None),
               ("ph", "adjustable_wrench", ["adjustable_wrench", "adjustable_wrench_jaw", "adjustable_wrench_nut"], None),
               ("own", 0), ("own", 1)],
    "broom": [("ph", "plastic_broom", ["plastic_broom"], None),
              ("ph", "wooden_broom", ["wooden_broom", "wooden_broom_bristles", "wooden_broom_handle"], None), ("own", 0), ("own", 1)],
    "bucket": [("ph", "wooden_bucket_01", ["wooden_bucket_01", "wooden_bucket_01_handle"], None), ("own", 0), ("own", 1), ("own", 2)],
    "shovel": [("ph", "rusted_spade_01", ["rusted_spade_01"], None), ("own", 0), ("own", 1), ("own", 3)],
    **{obj: [("own", v) for v in range(4)] for obj in ("spoon", "marker", "ruler", "spatula", "whisk", "tongs", "rake")},
}
UPRIGHT = {"bucket"}  # stays standing along Z, only turned around Z (all other models are laid down by rest())


def world_points(objects) -> np.ndarray:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objects:
        ev = o.evaluated_get(depsgraph)
        me = ev.to_mesh()
        mw = np.array(o.matrix_world)
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        pts.append(co @ mw[:3, :3].T + mw[:3, 3])
        ev.to_mesh_clear()
    return np.concatenate(pts)


def pose(points: np.ndarray):
    """Horizontal direction (angle of the longest spread on the table), centre, floor height and size."""
    xy = points[:, :2] - points[:, :2].mean(axis=0)
    eigval, eigvec = np.linalg.eigh(np.cov(xy.T))
    main = eigvec[:, np.argmax(eigval)]
    angle = math.atan2(main[1], main[0])
    rot = np.array([[math.cos(-angle), -math.sin(-angle)], [math.sin(-angle), math.cos(-angle)]])
    local = (points[:, :2]) @ rot.T
    centre_local = (local.min(axis=0) + local.max(axis=0)) / 2
    centre = rot.T @ centre_local
    size = (points.max(axis=0) - points.min(axis=0))
    return angle, centre, points[:, 2].min(), float(np.max(np.r_[local.max(axis=0) - local.min(axis=0), size[2]]))


def surface_com(objects) -> np.ndarray:
    """Centre of mass approximated by the area-weighted centre of the surface triangles."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total, weighted = 0.0, np.zeros(3)
    for o in objects:
        ev = o.evaluated_get(depsgraph)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        mw = np.array(o.matrix_world)
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
        me.loop_triangles.foreach_get("vertices", tri)
        a, b, c = (co[tri.reshape(-1, 3)[:, k]] for k in range(3))
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        total += area.sum()
        weighted += (area[:, None] * (a + b + c) / 3).sum(axis=0)
        ev.to_mesh_clear()
    return weighted / total


def rest(objects) -> None:
    """Turn the model so it lies on the table as it would come to rest: on a face of its convex hull with the
    centre of mass above that face (stable), choosing the stable face with the lowest centre of mass."""
    points = world_points(objects)
    if len(points) > 40000:
        points = points[:: len(points) // 40000 + 1]
    com = Vector(surface_com(objects))
    bm = bmesh.new()
    for p in points:
        bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=bm.verts[:])
    stable, fallback = [], None
    for f in bm.faces:
        if f.calc_area() < 1e-10:
            continue
        centre = f.calc_center_median()
        normal = f.normal.copy()
        if normal.dot(centre - com) < 0:
            normal.negate()
        height = normal.dot(centre - com)
        if fallback is None or height < fallback[0]:
            fallback = (height, normal)
        vs = [v.co for v in f.verts]
        foot = com + normal * height
        if any(intersect_point_tri(foot, vs[0], vs[i], vs[i + 1]) for i in range(1, len(vs) - 1)):
            stable.append((height, normal))
    bm.free()
    normal = fallback[1]
    if stable:
        # nearly equally low poses (e.g. the two faces of a ruler): keep the side the model was built facing up
        lowest = min(h for h, _ in stable)
        tolerance = 0.02 * float(np.ptp(points, axis=0).max())
        normal = max((n for h, n in stable if h <= lowest + tolerance), key=lambda n: -n.z)
    apply_matrix(objects, normal.rotation_difference(Vector((0, 0, -1))).to_matrix().to_4x4())


def main_angle(points: np.ndarray) -> float:
    xy = points[:, :2] - points[:, :2].mean(axis=0)
    eigval, eigvec = np.linalg.eigh(np.cov(xy.T))
    main = eigvec[:, np.argmax(eigval)]
    return math.atan2(main[1], main[0])


def apply_matrix(objects, matrix: Matrix) -> None:
    roots = [o for o in objects if o.parent not in objects]
    for o in roots:
        o.matrix_world = matrix @ o.matrix_world
    bpy.context.view_layer.update()


def load_polyhaven(file_id: str, names: list) -> list:
    path = POLYHAVEN / file_id / f"{file_id}_1k.blend"
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        dst.objects = list(names)
    for o in dst.objects:
        bpy.context.scene.collection.objects.link(o)
        o.hide_render = o.hide_viewport = False
    for image in bpy.data.images:  # textures saved relative to the model file
        if image.filepath and not image.packed_file and not Path(bpy.path.abspath(image.filepath)).exists():
            local = next((POLYHAVEN / file_id).rglob(Path(image.filepath.replace("\\", "/")).name), None)
            if local:
                image.filepath = str(local)
                image.reload()
    bpy.context.view_layer.update()
    return list(dst.objects)


def render_example(obj: str, index: int, spec) -> dict:
    bpy.ops.wm.open_mainfile(filepath=str(ROOT / SCENES[obj]))
    fix_missing_images()
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = RESOLUTION
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.taa_render_samples = SAMPLES

    test_meshes = object_meshes(scene)
    angle, centre, floor, size = pose(world_points(test_meshes))
    for o in [*test_meshes, bpy.data.objects[BOOK], *bpy.data.objects[BOOK].children_recursive]:
        o.hide_render = True

    if spec[0] == "ph":
        _, file_id, names, extra = spec
        objects = load_polyhaven(file_id, names)
        if extra:
            apply_matrix(objects, Euler([math.radians(a) for a in extra]).to_matrix().to_4x4())
        label = names[0]
        credit = {"source": "Poly Haven", "url": f"https://polyhaven.com/a/{file_id}", "license": "CC0 1.0"}
    else:
        bpy.ops.object.select_all(action="DESELECT")
        objects = [training_models.BUILDERS[obj](spec[1])]
        label = objects[0].name
        credit = {"source": "own procedural model (webpage/training_models.py)", "license": "CC0 1.0"}

    # same size (longest dimension), same direction, centred where the test object lies, standing on the table
    pts = world_points(objects)
    model_size = float(np.ptp(pts, axis=0).max())
    apply_matrix(objects, Matrix.Diagonal((size / model_size,) * 3).to_4x4())
    if obj in UPRIGHT:
        apply_matrix(objects, Matrix.Rotation(angle, 4, "Z"))
    else:
        rest(objects)
        apply_matrix(objects, Matrix.Rotation(angle - main_angle(world_points(objects)), 4, "Z"))
    pts = world_points(objects)
    mid = (pts.min(axis=0) + pts.max(axis=0)) / 2
    apply_matrix(objects, Matrix.Translation(Vector((centre[0] - mid[0], centre[1] - mid[1], floor - pts[:, 2].min()))))

    meshes = [o for o in objects if o.type == "MESH"]
    frame_object(scene, meshes)
    out = OUTPUT_DIR / obj / f"{index + 1:02d}_{label}.png"
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    print(f"Rendered {out}")
    return {"object": obj, "file": out.name, "model": label, **credit}


def main() -> None:
    wanted = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else list(EXAMPLES)
    credits_file = OUTPUT_DIR / "credits.json"
    credits = json.loads(credits_file.read_text(encoding="utf-8")) if credits_file.exists() else {}
    for obj in wanted:
        folder = OUTPUT_DIR / obj
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.png"):
            old.unlink()
        credits[obj] = [render_example(obj, i, spec) for i, spec in enumerate(EXAMPLES[obj])]
    credits_file.write_text(json.dumps(credits, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
