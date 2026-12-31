# Roadmap

## Foundation — implemented
- [x] Character manifest validation and example package contract.
- [x] Provider-neutral stage contracts and output-file verification.
- [x] Anatomy family registry for biped, quadruped, avian, winged, serpentine, multi-limb, mechanical, and abstract actors.
- [x] Headless Blender scene validation/export bridge for authored scenes.
- [x] Core Python tests in GitHub Actions.

## Next: authored actor validation
- [ ] Add deformation probes that pose each configured joint and measure mesh movement.
- [ ] Validate action-library coverage, naming, and looping metadata.
- [ ] Validate facial expression controls and viseme shape-key ranges.
- [ ] Add export round-trip checks in Blender for GLB and FBX.

## Next: automated creation from both input modes
- [ ] Implement manifest source modes for text descriptions and one-or-more 2D reference images.
- [ ] Build the pipeline orchestrator so both input modes run automatically without manual intermediate stage selection.
- [ ] Integrate replaceable text-to-design and image-to-3D providers with license/provenance records.
- [ ] Build anatomy-specific Blender rig templates from validated rig specifications.
- [ ] Add mesh preparation, explicit skinning workflows, and deformation tests.
- [ ] Add facial rig generation and anatomy-aware speech mechanisms.
- [ ] Add audio-to-viseme timing adapters and playback validation.

## Production readiness
- [ ] Build reusable motion/interaction libraries and retargeting profiles.
- [ ] Add multi-character interaction and collision/space validation.
- [ ] Add visual continuity and identity-lock checks across revisions.
- [ ] Validate target-application compatibility and publish per-format capability reports.

A stage is not marked complete until its outputs exist and its declared validation tests pass. Structural validation alone is not proof of animation quality.
