# OpenUSD patches

`build-openusd.ps1` applies every `*.patch` of this folder to the OpenUSD clone (`src\<version>`), in name order, before `build_usd.py` (`Invoke-OpenUsdPatch` in `tools/UsdShellExtension.Build.psm1`). A patch already applied is skipped. A patch that no longer applies stops the build: update it for the new OpenUSD version, or remove it if upstream has the fix.

Each patch is checked on its own against the sources, so two patches must not change the same lines: extend the existing patch of a component instead of stacking a second one on it.

| Patch | Why |
|-------|-----|
| `0001-hdParticleField-splat-drawing.patch` | `hdParticleField` is the only render delegate that draws Gaussian splats in OpenUSD 26.11. The sample draws on one core, cannot stop a frame when the camera moves, shows half drawn frames over a gray background, and writes sRGB colors to an 8 bit buffer that viewers encode to sRGB a second time (washed out or banded colors). The patch stops frames early, sorts once per view, draws in parallel bands off screen (a frame replaces the image only once complete, after a low resolution preview on slow scenes), and writes linear colors blended in float. |

Measure a change with `tools/bench_splat.py` (load, frame and navigation times on real scenes, image compared with a reference run; `--color-correction sRGB` records the image as usdview shows it).
