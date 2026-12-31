# Blender rig builder

The `blender-build-rig` command converts a validated, provider-neutral rig JSON file into a Blender armature.

## Run

```bash
character-factory blender-build-rig examples/rigs/quadruped-basic.json --blender blender --output build/quadruped-rig.blend
```

To import a reconstructed GLB directly, use `--input-glb`. A source with exactly one mesh is selected automatically:

```bash
character-factory blender-build-rig rig.json --input-glb build/reconstructed-character.glb --output build/actor.blend
```

The imported mesh is parented to the new armature and receives an Armature modifier. You can alternatively pass `--input-blend scene.blend` to open an existing Blender scene. The two source options are mutually exclusive. If a source contains multiple meshes, pass `--mesh-name` with the exact object name; the builder refuses to guess which mesh is the character body. By default, vertex groups and skin weights are not generated. To opt into a spatial starting point:

```bash
character-factory blender-build-rig rig.json --input-glb build/reconstructed-character.glb --generate-weights --max-influences 4 --falloff-power 2.0 --output build/actor.blend
```

The opt-in method measures each mesh vertex against deform-bone line segments in armature-local coordinates, selects the nearest bones, and normalizes inverse-distance weights. Use `--allowed-bones head,jaw` to restrict influences to a known anatomical region. This is useful when rigging a separately named part or mesh that should only follow a subset of the skeleton. The report records weighted/unweighted vertex counts, influence counts and the algorithm. `--max-distance` can leave vertices outside a chosen rig-local radius unweighted. Existing vertex groups are removed when regeneration is requested so stale assignments are not silently mixed with the new rig.

The allowlist must name existing deform bones. Unknown names, non-deform bones and empty allowlists fail before existing vertex groups are removed. The report records the allowlist used.\n\n**This is still a spatial heuristic, not automatic anatomy-aware skinning.** It has no knowledge of surface regions, joints, muscle volumes, separate armour/eye/teeth meshes, or intended deformation. It can assign a vertex to a geometrically nearby but anatomically wrong bone. Use it only as an initial weight proposal; inspect and correct weights in Blender and run representative deformation probes. Do not label the result production-ready solely because all vertices have normalized weights.

## Current scope

- Creates an armature and one edit bone per validated bone definition.
- Applies each bone's head, tail, deform flag and parent relationship.
- Keeps parent-child bones unconnected unless a future explicit connection field is introduced.
- Can attach an existing mesh by exact object name.
- Can optionally generate nearest-segment spatial weights for deform bones; disabled by default.\n- Supports explicit deform-bone allowlists to constrain a mesh part to a declared rig region.
- Saves a `.blend` file and a sibling `.rig-report.json` report.

Constraints in rig specifications are currently retained by validation but are not yet instantiated in Blender. This builder does not create meshes, infer anatomy from images, infer semantic skin regions, build facial controls, or author animation actions. Blender must be installed separately. The Python runner validates the rig specification before launching Blender.

## Next validation work

A generated armature should only be treated as a rig hierarchy artifact. Actor acceptance still requires meaningful skin weights, joint deformation probes, facial/viseme tests, action coverage, and export round-trip checks.
