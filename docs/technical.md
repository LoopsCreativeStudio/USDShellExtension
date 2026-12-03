# Technical Guide

## Architecture

The core constraint: **Python must never run inside the Windows Explorer process.** A Python crash would take down Explorer and the entire desktop. All Python-dependent features are delegated to isolated COM Local Server executables via out-of-process COM calls.

### Process model

```
Windows Explorer (explorer.exe)
└── UsdShellExtension.dll  [in-process]
    ├── IPropertyStore      → reads USD metadata via C++ SDK directly (fast, no Python)
    ├── IPreviewHandler     → delegates to UsdPreviewLocalServer.exe via COM
    └── IThumbnailProvider  → delegates to UsdPythonToolsLocalServer.exe via COM

UsdPreviewLocalServer.exe   [COM Local Server, separate process]
└── Hosts Python, runs UsdPreviewHandlerPython.py (usdStageView)

UsdPythonToolsLocalServer.exe  [COM Local Server, one shared process, MTA]
├── Thumbnails: pool of up to 3 warm python.exe workers (UsdThumbnailWorker.py)
└── Python subprocesses: usdview, usdchecker (Validate), usdfixbrokenpixarschemas
    (Fix Schemas), layer stack report, UsdUtils.ComputeUsdStageStats (Stage
    Statistics), UsdUtils.StitchLayers (Stitch Layers)

UsdSdkToolsLocalServer.exe  [COM Local Server, separate process]
└── Hosts C++ USD tools: format conversion (USD/USDA/USDC/USDZ), Unpackage
    (USDZ archive extraction via SdfZipFile)
```

If a COM server crashes, Explorer is unaffected.

### Projects

| Project | Type | Description |
|---------|------|-------------|
| `UsdShellExtension` | DLL | Core shell extension, loaded into Explorer |
| `UsdPreviewLocalServer` | EXE | COM server hosting the usdStageView preview |
| `UsdPreviewHandlerPython` | `.pyd` | Python C extension bridging C++ and the preview script |
| `UsdPythonToolsLocalServer` | EXE | COM server for thumbnails (usdrecord) and usdview |
| `UsdSdkToolsLocalServer` | EXE | COM server for USD format conversions |
| `EventViewerMessages` | Static lib | Shared Windows Event Log message table |

### Key files

| File | Role |
|------|------|
| `UsdShellExtension/ShellPreviewHandlerImpl.cpp` | IPreviewHandler, spawns UsdPreviewLocalServer |
| `UsdShellExtension/ShellThumbnailProviderImpl.cpp` | IThumbnailProvider, calls UsdPythonToolsLocalServer |
| `UsdShellExtension/ShellPropertyStoreImpl.cpp` | IPropertyStore, reads USD metadata in-process |
| `UsdShellExtension/ExplorerCommands.cpp` | IExplorerCommand classes for the Windows 11 context menu |
| `UsdShellExtension/ShellExecute.cpp` | rundll32 entry points (legacy context menu, pre-Windows 11) |
| `UsdShellExtension/ShellExtModule.rgs` | ATL registry script, file associations and shell verbs |
| `UsdShellExtension/Module.cpp` | DllRegisterServer / DllUnregisterServer / DllInstall |
| `UsdPythonToolsServer/UsdPythonToolsImpl.cpp` | Python tool dispatch: thumbnails, usdview, Validate, Fix, Layer Stack, Stage Stats, Stitch |
| `shared/environment.h` | INI config loading, PATH/PYTHONPATH helpers |
| `shared/PythonUtil.h` | Python embedding helpers |

## Differences from Activision/USDShellExtension

