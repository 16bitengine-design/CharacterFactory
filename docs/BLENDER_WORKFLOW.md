# Blender scene validation and export

This is the first concrete Blender integration. It packages an **already authored and rigged Blender scene**; it does not yet create a 3D character from a flat image or automatically infer a skeleton.

## Requirements

- Blender installed locally (the script uses Blender's bundled `bpy` API).
- A Blender scene containing the configured body mesh and armature.
- The body mesh must have an Armature modifier targeting that armature.
- Required bone names and facial shape keys must be listed in the export spec.
- If body animation is enabled, the armature must contain animation data. If speech lip-sync is enabled, viseme shape keys must be declared.

## Run

Copy `examples/blender-export-spec.json` and edit the scene path, object names, bone names, and viseme names to match the authored scene.

```bash
character-factory blender-export examples/blender-export-spec.json --blender "C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" --output-dir build/my-character
```

On macOS/Linux, `--blender blender` works when Blender is on PATH.

## Outputs

- `<character_id>.blend` — editable Blender source scene.
- `<character_id>.glb` — glTF binary export with animation export enabled.
- `<character_id>.fbx` — FBX export with animation baking enabled.
- `validation-report.json` — names of validated objects, bones, shape keys, and output paths.

The script fails closed when configured objects, required bones, visemes, or animation data are missing. A successful report means structural checks passed; it is not proof of good deformation, believable acting, accurate lip-sync timing, or round-trip fidelity. Those require dedicated tests and review. Blender must be installed separately; this package does not silently download it.
