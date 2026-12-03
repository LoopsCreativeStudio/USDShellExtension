# OpenUSD patches

`build-openusd.ps1` applies every `*.patch` of this folder to the OpenUSD clone (`src\<version>`), in name order, before `build_usd.py` (`Invoke-OpenUsdPatch` in `tools/UsdShellExtension.Build.psm1`). A patch already applied is skipped. A patch that no longer applies stops the build: update it for the new OpenUSD version, or remove it if upstream has the fix.

| Patch | Why |
|-------|-----|
| `0001-hdParticleField-faster-splat-drawing.patch` | The `hdParticleField` sample delegate, the only one that draws Gaussian splats in OpenUSD 26.11, draws on one core and cannot stop a frame when the camera moves. The patch stops frames early, sorts once per view and draws in parallel bands, with the same image. |

Measure a change with `tools/bench_splat.py` (load, frame and navigation times on real scenes, image compared with a reference run).
