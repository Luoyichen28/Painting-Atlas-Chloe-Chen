"""Build a three-part, image-driven deconstruction of one selected painting.

Workflow: search Painting Atlas, select one result, click "Send selected painting
to Blender", then run this script in Blender's Scripting workspace. The scene
compares the source, detected object masks, and depth-arranged voxel-like cubes.
"""
import bpy
import json
import math
import statistics
from pathlib import Path
from mathutils import Vector

script_text = bpy.data.texts.get("blender_gallery.py")
if script_text is None or not script_text.filepath:
    candidates = [
        text for text in bpy.data.texts
        if text.name.startswith("blender_gallery.py") and text.filepath
    ]
    script_text = candidates[-1] if candidates else None
if script_text is None or not script_text.filepath:
    raise RuntimeError(
        "Open blender_gallery.py from the Painting Atlas project folder in Blender's Text Editor, "
        "then run it again. Do not run a copied script stored only inside the .blend file."
    )
SCRIPT_FILE = Path(bpy.path.abspath(script_text.filepath)).resolve()
if not SCRIPT_FILE.is_file():
    raise FileNotFoundError(f"Could not locate the opened Blender script on disk: {SCRIPT_FILE}")
ROOT = SCRIPT_FILE.parent
SELECTED = ROOT / "blender_output" / "selected_result.json"
COLLECTION_NAME = "PaintingAtlas_Gallery"

if not SELECTED.exists():
    raise FileNotFoundError(
        f"No painting selected yet. Search in Painting Atlas and click its Blender button: {SELECTED}"
    )
item = json.loads(SELECTED.read_text(encoding="utf-8"))
image_path = Path(item["image_path"])
if not image_path.exists():
    raise FileNotFoundError(f"Selected image is missing: {image_path}")

