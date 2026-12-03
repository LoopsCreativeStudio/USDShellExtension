# Features

Supported formats: `.usd` `.usda` `.usdc` `.usdz`

## Explorer Integration

| Feature | Description |
|---------|-------------|
| Thumbnails | Auto-generated 3D thumbnails rendered via Hydra (Storm), square 256×256 px, by warm render workers (tens of milliseconds per thumbnail); front-facing view, elevated view for flat scenes; auto-framed on the geometry (lights excluded) when no camera is authored in the stage; cached by Windows |
| Preview pane | Live Hydra viewport in the Explorer preview pane, with prim path bar and animation timeline |
| Windows Search | USD metadata (frame range, frame rate, format, custom layer data, documentation) indexed and searchable |
| File type icons | Custom icons and friendly type names for each USD format |

## Context Menu

Right-clicking any USD file shows a **USD Tools** submenu. The commands below are available depending on the file format and selection count.

---

### View

Opens the file in [usdview](https://openusd.org/release/toolset.html#usdview), the interactive USD scene viewer with a full Hydra renderer, scenegraph browser, and attribute inspector.

<!-- image -->

---

### Edit

Exports the file as a temporary `.usda` (ASCII) copy, opens it in the configured text editor, and re-imports any changes back into the original file on save. Works transparently on binary formats (`.usdc`, `.usdz`).

<!-- image -->

---

### Crate

Converts a `.usd` or `.usda` file to [USDC binary (Crate)](https://openusd.org/release/glossary.html#crate-file-format) format. The Crate format is significantly smaller and faster to load than ASCII.

<!-- image -->

---

### Uncrate

Converts a `.usdc` binary file back to [USDA ASCII](https://openusd.org/release/glossary.html#usda) text. Useful for inspection, version control diffs, or editing in a text editor.

<!-- image -->

---

### Flatten

[Flattens](https://openusd.org/release/glossary.html#flatten) the full USD composition into a single layer. All sublayer, reference, and payload opinions are baked into one file; the original is overwritten in place.

<!-- image -->

---

### Update Crate Version

**Convert to... > Update Crate Version** upgrades the binary (crate) layers of the stage, payloads and references included, that use a crate version older than 0.8.0. OpenUSD 26 deprecates these versions and future releases will not read them. The console lists the files found and asks for confirmation before anything is written; [usdupdatecrate](https://openusd.org/release/toolset.html) then rewrites each file in place, atomically, and leaves it untouched on failure. Layers inside a `.usdz` package are not updated.

The console tools (Validate, Fix Schemas, Layer Stack, Stage Statistics, Stitch Layers, Diff) no longer print one warning per deprecated crate file: they end with a single note giving how many layers use the deprecated format.

<!-- image -->

---

### Package as USDZ / Package as ARKit USDZ

Packs the USD file and all its dependencies into a self-contained [USDZ](https://openusd.org/release/spec_usdz.html) archive. The ARKit variant additionally validates and normalizes the output for [Apple ARKit compatibility](https://openusd.org/release/spec_usdz.html).

<!-- image -->

---

### Unpackage

Extracts the contents of a `.usdz` archive to a folder with the same name next to the original file (e.g. `scene.usdz` to `scene/`). All constituent files are written to disk with their subdirectory structure preserved.

<!-- image -->

---

### Stitch Layers

Select 2 or more USD files, then choose **Stitch Layers** to merge their time samples using [usdstitch](https://openusd.org/release/toolset.html#usdstitch). The result is written to `<first_file>_stitched.usd` in the same folder. Useful for combining per-frame or per-chunk exports into a single animated layer.

<!-- image -->

---

### Validate

Runs [usdchecker](https://openusd.org/release/toolset.html#usdchecker) on the file and displays the compliance report in a console window. Checks for schema violations, missing references, and ARKit compatibility issues.

<!-- image -->

---

### Fix Schemas

Runs [usdfixbrokenpixarschemas](https://openusd.org/release/toolset.html#usdfixbrokenpixarschemas) to automatically repair outdated or malformed Pixar schema entries. Useful after upgrading between USD versions.

<!-- image -->

---

### Layer Stack

Displays the [layer stack](https://openusd.org/release/glossary.html#layerstack) of the stage: all layers contributing to the composition, ordered by strength. Also lists all referenced and payload layers.

<!-- image -->

---

### Refresh Thumbnail

Forces Windows to regenerate the cached thumbnail for the file by re-running `usdrecord`.

<!-- image -->

---

### Stage Statistics

Computes and displays USD stage statistics (prim count, mesh count, instance count, memory usage, and more) based on `UsdUtils.ComputeUsdStageStats`.

<!-- image -->

---

### Convert to USD Gaussian Splat

Right-click a 3D Gaussian splat file (`.ply` or `.spz`), then **USD Tools > Convert to USD Gaussian Splat**. The splats are written as a `UsdVol.ParticleField3DGaussianSplat` prim to `<name>.usdc` next to the original file, with the same attributes as the converters shipped with OpenUSD (`hdParticleField` example). A PLY of 2 million splats converts in about 8 seconds.

- PLY: the uncompressed 3DGS layout (Postshot, nerfstudio, INRIA...). Since 3DGS PLY files are Y down, the prim gets a 180 degree `rotateX` so the scene is upright. A mesh or point cloud PLY, or a compressed SuperSplat / PlayCanvas PLY, is rejected with a message.
- SPZ: Niantic compressed splats, already Y up.

The reverse is in **Convert to... > PLY (Gaussian Splat)** on USD files: every `ParticleField3DGaussianSplat` prim of the stage is exported as an uncompressed 3DGS PLY next to the file (`<name>.ply`, or `<name>_<prim>.ply` when the stage holds several). An existing file is never overwritten: the export takes the next free name (`<name>_1.ply`...). The prim transform (rotation, uniform scale, translation) and the stage up axis are applied, so the PLY comes out in the 3DGS Y down convention; a PLY converted to USD and exported back gives the original values. Non-uniform scales are rejected, and the view-dependent colour (SH degree 1 and above) is not rotated when the transform turns the splats.

A file of Gaussian splats only opens with the **hdParticleField** renderer in the preview pane, the thumbnail and usdview, whatever the configured renderer: hdParticleField draws nothing but splats, and the other renderers draw no splat. A scene that mixes splats and other geometry keeps the configured renderer (Storm by default), so its meshes stay visible but its splats do not show. The renderer can still be changed from the Hydra Renderer submenu of the preview pane or the usdview Renderer menu.

<!-- image -->

---

### USD Shell Logs

Opens the Windows Event Viewer filtered to the **USD Shell Extension** source, where all errors and diagnostics from the extension are recorded.

<!-- image -->
