# Blender scene validation and export

This is the first concrete Blender integration. It packages an **already authored and rigged Blender scene**; it does not yet create a 3D character from a flat image or automatically infer a skeleton.

## Requirements

- Blender installed locally (the script uses Blender's bundled `bpy` API).
- A Blender scene containing the configured body mesh and armature.
- The body mesh must have an Armature modifier targeting that armature.
- Required bone names and facial shape keys must be listed in the export spec.
- If body animation is enabled, at least one action must be assigned directly or through an NLA strip. If speech lip-sync is enabled, viseme shape keys must be declared.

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

The script fails closed when configured objects, required bones, visemes, assigned actions, or configured skin-weight groups are missing. The optional `required_weighted_bones` list checks that each named bone has at least one mesh vertex with a non-negligible weight. A successful report means structural checks passed; it is not proof of good deformation, believable acting, accurate lip-sync timing, or round-trip fidelity. Those require dedicated tests and review. Blender must be installed separately; this package does not silently download it.

## Deformation and facial-control probes

The export spec can now declare `deformation_probes`, each with a bone name, rotation angle, and minimum expected vertex displacement. The script temporarily rotates that pose bone, reads the evaluated mesh, and fails if the mesh does not respond. The original pose is restored before saving.

`shape_key_probes` temporarily activates each named shape key and checks that it changes vertex positions relative to the Basis key. This catches empty or ineffective controls, but it cannot determine whether a key is the correct phoneme or facial expression. `required_actions` can list action names expected in the active action or the actions assigned to NLA strips. The report records all discovered action names. `required_weighted_bones` checks vertex-group coverage for named bones, catching missing skinning assignments; it does not prove good weight distribution or deformation quality.

These are targeted structural/deformation smoke tests, not a complete biomechanics, animation-quality, or lip-sync evaluation. Add probes for every important joint and validate representative poses in the target application.
