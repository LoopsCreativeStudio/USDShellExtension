<h1 align="center">
  <br>
  <a href="https://github.com/LoopsCreativeStudio/USDShellExtension"><img src="docs/header.png" alt="loops-it" width="400"></a>
</h1>

<h4 align="center">Windows Explorer integration for  <a href="https://openusd.org/">Pixar USD</a> files - thumbnails, 3D preview, context menus, and metadata search.</h4>

<p align="center">
  <a href="https://github.com/LoopsCreativeStudio/USDShellExtension/releases/latest">
    <img src="https://img.shields.io/github/v/release/LoopsCreativeStudio/USDShellExtension" alt="Latest release">
  </a>
  <a href="https://github.com/LoopsCreativeStudio/USDShellExtension/releases">
    <img src="https://img.shields.io/github/downloads/LoopsCreativeStudio/USDShellExtension/total" alt="Downloads">
  </a>
  <a href="https://github.com/LoopsCreativeStudio/USDShellExtension/actions/workflows/ci.yaml">
    <img src="https://github.com/LoopsCreativeStudio/USDShellExtension/actions/workflows/ci.yaml/badge.svg?branch=main" alt="CI">
  </a>
  <a href="https://github.com/LoopsCreativeStudio/USDShellExtension/actions/workflows/release.yaml">
    <img src="https://github.com/LoopsCreativeStudio/USDShellExtension/actions/workflows/release.yaml/badge.svg?branch=main" alt="Release">
  </a>
  <a href="https://github.com/googleapis/release-please">
    <img src="https://img.shields.io/badge/release--please-conventional--commits-brightgreen?logo=github" alt="release-please">
  </a>
  <br>
  <a href="docs/runbook.md">
    <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011%20x64-0078D4" alt="Platform: Windows 10 | 11 x64">
  </a>
  <a href="https://github.com/PixarAnimationStudios/OpenUSD/releases/tag/v26.11.1">
    <img src="https://img.shields.io/badge/OpenUSD-26.11.1-blue" alt="OpenUSD 26.11.1">
  </a>
  <a href="https://www.python.org/downloads/release/python-31410/">
    <img src="https://img.shields.io/badge/Python-3.14.10-3776AB?logo=python&logoColor=white" alt="Python 3.14.10">
  </a>
  <a href="https://pypi.org/project/PySide6-Essentials/6.12.0/">
    <img src="https://img.shields.io/badge/PySide6-6.12.0-41CD52?logo=qt&logoColor=white" alt="PySide6 6.12.0">
  </a>
  <a href="LICENSE.txt">
    <img src="https://img.shields.io/github/license/LoopsCreativeStudio/USDShellExtension" alt="License">
  </a>
</p>


## Quick Install

No build required, and no separate USD or Python install: the installer bundles the USD and Python runtime.

