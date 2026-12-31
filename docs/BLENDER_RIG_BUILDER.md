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

The imported mesh is parented to the new armature and receives an Armature modifier. You can alternatively pass `--input-blend scene.blend` to open an existing Blender scene. The two source options are mutually exclusive. If a source contains multiple meshes, either pass `--mesh-name` for one exact object or provide `--mesh-config` to assign policies to multiple objects. The builder refuses to guess mesh roles. By default, vertex groups and skin weights are not generated. To opt into a spatial starting point:

```bash
character-factory blender-build-rig rig.json --input-glb build/reconstructed-character.glb --generate-weights --max-influences 4 --falloff-power 2.0 --output build/actor.blend
```

The opt-in method measures each mesh vertex against deform-bone line segments in armature-local coordinates, selects the nearest bones, and normalizes inverse-distance weights. Use `--allowed-bones head,jaw` to restrict influences to a known anatomical region. This is useful when rigging a separately named part or mesh that should only follow a subset of the skeleton. The report records weighted/unweighted vertex counts, influence counts and the algorithm. `--max-distance` can leave vertices outside a chosen rig-local radius unweighted. Existing vertex groups are removed when regeneration is requested so stale assignments are not silently mixed with the new rig.

The allowlist must name existing deform bones. Unknown names, non-deform bones and empty allowlists fail before existing vertex groups are removed. The report records the allowlist used.

Optional topology-aware smoothing can reduce abrupt weight changes between adjacent vertices:

```bash
character-factory blender-build-rig rig.json --input-glb build/reconstructed-character.glb \\
  --generate-weights --smooth-iterations 3 --smooth-factor 0.35 \\
  --output build/actor.blend
```

Smoothing blends each vertex's weights with the mean weights of its mesh-edge neighbours, then prunes and renormalizes to the configured influence limit. It is disabled by default. Use a conservative factor and a small number of passes: smoothing can blur genuine joint or anatomical boundaries, so it is a regularizer rather than anatomy inference. The report records the smoothing settings.

**This is still a spatial heuristic, not automatic anatomy-aware skinning.** It has no knowledge of surface regions, joints, muscle volumes, separate armour/eye/teeth meshes, or intended deformation. It can assign a vertex to a geometrically nearby but anatomically wrong bone. Use it only as an initial weight proposal; inspect and correct weights in Blender and run representative deformation probes. Do not label the result production-ready solely because all vertices have normalized weights.

## Multiple mesh parts

Use a JSON manifest when a reconstructed actor contains separate body, eye, tooth, armour or accessory meshes. Each imported object must be named exactly as it appears in Blender. A part uses one of two policies:

- `weighted`: parent to the armature and add an Armature modifier. Optional `allowed_bones` limits the set of bones that may influence this part.
- `rigid`: attach the whole object to one existing deform bone, suitable for rigid eyes, armour plates or accessories that should not bend.

Example:

```bash
character-factory blender-build-rig examples/rigs/quadruped-basic.json \
  --input-glb build/reconstructed-character.glb \
  --mesh-config examples/mesh-parts-example.json \
  --generate-weights \
  --output build/fox-actor.blend
```

The example manifest is illustrative: replace its object names with exact imported object names and ensure each referenced bone exists in the selected rig. The runner validates manifest structure and the Blender script validates imported mesh names and bone references. Every listed mesh is processed; unlisted meshes are left untouched. The report records each processed part and its policy.

Rigid attachment does not create a deformation weight map. Weighted parts with weight generation disabled receive an Armature modifier but no newly generated vertex groups. If weight generation is enabled, the existing vertex groups on each weighted part are replaced by the selected heuristic weights.

This is **explicit part assignment**, not automatic mesh classification. CharacterFactory does not yet recognize an eye, tooth, armour plate or limb from geometry on its own.

## Current scope

- Creates an armature and one edit bone per validated bone definition.
- Applies each bone's head, tail, deform flag and parent relationship.
- Keeps parent-child bones unconnected unless a future explicit connection field is introduced.
- Can attach one mesh by exact name or process multiple explicitly declared mesh parts from a manifest.\n- Supports weighted deformable parts and rigid bone-parented parts.
- Can optionally generate nearest-segment spatial weights for deform bones; disabled by default.
- Supports explicit deform-bone allowlists to constrain a mesh part to a declared rig region.
- Saves a `.blend` file and a sibling `.rig-report.json` report.

Constraints in rig specifications are currently retained by validation but are not yet instantiated in Blender. This builder does not create meshes, infer anatomy from images, infer semantic skin regions, build facial controls, or author animation actions. Blender must be installed separately. The Python runner validates the rig specification before launching Blender.

## Next validation work

A generated armature should only be treated as a rig hierarchy artifact. Actor acceptance still requires meaningful skin weights, joint deformation probes, facial/viseme tests, action coverage, and export round-trip checks.\n\n## Headless Blender runtime smoke test

Run a synthetic integration fixture against an installed Blender executable:

```bash
character-factory blender-smoke-test --blender blender --report build/blender-rig-smoke-test.json
```

The fixture creates a tiny weighted body mesh and a rigid eye mesh, builds the armature using the same Blender builder code as the production command, assigns the spatial test weights, poses the head bone, and measures whether the body vertices and rigid eye move. The JSON report records the Blender version, individual checks and measured displacements. A non-zero exit code or missing/failed check makes the command fail.

This is a Blender runtime integration test, not a production actor-quality certificate. It uses deliberately simple synthetic geometry and three deform bones. It tests lower- and upper-bone influence/deformation and a GLB export/re-import round trip for the armature, skinned mesh, bone names and vertex groups. It does not test realistic anatomy, joint volume preservation, facial controls, animation libraries, morph targets, materials, or lossless preservation of every Blender feature. The ordinary Python unit-test job validates the launcher and report gate. A separate GitHub Actions job installs Blender, executes this fixture, and uploads the runtime JSON report.
