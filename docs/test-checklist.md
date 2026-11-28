# Manual Test Checklist

Run this checklist after installing a new build (`.\install.ps1` or the setup `.exe`), before a release. Every row must pass. On failure, check the Event Viewer (**Windows Logs, Application**, source `USD Shell Extension`) and `docs/debug.md`.

## Test files

| Name | File | Source |
|------|------|--------|
| Kitchen | `Kitchen_set.usd` | [Pixar KitchenSet](https://openusd.org/release/dl_downloads.html#assets) |
| Kitchen instanced | `Kitchen_set_instanced.usd` | same archive |
| Animated | a UsdSkel sample | [Pixar UsdSkel examples](https://openusd.org/release/dl_downloads.html#assets) |
| ASCII | any `.usda` | Uncrate the Kitchen file |
| Binary | any `.usdc` | Crate the Kitchen file |
| Package | any `.usdz` | Package the Kitchen file |
| Splats | Postshot `.ply` and SuperSplat `.compressed.ply` | any 3DGS export (Postshot, SuperSplat, nerfstudio...) |

Work on a copy of the test files: Edit, Flatten and Fix write into the original.

## Explorer integration

| # | Feature | Steps | Expected |
|---|---------|-------|----------|
| 1 | File type icons | Open the test folder | Each format shows its own icon and friendly type name |
| 2 | Thumbnails | Set the view to Large icons | A 3D thumbnail appears for each file within a few seconds; no black or empty thumbnail |
| 3 | Refresh Thumbnail | USD Tools, Refresh Thumbnail | The thumbnail is rendered again |
| 4 | Preview pane | Alt+P, select Kitchen | Hydra viewport shows the scene; the prim path bar is filled |
| 5 | Preview, animation | Select the animated file | The timeline plays and scrubs |
| 6 | Preview, submenus | Right-click in the preview: Renderer, Light, Camera | Each entry switches without a crash or a white pane |
| 7 | Preview, file lock | While previewed, rename then delete a copy | Both succeed (shared read via ArResolver) |
| 8 | Details tab | File Properties, Details | Frame range, frame rate, format and layer data are shown |
| 9 | Windows Search | Search a custom layer data value in the indexed folder | The file is found |

## Context menu (USD Tools)

| # | Verb | File | Expected |
|---|------|------|----------|
| 10 | View | Kitchen | usdview opens the stage |
| 11 | Edit | `.usdc` | The ASCII copy opens in the configured editor; a saved change is written back to the `.usdc` |
| 12 | Convert to, USDC (Binary) | `.usda` | A `.usdc` is written next to it; the entry is greyed out on a `.usdc` |
| 13 | Convert to, USDA (ASCII) | `.usdc` | A `.usda` is written next to it; the entry is greyed out on a `.usda` |
| 14 | Convert to, Flatten | Kitchen copy | One layer, references and payloads baked in; the file still opens in usdview |
| 15 | Package as USDZ | Kitchen | A `.usdz` is written; it opens in usdview |
| 16 | Package as ARKit USDZ | Kitchen | A `.usdz` is written, or a clear ARKit compliance error |
| 17 | Unpackage | `.usdz` | A folder named after the file holds its contents |
| 18 | Stitch Layers | 2 or more files | `<first_file>_stitched.usd` is written |
| 19 | Diff | exactly 2 files | The differences are shown; the verb is absent for 1 or 3 files |
| 20 | Validate | Kitchen | Console report with the unified header; ends without a Python traceback |
| 21 | Fix Schemas | Kitchen copy | Console report; the file is fixed or reported as already valid |
| 22 | Layer Stack | Kitchen | Console lists the layers by strength, references and payloads |
| 23 | Stage Statistics | Kitchen | Console shows prim, mesh and instance counts |
| 24 | USD Shell Logs | any | Event Viewer opens filtered on `USD Shell Extension` |
| 25 | Help | any | The documentation opens |
| 25a | Convert to USD Gaussian Splat | uncompressed 3DGS `.ply` | `<name>.usdc` is written; upright in usdview with the hdParticleField renderer |
| 25b | Convert to USD Gaussian Splat | mesh `.ply`, SuperSplat compressed `.ply` | Console error that names the reason; no `.usdc` |
| 25c | Convert to, PLY (Gaussian Splat) | the `.usdc` from 25a | `<name>_1.ply` is written (the source PLY is kept) and opens in a splat viewer, upright |
| 25d | Convert to, PLY (Gaussian Splat) | Kitchen | Console error: no ParticleField3DGaussianSplat prim |
| 25e | Convert to, Update Crate Version | copy of the Kitchen folder | Lists the 0.7.0 files, asks y/N; `n` changes nothing; `y` prints `UPDATED ... 0.7.0 -> 0.8.0`; Validate then shows no crate note |
| 25f | Validate, Stage Statistics | original Kitchen | No per-file crate warning; one `Note: 76 layers use the deprecated crate format` line at the end |

## Menu per format

| # | Check | Expected |
|---|-------|----------|
| 26 | `.usdz` | No Edit, Convert to or Package entries; Unpackage is present |
| 27 | `.usd` / `.usda` / `.usdc` | No Unpackage entry |
| 28 | Windows 11 menu and "Show more options" menu | USD Tools appears in both |

## After the run

| # | Check | Expected |
|---|-------|----------|
| 29 | Event Viewer | No new error from `USD Shell Extension` |
| 30 | Task Manager, 2 min after the last action | `UsdPythonToolsLocalServer.exe` has exited |
