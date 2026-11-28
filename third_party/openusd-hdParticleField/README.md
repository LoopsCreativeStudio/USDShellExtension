# OpenUSD Gaussian splat converters

Unmodified copies of the Gaussian splat converters shipped with the OpenUSD
`hdParticleField` example render delegate:

| File | Converts |
|------|----------|
| `py3dgsPlyToUsd.py` | 3DGS PLY (INRIA layout) to `UsdVol.ParticleField3DGaussianSplat` |
| `py3dgsSpzToUsd.py` | SPZ (Niantic compressed splats) to `UsdVol.ParticleField3DGaussianSplat` |

- Source: [OpenUSD](https://github.com/PixarAnimationStudios/OpenUSD) tag `v26.11.1`, folder `extras/imaging/examples/hdParticleField/`.
- License: Tomorrow Open Source Technology License 1.0, the same as OpenUSD (see `NOTICE.txt`).

`py3dgsSpzToUsd.py` is embedded in `UsdPythonToolsLocalServer.exe` and
imported by `UsdPythonToolsServer/UsdGaussianSplat.py`.

`py3dgsPlyToUsd.py` is not shipped: `UsdGaussianSplat.py` has its own
buffer-based PLY reader (2 million splats in about 8 s and 1.3 GB, instead
of 2 minutes and 14 GB), and the tests check that it writes the same
attributes as this reference converter.

Do not edit them: update them by copying the files again from the OpenUSD
tag used by `build-openusd.ps1`.
