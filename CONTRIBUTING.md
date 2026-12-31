# Contributing

1. Keep engine integrations behind provider interfaces.
2. Record license and provenance for every model, checkpoint, texture, and sample asset.
3. Keep ordinary tests independent of paid APIs and GPU hardware.
4. Mark hardware-intensive tests separately; ordinary CI must not require a GPU.
5. Validate stage outputs, not only process exit codes.
6. Preserve character IDs and approved identity constraints.
7. Add tests for new anatomy profiles and export features.
