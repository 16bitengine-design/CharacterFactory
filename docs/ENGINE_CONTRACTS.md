# Engine adapter contracts

Each production stage is implemented by a replaceable adapter. The shared Python contracts live in `character_factory.engines.contracts`.

An adapter declares its stage, name, and version, then accepts an `EngineContext` containing a stable character ID, manifest path, workspace, input assets, and settings. It returns a `StageResult` containing status, provider/version, output paths, warnings, and structured details.

A stage reporting `succeeded` must list real output files. `verify_result` rejects missing outputs. A stage can return `needs_review` when an automated process cannot establish visual or performance quality. It must return `failed` rather than silently substituting a different engine or claiming a successful result.

The anatomy registry is intentionally modular. Initial families include biped, quadruped, avian, winged, serpentine, multi-limb, mechanical, and abstract. Complex actors can combine rig modules in later implementations.

These contracts are implemented now; actual AI generation and Blender adapters are separate roadmap tasks and are not yet claimed as complete.