This project is a complete rewrite inspired by [Activision/USDShellExtension](https://github.com/Activision/USDShellExtension). The table below summarizes what changed and why.

| Aspect | Activision | This repo |
|--------|-----------|-----------|
| USD SDK for Explorer DLL | Bare-bones monolithic build, compiled from source, with `--no-python --no-imaging` | OpenUSD 26.11 full shared build (`build-openusd.ps1`), isolated via Windows Activation Context |
| USD SDK for Python tools | Full shared build, compiled from source | Same OpenUSD 26.11 build |
| How "no Python in Explorer" is enforced | Python excluded at the SDK level: the DLL's USD build has no Python support at all | Python excluded at the process level: all Python work goes to COM Local Server EXEs; the DLL itself never calls into Python |
| Boost | Separate build, matched to MSVC and Python version | None: OpenUSD ships its own `pxr_boost::python` (`usd_boost.lib` / `usd_boost.dll`) |
| Python version | 2.7, 3.6, 3.7 | 3.14 (NuGet `python` package, bundled in the SDK folder) |
| USD library naming | Bare names: `tf.lib`, `sdf.lib` | `usd_`-prefixed: `usd_tf.lib`, `usd_sdf.lib` (OpenUSD default prefix) |
| Build USD from source | Required, two builds, manual | One build, scripted (`build-openusd.ps1`) |
| Build process | Manual Visual Studio setup, two USD builds | `build.ps1` one-command build |
| Visual Studio version | 2017+ | 2026 Community (v145) |

### Why the Activision approach required two USD builds

The Activision repo kept Python entirely out of the Explorer process by using a USD build that had no Python support compiled in. This required maintaining two separate USD SDK builds: one stripped down for the DLL (no Python, no imaging), and one full build for the Python tools. Each build had to be compiled from source with matching Boost and Python versions, which is a significant infrastructure cost.

### How this repo achieves the same safety guarantee

This repo relies on COM Local Servers instead of SDK isolation. The DLL loaded into Explorer delegates every Python-dependent operation (preview, thumbnails, format conversion) to a separate EXE via out-of-process COM. If a COM server crashes, Explorer is unaffected. The DLL itself only uses the C++ USD SDK directly for fast, synchronous operations such as reading metadata via `IPropertyStore`.

A single OpenUSD build covers both the DLL's C++ USD usage and the Python tools, which removes the need to maintain multiple SDK configurations.

### Trade-offs

The Activision approach is stricter: even a bug in the USD C++ code inside the Explorer DLL cannot accidentally invoke Python because Python is absent from the SDK. This repo's approach is safe in practice (Python is never called from the DLL), but requires discipline to maintain that invariant as the codebase evolves.

Building OpenUSD from source costs a scripted build of one to two hours per OpenUSD or Python version, in exchange for following upstream releases. See [Why OpenUSD is built from source](#why-openusd-is-built-from-source) for the full rationale.

## Build system

**Toolchain**: Visual Studio 2026, v145, x64 only.

### Linters

| Tool | Scope | Config file |
|------|-------|-------------|
| Ruff | Python files in `UsdPreviewHandlerServer/` and `UsdPythonToolsServer/` | default rules |
| PSScriptAnalyzer | `*.ps1` files (`build.ps1`, `install.ps1`, `uninstaller.ps1`) | `PSScriptAnalyzerSettings.psd1` |

Both linters run in CI (`.github/workflows/ci.yaml`) and can be run locally with the same configuration:

```powershell
# Python
pip install ruff
ruff check UsdPreviewHandlerServer/ UsdPythonToolsServer/

# PowerShell
$files = Get-ChildItem -Filter "*.ps1" -Recurse
$files | ForEach-Object { Invoke-ScriptAnalyzer -Path $_.FullName -Settings .\PSScriptAnalyzerSettings.psd1 -Severity Warning,Error }
```

`PSScriptAnalyzerSettings.psd1` excludes the `PSAvoidUsingWriteHost` rule. The three scripts are interactive (build, install, uninstall) and rely on `Write-Host -ForegroundColor` for colored terminal output. All scripts declare `#Requires -Version 5.1`, which makes `Write-Host` fully suppressable and redirectable, so the rule does not apply.

### Property sheets

| File | Purpose |
|------|---------|
| `usd-shared.props` | OpenUSD 26.11 SDK include/lib paths, `usd_`-prefixed lib names |
| `boost.props` | `usd_boost.lib` / `usd_boost.dll` from the OpenUSD SDK; SDK headers treated as external (no warnings) |
| `python.props` | Python 3.14 bundled in the SDK (`python\` subfolder) |
| `version.props` | Version numbers and product/company strings for all RC files |

### Build output

```
bin\v145\3.14\Release\
├── UsdShellExtension.dll
├── UsdPreviewLocalServer.exe
├── UsdPreviewHandlerPython.pyd (.UsdPreviewHandler Python module)
├── UsdPythonToolsLocalServer.exe
├── UsdSdkToolsLocalServer.exe
├── usd_*.dll              (USD runtime DLLs)
├── python314.dll, python3.dll
├── tbb12.dll, tbbmalloc.dll, tbbmalloc_proxy.dll
├── usd\                   (USD plugin manifests)
├── register.bat / unregister.bat
└── UsdShellExtension.ini
```

## Packaging and releasing

`build.ps1` covers the full developer workflow from compilation to GitHub release. All switches can be combined; `-Release` implies `-Installer` automatically.

### Switch summary

| Switch | Prerequisite | Output |
|--------|-------------|--------|
| _(none)_ | MSBuild, OpenUSD SDK (`build-openusd.ps1`) | `bin\v145\3.14\Release\` binaries |
| `-Installer` | NSIS installed, `LICENSE.txt` in repo root | `UsdShellExtension-vX.Y-uZ-pW-setup.exe` in `bin\v145\3.14\Release\` |
| `-Release` | `gh` CLI authenticated, `version.txt` non-empty | GitHub release created with the installer as asset |

### `-Installer`: building the NSIS setup exe

```powershell
.\build.ps1 -Installer
```

Prerequisites:

- NSIS installed — [nsis.sourceforge.io](https://nsis.sourceforge.io). The script checks `C:\Program Files\NSIS\` then `C:\Program Files (x86)\NSIS\` automatically.
- `LICENSE.txt` present in the repo root

After the normal build completes, this step:

1. Locates `makensis.exe` in `C:\Program Files\NSIS\` or `C:\Program Files (x86)\NSIS\`.
2. Stages `LICENSE.txt` from the repo root into the build output directory.
3. Runs MSBuild on the `UsdShellExtensionInstaller` project, which invokes `makensis.exe` on `UsdShellExtensionInstaller\UsdShellExtensionInstaller.nsi`.
4. Reports the path of the produced installer.

The installer filename follows the pattern `UsdShellExtension-vVERSION-uUSD-pPYTHON-setup.exe` (e.g. `UsdShellExtension-v1.2.0-u26.11-p3.14-setup.exe`). The version is read from `version.props`.

The NSIS script bundles the entire `bin\v145\3.14\Release\` directory, including USD DLLs, Python, pip-packages, and the INI configuration file, so the target machine needs no USD SDK. The INI paths always point to the install directory; the configuration page only shows the INI files for the renderer and editor settings.

Every build (with or without `-Installer`) mirrors the SDK `PACKAGE-LICENSES\` folder into `licenses\` (`Copy-ThirdPartyLicense`): the open source licenses of the bundled components require shipping their texts. `build-openusd.ps1` fills `PACKAGE-LICENSES\` from the OpenUSD sources, every dependency source folder, the libraries the dependencies fetch themselves (Imath, libdeflate, yaml-cpp, expat, pystring, minizip-ng) and the Python runtime (`Copy-OpenUsdLicense`). Texts the SDK does not provide are kept in `third_party\licenses\` and added to the same folder: LGPL v3 and GPL v3 for PySide6 and Qt, and the PyOpenGL BSD license, whose wheel ships no license file (`pip-packages\`). `NOTICE.txt` lists each component with its license file and, for Qt and PySide6, where to get the corresponding source code.

### `-Release`: publishing to GitHub

```powershell
.\build.ps1 -Release
```

This implies `-Installer`. After the installer exe is produced, this step:

1. Reads the version from `version.txt` in the repo root and constructs the tag `v<version>` (e.g. `version.txt` containing `1.2.0` produces tag `v1.2.0`).
2. Checks that `gh` CLI is installed and authenticated (`gh auth login` must have been run).
3. Attaches the installer `.exe` and its `.exe.sha256` (written by `-Installer`, sha256sum format) to the release `v<version>`. release-please normally creates that release when its pull request is merged, so the files are added with `gh release upload`; when the release does not exist yet, `gh release create ... --generate-notes` creates it. An asset already published is never replaced: a published installer may already be validated by its SHA256, so a new build needs a new version.

The setup is not code-signed. The `.sha256` file lets anyone check a download (see *Verifying a download* in the runbook).

Prerequisites:

- `gh` CLI installed: [cli.github.com](https://cli.github.com/)
- Authenticated: `gh auth login`
- `version.txt` present and non-empty in the repo root

### Transcript logs

Both `build.ps1` and `install.ps1` write a full transcript of their console output.

| Script | Default log |
|--------|-------------|
| `build.ps1` | `build.log` in the repo root |
| `install.ps1` | `install.log` in the repo root |

The log path can be overridden with `-LogFile`:

```powershell
.\build.ps1 -Release -LogFile "D:\logs\build-1.2.0.log"
```

The log is overwritten on each run. On error, PowerShell closes the transcript automatically so the log always contains the full output up to the failure.

## Distribution

### Installation layout

`install.ps1` copies the build output to `C:\Program Files\UsdShellExtension\` and also places `uninstaller.ps1` alongside the binaries:

```
C:\Program Files\UsdShellExtension\
├── UsdShellExtension.dll
├── UsdPreviewLocalServer.exe
├── UsdPythonToolsLocalServer.exe
├── UsdSdkToolsLocalServer.exe
├── register.bat / unregister.bat
├── uninstaller.ps1          ← standalone uninstaller
├── UsdShellExtension.ini
├── LICENSE.txt / NOTICE.txt ← project license, third-party notices
├── usd_*.dll
├── licenses\                ← full license texts of the bundled components
├── lib\python\              ← pxr Python bindings
├── pip-packages\            ← PySide6, PyOpenGL
├── python\
├── usd\
└── plugin\
```

`uninstaller.ps1` can be run directly from the install directory (it auto-elevates if needed). It stops all COM servers and Explorer, unregisters COM, clears the icon and thumbnail caches, removes the install directory, then restarts Explorer.

## Key implementation details

### usdview launched as subprocess (not embedded Python)

`UsdPythonToolsImpl::View()` uses `CreateProcess` rather than `PyRun_String`. Running usdview via embedded Python inside the COM server (on a COM thread without its own message loop) causes Qt/PySide6 to fail initializing the WGL OpenGL context, resulting in a black viewport. A subprocess inherits the environment (PATH, PYTHONPATH, PYTHONHOME) and gets a fresh Qt context.

### Tools server lifetime and scripts

`UsdPythonToolsLocalServer.exe` is registered with `REGCLS_MULTIPLEUSE` and runs free threaded (MTA): one server process serves every client, and calls from several clients run in parallel on RPC threads. It used to be `REGCLS_SINGLEUSE` (one process per object) to isolate Python run inside the server; the server no longer runs Python itself, every tool runs in a subprocess.

ATL quits as soon as the last object is released, and COM suspends the class factory when the server-process count reaches 0. To keep the thumbnail workers warm while the user browses folders, the server holds one server-process reference of its own; an idle monitor releases it, and the server exits, 2 minutes after the last client left (`kServerIdleTimeoutMs` in `Module.h`).

Embedded scripts (PYTHON resources) are extracted once per server process into `%TEMP%\UsdShellExtension\<pid>_<guid>\` (`CScriptDirectory` in `shared/ProcessUtil`). A script is written once and only read afterwards, so parallel tools never rewrite a script another `python.exe` is reading. The folder is deleted when the server exits; folders left by a server that crashed are removed when the next one starts.

### Thumbnail rendering (worker pool)

Starting `python.exe`, loading USD, Qt and an OpenGL context takes about 0.9 s, while the render itself takes 30 to 170 ms. Thumbnails therefore run on a pool of warm workers (`CThumbnailWorkerPool` in `shared/ThumbnailWorkerPool`):

- Up to 3 `python.exe` workers run `UsdThumbnailWorker.py`, which loads everything once and then renders one request per JSON line read on stdin, answering one JSON line on stdout (ASCII only, so the console code page never matters). USD warnings go to `NUL`.
- Each render has a 30 s timeout; the first render of a new worker gets 90 s more (cold start right after an install can take tens of seconds). A worker that times out, dies or answers garbage is killed and replaced.
- A worker is recycled after 50 renders and stopped after 2 minutes without work. Every worker belongs to a job object that kills it if the server dies, so no `python.exe` is ever left behind.
- If no worker can be started, `Record` falls back to one `python.exe` per thumbnail running `UsdThumbnail.py` (logged once in the Event Viewer).

Measured on an RTX 3080: a burst of 12 thumbnails from 6 parallel callers takes about 0.55 s with warm workers, against about 5 s with one `python.exe` per thumbnail.

Each render (`render_thumbnail()` in `UsdThumbnail.py`) proceeds in four steps:

1. **PXR_PLUGINPATH_NAME narrowing.** The COM parent sets `PXR_PLUGINPATH_NAME` to the install directory, which includes the `UsdShellExtension.dll` ArResolver plugin. Loading that DLL in the subprocess corrupts `UsdImagingGL.Engine`. Before any pxr import, the script redirects `PXR_PLUGINPATH_NAME` to the SDK's `plugin/usd/` directory (derived from the first `lib/python` entry in `PYTHONPATH`). This keeps HdStorm and MaterialX available without loading `UsdShellExtension.dll`.

2. **Offscreen OpenGL context.** A `QOffscreenSurface` + `QOpenGLContext` + 1×1 `QOpenGLFramebufferObject` is created before importing `UsdImagingGL`. This gives HdStorm a valid GL context without opening any window.

3. **Camera selection.** If the stage has an authored camera, `_find_stage_camera()` returns it (primary camera name first, then any `UsdGeom.Camera`). Otherwise `_make_framing_camera()` writes a square (1:1, 36×36 mm aperture, 45° FOV) perspective camera to the session layer. It frames the geometry only: UsdLux lights are excluded from the bounding box, at the cost of a single cached root bound. The camera is front-facing (−Y for Z-up scenes, +Z for Y-up scenes), except for flat scenes (height below 20% of the width), which get an elevated three-quarter view (45° above, 30° around) framed on the bounding sphere. It is oriented with the GLM-style `Cross(forward, up)` formula to avoid horizontal mirroring.

4. **Render.** A new `UsdAppUtils.FrameRecorder` renders at `startTimeCode`, 256×256 px, sRGB colour correction, proxy purpose. A recorder is never reused across stages: reusing one renders wrong (grey or black) images.

Steps 1 and 2 happen once per worker; steps 3 and 4 once per thumbnail.

### Preview pane context menu

The right-click context menu in the preview pane rebuilds on every `contextMenuEvent` call (`buildContextMenu()` is called before `exec()`). This ensures `GetRendererPlugins()` is queried after the Hydra engine has initialized, keeping the Hydra Renderer submenu active.

### USD Activation Context

The USD DLLs and their dependencies are isolated via a Windows Activation Context (the `.manifest` file embedded in the DLL). This prevents version clashes if another Explorer extension loads a different copy of USD.

### ArResolver plugin

`ArResolverShellExtension` is registered as a USD ArResolver plugin. Its only job: override `fopen` to use `_SH_DENYNO` (shared read mode) instead of the MSVC default that denies concurrent reads. Required because multiple Explorer processes may read the same USD file simultaneously.

### Registry: file associations

`ShellExtModule.rgs` registers:
- ProgIDs `OpenUSD.USD`, `OpenUSD.USDA`, `OpenUSD.USDC`, `OpenUSD.USDZ` with shell verbs
- Extensions `.usd`, `.usda`, `.usdc`, `.usdz` with their default ProgID set, which makes the verbs appear in the Explorer context menu (not just `OpenWithProgids`)

### Why OpenUSD is built from source

Up to version 1.11 the extension bundled the NVIDIA OpenUSD 25.08 pre-built package. It is now built from the upstream sources by `build-openusd.ps1`:

- **Follow upstream releases**: a new OpenUSD release can ship without waiting for a pre-built package.
- **No external package**: the whole runtime comes from public sources (GitHub, NuGet, PyPI), and every license text is collected automatically.
- **Python under control**: the project chooses the Python runtime and PySide6 versions (`PYTHON_VERSION`, packages pinned in the script).

The cost is a build of one to two hours per OpenUSD or Python version. Each step of the script is skipped when its result is already on disk.

`build-openusd.ps1` assembles its install folder in the layout `build.ps1` expects (`python\`, `pip-packages\`, `PACKAGE-LICENSES\`), and `USD_SDK` in `.env` points to it. The product layout does not change: `build.ps1` copies the `pxr` package from `lib\site-packages` to `lib\python`.

Building from source also lets the project patch OpenUSD: `build-openusd.ps1` applies `patches\openusd\*.patch` to the clone before the build (see the README there). The only patch fixes `hdParticleField`, the sample delegate that draws Gaussian splats: frames stop as soon as the camera moves and are drawn off screen (the previous image stays on screen until the next one is complete, instead of gray bands; a slow scene first shows a low resolution image of each new view), the splats are sorted once per view and drawn in parallel, and the colors are blended in float and written in linear space, so that the sRGB encoding of the viewers (usdview, preview pane) no longer applies the gamma twice. `tools\bench_splat.py` measures the load, frame and navigation times of splat scenes against a reference run.

### Dependency notes

- **pxr_boost**: `usd_boost.lib` / `usd_boost.dll`. Use `#include <pxr/external/boost/python.hpp>` and `namespace pxr_boost::python`.
- **TBB**: oneTBB, `tbb12.dll` / `tbbmalloc.dll`, referenced by the manifests and post-build events.
- **USD libs**: all prefixed `usd_` (e.g. `usd_tf.lib`, `usd_sdf.lib`). `usd_usdUtils.dll` also loads `usd_gf`, `usd_sdr`, `usd_usdGeom` and `usd_usdShade`; they are listed in `UsdShellExtension-shared.manifest`.
- **Ptex**: `Ptex.dll` is installed in the SDK `lib\`; `build.ps1` copies every non-USD DLL of `lib\` with the runtime.
- **Python**: Python 3.14 from the NuGet `python` package in the SDK `python\`; PySide6, PyOpenGL, Jinja2 and MarkupSafe in `pip-packages\`.
- **Validation**: `UsdUtils.ComplianceChecker` was removed in OpenUSD 26.08; `UsdValidate.py` uses the `UsdValidation` framework with the usdchecker validators.

## Adding a new context menu verb

The extension exposes two parallel context menu paths. Use the one that matches your target:

### Modern (Windows 11) IExplorerCommand verb

Recommended for all new commands. These appear in the Windows 11 context menu under the **USD Tools** submenu.

1. Add a string resource `IDS_SHELL_MYVERB` and an icon resource `IDR_ICON_MYVERB` in `ShellExt.rc` and `resource.h`.
2. Implement a `CUsdCmdMyVerb` class derived from `CUsdCmdBase` in `ExplorerCommands.h` / `ExplorerCommands.cpp`. Override `GetTitle`, `GetIcon`, and `Invoke`. Override `GetState` to return `ECS_HIDDEN` if the command should be conditionally hidden (e.g. only on `.usdz` files, or only on multi-selection).
3. Register the class in `Module.cpp` (`ATL_REGMAP_ENTRY`) and in `ExplorerCommands.h` (`CLSID_STR_UsdCmdMyVerb`).
4. Add the command to `CUsdCmdUsdTools::DoEnumSubCommands` in the appropriate group.
5. If the command calls a COM server, add the method to the relevant `.idl` and implement it in the corresponding `*Impl.cpp`.
6. Rebuild and reinstall.

### Legacy (pre-Windows 11) shell verb

Used for the classic context menu on older Windows versions. These are registered via `ShellExtModule.rgs` and invoked through `rundll32`.

1. Add a string resource `IDS_SHELL_MYVERB` in `ShellExt.rc`.
2. Add the verb block in `ShellExtModule.rgs` under the relevant ProgID(s), pointing to the rundll32 entry point.
3. Add a `rundll32` entry point function in `ShellExecute.cpp`.
4. Rebuild and reinstall.