# Refresh only this generated collection. Other scene content is left alone.
old = bpy.data.collections.get(COLLECTION_NAME)
if old:
    for obj in list(old.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(old)
gallery = bpy.data.collections.new(COLLECTION_NAME)
bpy.context.scene.collection.children.link(gallery)

image = bpy.data.images.load(str(image_path), check_existing=True)
image.pack()
image_width, image_height = map(int, image.size)
aspect = image_width / max(image_height, 1)
panel_width = min(3.25, 2.8 * aspect)
panel_height = panel_width / max(aspect, 0.01)
panel_x = (-4.25, 0.0, 4.25)

def link_object(obj):
    for collection in list(obj.users_collection):
        collection.objects.unlink(obj)
    gallery.objects.link(obj)
    return obj

def make_image_material(source, name, interpolation="Linear"):
    material = bpy.data.materials.new(name=name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes.get("Principled BSDF")
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = source
    texture.interpolation = interpolation
    links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    shader.inputs["Roughness"].default_value = 0.82
    return material

def srgb_to_linear(value):
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

painting_material = make_image_material(image, f"Source · {item['title'][:40]}")

def make_panel(name, x, width, height, material):
    vertices = [(-width/2, 0, -height/2), (width/2, 0, -height/2),
                (width/2, 0, height/2), (-width/2, 0, height/2)]
    mesh = bpy.data.meshes.new(name + " Mesh")
    mesh.from_pydata(vertices, [], [(0, 1, 2, 3)])
    mesh.update()
    uv = mesh.uv_layers.new(name="Image UV")
    for loop_index, point in zip(mesh.polygons[0].loop_indices,
                                 ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[loop_index].uv = point
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    gallery.objects.link(obj)
    obj.location.x = x
    return obj

def add_text(body, location, size, name):
    curve = bpy.data.curves.new(name, type="FONT")
    curve.body = body[:90]
    curve.size = size
    curve.extrude = 0
    obj = bpy.data.objects.new(name, curve)
    gallery.objects.link(obj)
    obj.location = location
    obj.rotation_euler[0] = math.radians(90)
    return obj

# Use object-instance masks and relative depth produced by the web app.
analysis = item.get("analysis")
if not analysis or not analysis.get("colors"):
    raise RuntimeError("Send this painting again from Painting Atlas so it includes object masks and a depth map.")
grid_width = int(analysis["grid_width"])
grid_height = int(analysis["grid_height"])
cell_count = grid_width * grid_height
objects = analysis.get("objects", [])
depth_values = analysis["depth"]
colour_samples = [tuple(channel / 255.0 for channel in rgb) for rgb in analysis["colors"]]

# Sample more of the original painting's palette for faithful cube colours.
palette_size = 12
means = [colour_samples[len(colour_samples) // 2]]
while len(means) < palette_size:
    means.append(max(colour_samples, key=lambda colour: min(
        sum((colour[k] - mean[k]) ** 2 for k in range(3)) for mean in means
    )))
for _ in range(8):
    buckets = [[] for _ in means]
    for colour in colour_samples:
        palette_index = min(range(len(means)), key=lambda j: sum(
            (colour[k] - means[j][k]) ** 2 for k in range(3)
        ))
        buckets[palette_index].append(colour)
    means = [tuple(sum(colour[k] for colour in bucket) / len(bucket) for k in range(3))
             if bucket else means[j] for j, bucket in enumerate(buckets)]
colour_labels = [min(range(len(means)), key=lambda j: sum(
    (colour[k] - means[j][k]) ** 2 for k in range(3)
)) for colour in colour_samples]

# Smooth the palette labels and reduce their resolution into broad source-colour blocks.
smoothed_labels = colour_labels[:]
for row in range(1, grid_height - 1):
    for column in range(1, grid_width - 1):
        nearby = [colour_labels[(row + dy) * grid_width + column + dx]
                  for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        winner = max(set(nearby), key=nearby.count)
        if nearby.count(winner) >= 5:
            smoothed_labels[row * grid_width + column] = winner
colour_labels = smoothed_labels
if grid_width >= grid_height:
    map_width = 28
    map_height = max(16, round(map_width * grid_height / grid_width))
else:
    map_height = 28
    map_width = max(16, round(map_height * grid_width / grid_height))
map_pixels = [0.0] * (map_width * map_height * 4)
for row in range(map_height):
    source_row = min(grid_height - 1, round((row + 0.5) * grid_height / map_height))
    for column in range(map_width):
        source_column = min(grid_width - 1, round((column + 0.5) * grid_width / map_width))
        palette_index = colour_labels[source_row * grid_width + source_column]
        offset = ((map_height - 1 - row) * map_width + column) * 4
        map_pixels[offset:offset + 4] = (*[srgb_to_linear(c) for c in means[palette_index]], 1.0)
segmentation_image = bpy.data.images.new(
    name=f"Atlas Broad Colour Blocks · {item['title'][:32]}",
    width=map_width, height=map_height, alpha=False
)
segmentation_image.colorspace_settings.name = "Non-Color"
segmentation_image.pixels.foreach_set(map_pixels)
segmentation_image.pack()
segmentation_material = make_image_material(segmentation_image, "Original Palette Colour Blocks", "Closest")
make_panel("01 · Source Painting", panel_x[0], panel_width, panel_height, painting_material)
make_panel("02 · Broad Colour Blocks", panel_x[1], panel_width, panel_height, segmentation_material)

owners = [-1] * cell_count
for object_index, detected in enumerate(objects):
    for cell, inside in enumerate(detected.get("mask", [])[:cell_count]):
        if inside and owners[cell] < 0:
            owners[cell] = object_index

palette_materials = []
for index, colour in enumerate(means):
    linear_colour = tuple(srgb_to_linear(channel) for channel in colour)
    material = bpy.data.materials.new(name=f"Cube Palette {index + 1:02d}")
    material.diffuse_color = (*linear_colour, 1.0)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*linear_colour, 1.0)
    shader.inputs["Roughness"].default_value = 0.68
    palette_materials.append(material)

cube_faces = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
              (3, 7, 6, 2), (1, 2, 6, 5), (0, 4, 7, 3))
cell_width = panel_width / grid_width * 0.90
cell_height = panel_height / grid_height * 0.90
detected_labels = []
for object_index, detected in enumerate(objects):
    mask = detected.get("mask", [])
    cells = [cell for cell, inside in enumerate(mask[:cell_count])
             if inside and owners[cell] == object_index]
    if not cells:
        continue
    vertices = []
    faces = []
    material_ids = []
    object_depth = statistics.median(float(depth_values[cell]) for cell in cells)
    for cell in cells:
        row, column = divmod(cell, grid_width)
        x = (column + 0.5) / grid_width * panel_width - panel_width / 2
        z = (0.5 - (row + 0.5) / grid_height) * panel_height
        local_depth = max(0.0, min(1.0, float(depth_values[cell])))
        depth = object_depth * 0.65 + local_depth * 0.35
        # Higher relative depth moves the block toward the viewer (negative Y).
        y = -0.15 - depth * 0.55
        block_depth = min(cell_width, cell_height) * (0.85 + depth * 0.8)
        hx, hy, hz = cell_width / 2, block_depth / 2, cell_height / 2
        base = len(vertices)
        vertices.extend(((x-hx, y-hy, z-hz), (x+hx, y-hy, z-hz),
                         (x+hx, y+hy, z-hz), (x-hx, y+hy, z-hz),
                         (x-hx, y-hy, z+hz), (x+hx, y-hy, z+hz),
                         (x+hx, y+hy, z+hz), (x-hx, y+hy, z+hz)))
        for cube_face in cube_faces:
            faces.append(tuple(base + vertex for vertex in cube_face))
            material_ids.append(colour_labels[cell])
    mesh = bpy.data.meshes.new(f"Subject Cubes {object_index + 1:02d}")
    mesh.from_pydata(vertices, [], faces)
    for material in palette_materials:
        mesh.materials.append(material)
    mesh.update()
    for polygon, material_index in zip(mesh.polygons, material_ids):
        polygon.material_index = material_index
    obj = bpy.data.objects.new(
        f"03 · {detected.get('label', 'Subject')} · {len(cells)} cubes", mesh
    )
    gallery.objects.link(obj)
    obj.location.x = panel_x[2]
    obj["detected_class"] = detected.get("label", "object")
    obj["confidence"] = float(detected.get("confidence", 0))
    obj["cube_count"] = len(cells)
    obj["depth_source"] = analysis.get("depth_model", "relative depth map")
    detected_labels.append(f"{detected.get('label', 'object')} {detected.get('confidence', 0):.2f}")

label_y = -1.05
add_text("01  SOURCE IMAGE", (panel_x[0] - panel_width/2, label_y,
                              panel_height/2 + 0.33), 0.17, "Source Heading")
add_text("02  PALETTE BLOCKS", (panel_x[1] - panel_width/2, label_y,
                                panel_height/2 + 0.33), 0.17, "Regions Heading")
add_text("03  DEPTH CUBES", (panel_x[2] - panel_width/2, label_y,
                                 panel_height/2 + 0.33), 0.17, "Relief Heading")
add_text(item.get("title", "Untitled")[:72],
         (panel_x[0] - panel_width/2, label_y, -panel_height/2 - 0.30),
         0.14, "Artwork Title")
add_text(f"{item.get('artist', '')}  ·  {item.get('date', '')}"[:90],
         (panel_x[0] - panel_width/2, label_y, -panel_height/2 - 0.52),
         0.11, "Artwork Metadata")
add_text("Simplified source colours · broad regions",
         (panel_x[1] - panel_width/2, label_y, -panel_height/2 - 0.30),
         0.105, "Region Method")
add_text(("Detected: " + ", ".join(detected_labels))[:90] if detected_labels else "No recognizable objects detected",
         (panel_x[2] - panel_width/2, label_y, -panel_height/2 - 0.30),
         0.095, "Depth Method")
add_text("Relative depth · nearer blocks project toward viewer",
         (panel_x[2] - panel_width/2, label_y, -panel_height/2 - 0.50),
         0.095, "Depth Note")

# A single softbox makes the separate geometric colour forms legible in material preview.
light_data = bpy.data.lights.new("Atlas Analysis Softbox", type="AREA")
light = bpy.data.objects.new("Atlas Analysis Softbox", light_data)
gallery.objects.link(light)
light.location = (0, -7, 5)
light_data.energy = 2400
light_data.shape = "RECTANGLE"
light_data.size = 12
light_data.size_y = 7
light.rotation_euler = (math.radians(24), 0, 0)

camera_data = bpy.data.cameras.new("Atlas Deconstruction Camera")
camera = bpy.data.objects.new("Atlas Deconstruction Camera", camera_data)
gallery.objects.link(camera)
camera.location = (0, -22, 7)
camera.rotation_euler = (Vector((0, 0, 0)) - camera.location).to_track_quat("-Z", "Y").to_euler()
camera_data.type = "ORTHO"
camera_data.ortho_scale = 14
scene = bpy.context.scene
scene.camera = camera
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 1800
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100

# Frame the full triptych in the interactive viewport and display its textures.
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.shading.type = "MATERIAL"
            region_3d = area.spaces.active.region_3d
            region_3d.view_perspective = "ORTHO"
            region_3d.view_location = (0, 0, 0)
            region_3d.view_rotation = camera.rotation_euler.to_quaternion()
            region_3d.view_distance = 13

# Keep the Blender scene in sync with later selections made in the Streamlit app.
watch_namespace = bpy.app.driver_namespace
watch_state = watch_namespace.setdefault(
    "painting_atlas_selection_watch", {"mtime": SELECTED.stat().st_mtime_ns}
)
watch_callback = watch_state.get("callback")
if not watch_callback or not bpy.app.timers.is_registered(watch_callback):
    def watch_selected_result():
        try:
            current_mtime = SELECTED.stat().st_mtime_ns
            if current_mtime != watch_state["mtime"]:
                source_code = SCRIPT_FILE.read_text(encoding="utf-8")
                # Commit the change only after the updated analysis builds successfully.
                exec(compile(source_code, str(SCRIPT_FILE), "exec"), {"__name__": "__main__"})
                watch_state["mtime"] = current_mtime
                for screen in bpy.data.screens:
                    for area in screen.areas:
                        area.tag_redraw()
        except Exception as exc:
            print(f"Painting Atlas live update failed: {exc}")
        return 1.0

    watch_state["callback"] = watch_selected_result
    bpy.app.timers.register(watch_selected_result, first_interval=1.0, persistent=True)

print(f"Built image deconstruction for {item.get('title', 'selected painting')}")
