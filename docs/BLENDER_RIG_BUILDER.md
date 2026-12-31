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

The optional mesh is parented to the new armature and receives an Armature modifier. **Vertex groups and skin weights are not generated.** The report explicitly records `skinning_generated: false`; an attached modifier is not evidence of deformation or a finished actor.

## Current scope

- Creates an armature and one edit bone per validated bone definition.
- Applies each bone's head, tail, deform flag and parent relationship.
- Keeps parent-child bones unconnected unless a future explicit connection field is introduced.
- Can attach an existing mesh by exact object name.
- Saves a `.blend` file and a sibling `.rig-report.json` report.

Constraints in rig specifications are currently retained by validation but are not yet instantiated in Blender. This builder does not create meshes, infer anatomy from images, generate weights, build facial controls, or author animation actions. Blender must be installed separately. The Python runner validates the rig specification before launching Blender.

## Next validation work

A generated armature should only be treated as a rig hierarchy artifact. Actor acceptance still requires meaningful skin weights, joint deformation probes, facial/viseme tests, action coverage, and export round-trip checks.
