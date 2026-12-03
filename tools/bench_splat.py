# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
#
# Benchmark of the Gaussian splat display with the hdParticleField renderer.
#
# For each scene (.ply or .spz), the parent process:
# 1. converts it to USD with the current UsdGaussianSplat.py (child process),
# 2. measures it in another child process, off screen, at a fixed size:
#    - load: time to the first converged image (stage sync included),
#    - frame: mean time of a converged image over 8 orbit positions,
#    - navigation: 40 camera moves 50 ms apart, then the wait for the final
#      image; "lag" is the time beyond the 2 s of moves (0 = smooth),
#    - one reference image (orbit position 0), recorded by FrameRecorder,
# 3. writes <out>\<label>.json and the image <out>\<label>\<scene>.png,
#    compares the images with the --reference label, then prints a markdown
#    table of every label measured in <out>.
#
# Usage (any Python 3, the SDK Python runs the children):
#   python tools/bench_splat.py --label baseline scene.ply other.spz
#   python tools/bench_splat.py --label b1 --reference baseline --skip-convert ...
#   (add --color-correction sRGB to record the image as usdview shows it)

import argparse
import glob
import json
import math
import os
import subprocess
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SDK = r'D:\OpenUSD\install\v26.11.1-py314'
DEFAULT_OUT = os.path.join(REPO_ROOT, 'build', 'bench-splat')
WIDTH, HEIGHT = 1280, 720
ORBIT_POSITIONS = 8
NAVIGATION_MOVES = 40
NAVIGATION_INTERVAL = 0.05
CONVERGE_TIMEOUT = 600.0


# ---------------------------------------------------------------------------
# Parent process: environment, conversion, report
# ---------------------------------------------------------------------------

def sdk_environment(sdk):
    """Environment of a child process running the SDK Python with hdParticleField"""
    env = dict(os.environ)
    env['PATH'] = os.pathsep.join([os.path.join(sdk, 'bin'), os.path.join(sdk, 'lib'),
                                   os.path.join(sdk, 'python'), env.get('PATH', '')])
    env['PYTHONPATH'] = os.pathsep.join([
        os.path.join(sdk, 'lib', 'site-packages'), os.path.join(sdk, 'pip-packages'),
        os.path.join(REPO_ROOT, 'UsdPythonToolsServer'),
        os.path.join(REPO_ROOT, 'third_party', 'openusd-hdParticleField')])
    env['PXR_PLUGINPATH_NAME'] = os.path.join(sdk, 'share', 'usd', 'examples', 'plugin',
                                              'hdParticleField', 'resources')
    env.pop('PYTHONHOME', None)
    return env


