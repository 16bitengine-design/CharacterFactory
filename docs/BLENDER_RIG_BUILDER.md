# Blender rig builder

The `blender-build-rig` command converts a validated, provider-neutral rig JSON file into a Blender armature.

## Run

```bash
character-factory blender-build-rig examples/rigs/quadruped-basic.json --blender blender --output build/quadruped-rig.blend
```

To attach an existing mesh object in the Blender scene, provide its exact object name:

```bash
character-factory blender-build-rig rig.json --mesh-name BodyMesh --output build/actor.blend
```

The optional mesh is parented to the new armature and receives an Armature modifier. By default, vertex groups and skin weights are not generated. To opt into a spatial starting point:

```bash\ncharacter-factory blender-build-rig rig.json --mesh-name BodyMesh --generate-weights --max-influences 4 --falloff-power 2.0 --output build/actor.blend\n```\n\nThe opt-in method measures each mesh vertex against deform-bone line segments in armature-local coordinates, selects the nearest bones, and normalizes inverse-distance weights. The report records weighted/unweighted vertex counts, influence counts and the algorithm. `--max-distance` can leave vertices outside a chosen rig-local radius unweighted. Existing vertex groups are removed when regeneration is requested so stale assignments are not silently mixed with the new rig.\n\n**This is a spatial heuristic, not anatomy-aware skinning.** It has no knowledge of surface regions, joints, muscle volumes, separate armour/eye/teeth meshes, or intended deformation. It can assign a vertex to a geometrically nearby but anatomically wrong bone. Use it only as an initial weight proposal; inspect and correct weights in Blender and run representative deformation probes. Do not label the result production-ready solely because all vertices have normalized weights.\n\n## Current scope

- Creates an armature and one edit bone per validated bone definition.
- Applies each bone's head, tail, deform flag and parent relationship.
- Keeps parent-child bones unconnected unless a future explicit connection field is introduced.
- Can attach an existing mesh by exact object name.\n- Can optionally generate nearest-segment spatial weights for deform bones; disabled by default.
- Saves a `.blend` file and a sibling `.rig-report.json` report.

Constraints in rig specifications are currently retained by validation but are not yet instantiated in Blender. This builder does not create meshes, infer anatomy from images, infer semantic skin regions, build facial controls, or author animation actions. Blender must be installed separately. The Python runner validates the rig specification before launching Blender.

## Next validation work

A generated armature should only be treated as a rig hierarchy artifact. Actor acceptance still requires meaningful skin weights, joint deformation probes, facial/viseme tests, action coverage, and export round-trip checks.