Download `UsdShellExtension-v*-setup.exe` from the [latest release](https://github.com/LoopsCreativeStudio/USDShellExtension/releases/latest) and run it as Administrator.

That's it. Right-click any `.usd` / `.usda` / `.usdc` / `.usdz` file to get started.

> Building from source is only needed if you want to modify the code. See the [Quick Start](docs/quickstart.md) guide.

---

## Features

Supported formats: `.usd` `.usda` `.usdc` `.usdz`

| Feature | Description |
|---------|-------------|
| Thumbnails | Auto-generated 3D thumbnails via `usdrecord`, cached by Windows. Headlight is automatically disabled when the scene contains its own lights. |
| Preview pane | Live Hydra viewport with prim path bar, animation timeline, light controls (scene lights, camera light, dome light) and camera selection. |
| Context menu | View, Edit, Crate/Uncrate, Flatten, Package, Unpackage, Stitch, Diff, Validate, Fix, Layer Stack, Stage Statistics |
| Windows Search | USD metadata indexed and searchable (frame range, frame rate, format, custom layer data) |
| File type icons | Custom icons and friendly type names for each USD format |

See [Features](docs/features.md) for the full description of each command.

## Overview

### Context menu
![Context right clic](docs/img/feat_overview.gif)

### Windows preview pane
![Windows preview static](docs/img/feat_preview.gif)

### Timeline
![Windows preview animation](docs/img/feat_animation.gif)

### Gaussian Splat
![Convert a PLY Gaussian splat to USD](docs/img/feat_gsplat.gif)

### MaterialX
![MaterialX materials in thumbnails and preview](docs/img/feat_materialx.gif)

4 shading models: StandardSurface, OpenPbr, GltfPbr and DisneyPrincipled.


Demo scenes: [KitchenSet and UsdSkel](https://openusd.org/release/dl_downloads.html#assets) (Pixar, Apache 2.0).

Gaussian Splat: [Netflix Animation Studios ALab](https://dpel.aswf.io/alab/) Copyright 2025 Netflix, Inc. All rights reserved. (ASWF Digital Assets License v1.1).

MaterialX: [MaterialX example materials](https://github.com/AcademySoftwareFoundation/MaterialX) (ASWF, Apache 2.0), textures from ambientCG and environment from Poly Haven (CC0).

## Documentation

| Guide | Who it's for |
|-------|-------------|
| [Features](docs/features.md) | Full description of every feature and context menu command |
| [Quick Start](docs/quickstart.md) | First install, step by step |
| [Technical Guide](docs/technical.md) | Developers and contributors |
| [Runbook](docs/runbook.md) | IT / deployment / configuration |
| [Debug & FAQ](docs/debug.md) | Troubleshooting and known issues |

## Inspiration & Credit

This project is a complete rewrite, heavily inspired by [Activision/USDShellExtension](https://github.com/Activision/USDShellExtension).

The original Activision project laid the foundation for integrating USD into Windows Explorer. This version rethinks the architecture from the ground up: updated build toolchain (VS 2026, OpenUSD 26.11 built from source, Python 3.14), a process isolation model that keeps Python out of the Explorer process, modern Windows 11 context menu support via `IExplorerCommand`, and a streamlined install workflow.

The two main architectural differences from the Activision repo: the Activision version required two separate USD builds compiled from source (a bare-bones monolithic build with no Python for the Explorer DLL, and a full build for the Python tools), whereas this version uses a single OpenUSD build (`build-openusd.ps1`) for everything. The Activision version enforced the "no Python in Explorer" rule by excluding Python from the SDK used by the DLL; this version enforces the same rule structurally, by routing all Python work through isolated COM Local Server executables. See the [Technical Guide](docs/technical.md) for a full comparison.


## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request; it covers the workspace setup, branch and commit conventions, pull request process, and coding style.

- **Bug reports**: open an issue at [github.com/LoopsCreativeStudio/USDShellExtension/issues](https://github.com/LoopsCreativeStudio/USDShellExtension/issues).
- **Feature requests and ideas**: use [Discussions](https://github.com/LoopsCreativeStudio/USDShellExtension/discussions) to propose and discuss new functionality before opening a pull request.

By participating in this project, you agree to abide by the [Code of Conduct](CONTRIBUTING.md#code-of-conduct).

## License

The source code of this project is released under the MIT License - Copyright (C) 2025 Loops Creative Studio. See [LICENSE.txt](LICENSE.txt).

The setup `.exe` also bundles third-party open source components, each under its own license:

| Component | License |
|-----------|---------|
| OpenUSD 26.11.1 (built from source) | Tomorrow Open Source Technology License 1.0 (Apache 2.0 with a different trademark section) |
| Python 3.14.10 | PSF License |
| PySide6 / Qt 6.12.0 | LGPL v3 |
| oneTBB, MaterialX, OpenImageIO, OpenSubdiv | Apache 2.0 |
| OpenColorIO, OpenEXR, Imath, Alembic, Ptex, libtiff, libpng, libjpeg-turbo, zlib, ... | Permissive (BSD, MIT, zlib) |
| Microsoft Visual C++ runtime | Visual Studio redistributable code |

Their full license texts are installed in the `licenses\` folder of the install directory. [NOTICE.txt](NOTICE.txt) lists every component with its license file, along with the logo and demo asset attributions.
