# OpenUSD Gaussian splat converters

Unmodified copies of the Gaussian splat converters shipped with the OpenUSD
`hdParticleField` example render delegate:

| File | Converts |
|------|----------|
| `py3dgsPlyToUsd.py` | 3DGS PLY (INRIA layout) to `UsdVol.ParticleField3DGaussianSplat` |
| `py3dgsSpzToUsd.py` | SPZ (Niantic compressed splats) to `UsdVol.ParticleField3DGaussianSplat` |

- Source: [OpenUSD](https://github.com/PixarAnimationStudios/OpenUSD) tag `v26.11.1`, folder `extras/imaging/examples/hdParticleField/`.
- License: Tomorrow Open Source Technology License 1.0, the same as OpenUSD (see `NOTICE.txt`).

They are embedded in `UsdPythonToolsLocalServer.exe` and imported by
`UsdPythonToolsServer/UsdGaussianSplat.py`. Do not edit them: update them by
copying the files again from the OpenUSD tag used by `build-openusd.ps1`.