def run_child(sdk, mode, *arguments):
    """Run this script in the SDK Python; return the JSON its last line prints"""
    command = [os.path.join(sdk, 'python', 'python.exe'), os.path.abspath(__file__), mode] + list(arguments)
    completed = subprocess.run(command, env=sdk_environment(sdk), capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError("%s failed:\n%s%s" % (mode, completed.stdout[-2000:], completed.stderr[-4000:]))
    return json.loads(completed.stdout.strip().splitlines()[-1])


def scene_name(path):
    return os.path.splitext(os.path.basename(path))[0]


def compare_images(sdk, image_path, reference_path):
    """Largest channel difference (0-255) between two images, None if missing"""
    if not os.path.isfile(reference_path) or not os.path.isfile(image_path):
        return None
    return run_child(sdk, '--child-compare', image_path, reference_path)['max_difference']


def print_report(out_dir):
    """Markdown table of every label measured in out_dir, one row per scene"""
    results = {}
    for result_path in sorted(glob.glob(os.path.join(out_dir, '*.json'))):
        with open(result_path, encoding='utf-8') as result_file:
            results[os.path.splitext(os.path.basename(result_path))[0]] = json.load(result_file)
    labels = list(results)
    scenes = []
    for label in labels:
        scenes += [scene for scene in results[label]['scenes'] if scene not in scenes]
    print()
    print("| Scene | Splats | " + " | ".join(
        "%s load / frame / lag (s), diff" % label for label in labels) + " |")
    print("|---|---:|" + "---:|" * len(labels))
    for scene in scenes:
        cells, splat_count = [], ''
        for label in labels:
            measure = results[label]['scenes'].get(scene)
            if not measure:
                cells.append('')
                continue
            splat_count = splat_count or '{:,}'.format(measure['splats'])
            difference = measure.get('image_difference')
            cells.append("%.2f / %.2f / %.2f, %s" % (
                measure['load'], measure['frame'], measure['lag'],
                '-' if difference is None else difference))
        print("| %s | %s | %s |" % (scene, splat_count, " | ".join(cells)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenes', nargs='+', help='.ply or .spz Gaussian splat files')
    parser.add_argument('--label', required=True, help='name of this run (baseline, b1...)')
    parser.add_argument('--reference', help='label whose images this run must match')
    parser.add_argument('--sdk', default=DEFAULT_SDK)
    parser.add_argument('--out', default=DEFAULT_OUT)
    parser.add_argument('--skip-convert', action='store_true', help='reuse the USD files of a previous run')
    parser.add_argument('--color-correction', default='disabled', choices=['disabled', 'sRGB'],
                        help='color correction of the recorded image (sRGB: as usdview shows it, needs the GPU)')
    arguments = parser.parse_args()

    usd_dir = os.path.join(arguments.out, 'usd')
    image_dir = os.path.join(arguments.out, arguments.label)
    os.makedirs(usd_dir, exist_ok=True)
    os.makedirs(image_dir, exist_ok=True)

    run = {'label': arguments.label, 'date': time.strftime('%Y-%m-%d %H:%M'), 'scenes': {}}
    for scene_path in arguments.scenes:
        name = scene_name(scene_path)
        usd_path = os.path.join(usd_dir, name + '.usdc')
        if not (arguments.skip_convert and os.path.isfile(usd_path)):
            print("Converting %s..." % name, flush=True)
            started = time.perf_counter()
            run_child(arguments.sdk, '--child-convert', scene_path, usd_path)
            print("  %.1f s" % (time.perf_counter() - started), flush=True)
        print("Measuring %s..." % name, flush=True)
        image_path = os.path.join(image_dir, name + '.png')
        measure = run_child(arguments.sdk, '--child-measure', usd_path, image_path, arguments.color_correction)
        if arguments.reference:
            measure['image_difference'] = compare_images(
                arguments.sdk, image_path, os.path.join(arguments.out, arguments.reference, name + '.png'))
        print("  " + json.dumps(measure), flush=True)
        run['scenes'][name] = measure

    with open(os.path.join(arguments.out, arguments.label + '.json'), 'w', encoding='utf-8') as result_file:
        json.dump(run, result_file, indent=2)
    print_report(arguments.out)


# ---------------------------------------------------------------------------
# Child processes (SDK Python)
# ---------------------------------------------------------------------------

def child_convert(scene_path, usd_path):
    """Convert a .ply / .spz file to usd_path with the shipped converter"""
    from pxr import Tf
    prim_name = Tf.MakeValidIdentifier(scene_name(scene_path))
    if scene_path.lower().endswith('.ply'):
        import UsdGaussianSplat
        reason = UsdGaussianSplat.check_splat_ply(scene_path)
        if reason:
            raise ValueError(reason)
        UsdGaussianSplat.convert_ply_to_usd(scene_path, usd_path, prim_name)
    else:
        import py3dgsSpzToUsd
        py3dgsSpzToUsd.convert_spz_to_usd(scene_path, usd_path, prim_name)
    return {'usd': usd_path}


def setup_offscreen_gl():
    """Off-screen GL context bound to a 1x1 FBO, as usdrecord does"""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QOffscreenSurface, QOpenGLContext, QSurfaceFormat
    from PySide6.QtOpenGL import QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat
    from PySide6.QtWidgets import QApplication
    application = QApplication([])
    surface = QOffscreenSurface()
    surface.setFormat(QSurfaceFormat())
    surface.create()
    context = QOpenGLContext()
    context.setFormat(QSurfaceFormat())
    context.create()
    context.makeCurrent(surface)
    framebuffer = QOpenGLFramebufferObject(QSize(1, 1), QOpenGLFramebufferObjectFormat())
    framebuffer.bind()
    return application, surface, context, framebuffer


def splat_framing(stage):
    """Center, radius and splat count of the visible splats

    The bounds use the 5-95 percentiles of a sample of the world positions,
    so that the floaters far away do not shrink the scene in the image.
    """
    from pxr import Gf, Usd, UsdGeom, UsdVol
    time_code = Usd.TimeCode.EarliestTime()
    samples = [[], [], []]
    splat_count = 0
    for prim in stage.Traverse():
        if not prim.IsA(UsdVol.ParticleField3DGaussianSplat):
            continue
        positions = UsdVol.ParticleField3DGaussianSplat(prim).GetPositionsAttr().Get(time_code)
        if not positions:
            continue
        splat_count += len(positions)
        to_world = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(time_code)
        floats = memoryview(positions).cast('B').cast('f')
        stride = max(1, len(positions) // 20000)
        for index in range(0, len(positions), stride):
            world = to_world.Transform(Gf.Vec3d(floats[3 * index], floats[3 * index + 1], floats[3 * index + 2]))
            for axis in range(3):
                samples[axis].append(world[axis])
    if not splat_count:
        raise ValueError("no ParticleField3DGaussianSplat in the stage")
    low, high = [], []
    for axis_values in samples:
        axis_values.sort()
        low.append(axis_values[int(0.05 * (len(axis_values) - 1))])
        high.append(axis_values[int(0.95 * (len(axis_values) - 1))])
    center = Gf.Vec3d(*((low[axis] + high[axis]) / 2 for axis in range(3)))
    radius = max(1e-3, (Gf.Vec3d(*high) - Gf.Vec3d(*low)).GetLength() / 2)
    return center, radius, splat_count


def orbit_camera(center, radius, angle_degrees):
    """Gf.Camera on a circle around the Y up axis, looking at the center"""
    from pxr import Gf
    angle = math.radians(angle_degrees)
    distance = radius * 1.6
    eye = center + Gf.Vec3d(math.sin(angle) * distance, radius * 0.3, math.cos(angle) * distance)
    camera = Gf.Camera()
    camera.transform = Gf.Matrix4d().SetLookAt(eye, center, Gf.Vec3d(0, 1, 0)).GetInverse()
    camera.SetPerspectiveFromAspectRatioAndFieldOfView(WIDTH / HEIGHT, 60.0, Gf.Camera.FOVVertical)
    camera.clippingRange = Gf.Range1f(radius * 0.01, radius * 100)
    return camera


def child_measure(usd_path, image_path, color_correction='disabled'):
    """Timings of one scene; records the image of orbit position 0"""
    from pxr import Gf, Usd, UsdAppUtils, UsdGeom, UsdImagingGL
    keep_alive = setup_offscreen_gl()  # noqa: F841 (the context must outlive the engine)

    stage = Usd.Stage.Open(usd_path)
    center, radius, splat_count = splat_framing(stage)

    engine = UsdImagingGL.Engine()
    if not engine.SetRendererPlugin('HdParticleFieldRendererPlugin'):
        raise RuntimeError("hdParticleField renderer not found")
    engine.SetRenderBufferSize(Gf.Vec2i(WIDTH, HEIGHT))
    engine.SetRenderViewport(Gf.Vec4d(0, 0, WIDTH, HEIGHT))
    params = UsdImagingGL.RenderParams()
    # Purposes shown like the usdview defaults.
    params.showProxy = True
    params.showRender = False
    root = stage.GetPseudoRoot()

    def set_camera(angle_degrees):
        frustum = orbit_camera(center, radius, angle_degrees).frustum
        engine.SetCameraState(frustum.ComputeViewMatrix(), frustum.ComputeProjectionMatrix())

    def render_until_converged():
        started = time.perf_counter()
        while True:
            engine.Render(root, params)
            if engine.IsConverged():
                return time.perf_counter() - started
            if time.perf_counter() - started > CONVERGE_TIMEOUT:
                raise RuntimeError("no converged image after %d s" % CONVERGE_TIMEOUT)
            time.sleep(0.001)

    set_camera(0)
    load = render_until_converged()

    frame_times = []
    for position in range(1, ORBIT_POSITIONS + 1):
        set_camera(360.0 * position / ORBIT_POSITIONS)
        frame_times.append(render_until_converged())

    # Navigation: a small turn every 50 ms, like a mouse drag.
    started = time.perf_counter()
    for move in range(NAVIGATION_MOVES):
        set_camera(move * 1.0)
        engine.Render(root, params)
        wait = started + (move + 1) * NAVIGATION_INTERVAL - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
    render_until_converged()
    navigation = time.perf_counter() - started
    # Release the renderer before FrameRecorder creates its own.
    engine = None

    # Reference image of orbit position 0, from a camera on the session layer.
    stage.SetEditTarget(stage.GetSessionLayer())
    usd_camera = UsdGeom.Camera.Define(stage, '/BenchCamera')
    usd_camera.SetFromCamera(orbit_camera(center, radius, 0))
    # Color correction runs on the GPU only.
    use_gpu = color_correction != 'disabled'
    recorder = UsdAppUtils.FrameRecorder('HdParticleFieldRendererPlugin', use_gpu)
    recorder.SetImageWidth(WIDTH)
    recorder.SetColorCorrectionMode(color_correction)
    recorder.SetIncludedPurposes([UsdGeom.Tokens.default_, UsdGeom.Tokens.proxy])
    if not recorder.Record(stage, usd_camera, Usd.TimeCode.EarliestTime(), image_path):
        raise RuntimeError("FrameRecorder failed for %s" % image_path)

    return {
        'splats': splat_count,
        'load': round(load, 3),
        'frame': round(sum(frame_times) / len(frame_times), 3),
        'navigation': round(navigation, 3),
        'lag': round(navigation - NAVIGATION_MOVES * NAVIGATION_INTERVAL, 3),
    }


def child_compare(image_path, reference_path):
    """Largest channel difference between two images of the same size"""
    from PySide6.QtGui import QImage
    images = [QImage(path).convertToFormat(QImage.Format.Format_RGBA8888) for path in (image_path, reference_path)]
    if images[0].size() != images[1].size():
        return {'max_difference': 255}
    pixels = [bytes(image.constBits()) for image in images]
    if pixels[0] == pixels[1]:
        return {'max_difference': 0}
    return {'max_difference': max(abs(a - b) for a, b in zip(pixels[0], pixels[1]))}


if __name__ == '__main__':
    children = {'--child-convert': child_convert, '--child-measure': child_measure,
                '--child-compare': child_compare}
    if len(sys.argv) > 1 and sys.argv[1] in children:
        print(json.dumps(children[sys.argv[1]](*sys.argv[2:])))
    else:
        main()
