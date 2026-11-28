# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
#
# Converts 3D Gaussian splats between files and USD, the direction given by
# the input extension:
# - .ply / .spz: to a USD ParticleField3DGaussianSplat, written as
#   <name>.usdc beside the source by the OpenUSD hdParticleField converters
#   (py3dgsPlyToUsd.py, py3dgsSpzToUsd.py), extracted beside this script;
# - .usd*: each ParticleField3DGaussianSplat to an uncompressed 3DGS PLY
#   beside the source, never overwriting an existing file.
# argv layout: [script.py, file.ply|file.spz|file.usd]

import os
import sys
import traceback

os.environ.pop('PXR_PLUGINPATH_NAME', None)

# Vertex properties every uncompressed 3DGS PLY has (INRIA layout).
REQUIRED_SPLAT_PROPERTIES = (
    'x', 'y', 'z', 'f_dc_0', 'f_dc_1', 'f_dc_2', 'opacity',
    'scale_0', 'scale_1', 'scale_2', 'rot_0', 'rot_1', 'rot_2', 'rot_3',
)


def read_ply_elements(ply_path):
    """Read the header of a PLY file

    Args:
        ply_path (str): Path of the PLY file.

    Returns:
        dict: Property names of each element, keyed by element name
            ("vertex", "face", "chunk"...), in header order.
    """
    elements = {}
    current_element = None
    with open(ply_path, 'rb') as ply_file:
        # The header is ASCII, one keyword per line, closed by "end_header".
        for raw_line in ply_file:
            words = raw_line.decode('ascii', errors='replace').split()
            if not words:
                continue
            if words[0] == 'end_header':
                break
            if words[0] == 'element' and len(words) >= 2:
                current_element = words[1]
                elements[current_element] = []
            elif words[0] == 'property' and current_element is not None:
                # "property <type> <name>" or "property list <count> <item> <name>".
                elements[current_element].append(words[-1])
    return elements


def check_splat_ply(ply_path):
    """Check that a PLY file holds uncompressed 3D Gaussian splats

    Args:
        ply_path (str): Path of the PLY file.

    Returns:
        str: Why the file cannot be converted, or None when it can.
    """
    elements = read_ply_elements(ply_path)
    vertex_properties = elements.get('vertex', [])

    # SuperSplat / PlayCanvas quantize splats into chunks of packed integers,
    # a layout the OpenUSD converter does not read.
    if 'chunk' in elements or 'packed_position' in vertex_properties:
        return ("this is a compressed PLY (SuperSplat / PlayCanvas). "
                "Export the splats as an uncompressed PLY and convert that file.")

    missing_properties = [name for name in REQUIRED_SPLAT_PROPERTIES if name not in vertex_properties]
    if missing_properties:
        return ("this PLY is not a 3D Gaussian splat (mesh or point cloud?): "
                "missing vertex properties %s." % ', '.join(missing_properties))
    return None


def flip_to_y_up(usd_path):
    """Turn the splats of a converted PLY 180 degrees about X

    3DGS PLY files use the COLMAP camera convention (Y down, Z forward),
    while the converter declares the stage Y up without changing the data.

    Args:
        usd_path (str): Path of the USD file written by the converter.
    """
    from pxr import Usd, UsdGeom

    stage = Usd.Stage.Open(usd_path)
    UsdGeom.Xformable(stage.GetDefaultPrim()).AddRotateXOp().Set(180.0)
    stage.Save()


def convert_to_usd(input_path):
    """Convert a .ply or .spz Gaussian splat file to <name>.usdc beside it

    Args:
        input_path (str): Path of the splat file.

    Returns:
        str: Path of the USD file written.

    Raises:
        ValueError: The file is not a convertible Gaussian splat file.
    """
    from pxr import Tf

    source_stem, source_extension = os.path.splitext(input_path)
    output_path = source_stem + '.usdc'
    # The file name becomes the prim name: make it a valid USD identifier.
    prim_name = Tf.MakeValidIdentifier(os.path.basename(source_stem))

    extension = source_extension.lower()
    if extension == '.ply':
        reason = check_splat_ply(input_path)
        if reason:
            raise ValueError(reason)
        import py3dgsPlyToUsd
        py3dgsPlyToUsd.convertPlyUSD(input_path, output_path, prim_name)
        flip_to_y_up(output_path)
    elif extension == '.spz':
        # SPZ stores splats Y up already: no flip.
        import py3dgsSpzToUsd
        py3dgsSpzToUsd.convert_spz_to_usd(input_path, output_path, prim_name)
    else:
        raise ValueError("unsupported file type '%s' (expected .ply or .spz)." % source_extension)
    return output_path


# ---------------------------------------------------------------------------
# USD to PLY export (inverse of py3dgsPlyToUsd.convertPlyUSD)
# ---------------------------------------------------------------------------

def next_free_path(wanted_path):
    """Return wanted_path, or <stem>_<n><ext> with the first n not taken

    Args:
        wanted_path (str): Preferred output path.

    Returns:
        str: A path where no file exists yet.
    """
    stem, extension = os.path.splitext(wanted_path)
    candidate_path = wanted_path
    suffix_number = 0
    while os.path.exists(candidate_path):
        suffix_number += 1
        candidate_path = '%s_%d%s' % (stem, suffix_number, extension)
    return candidate_path


def read_float_attribute(float_attribute, half_attribute, time_code):
    """Read a float or half precision array attribute as a flat array('f')

    Args:
        float_attribute (Usd.Attribute): Full precision attribute ("positions").
        half_attribute (Usd.Attribute): Half precision variant ("positionsh").
        time_code (Usd.TimeCode): Time to read.

    Returns:
        array.array: The values flattened ("f" typecode), or None when neither
            attribute has a value.
    """
    from array import array

    for attribute, item_format in ((float_attribute, 'f'), (half_attribute, 'e')):
        values = attribute.Get(time_code) if attribute else None
        if values:
            # Vt arrays expose their memory: copy it without a Python object per value.
            return array('f', memoryview(values).cast('B').cast(item_format))
    return None


def get_ply_transform(stage, splat_prim, time_code):
    """Compute the matrix from the splat local space to the PLY space

    The PLY space is the 3DGS convention: Y down, the stage Y up turned 180
    degrees about X. A splat converted by this script carries that same turn
    as its rotateX, so the matrix is the identity and the data is copied
    unchanged.

    Args:
        stage (Usd.Stage): Stage holding the splats.
        splat_prim (Usd.Prim): The ParticleField3DGaussianSplat prim.
        time_code (Usd.TimeCode): Time of the transform.

    Returns:
        Gf.Matrix4d: Row-vector matrix (Gf convention: point * matrix).
    """
    from pxr import Gf, UsdGeom

    matrix = UsdGeom.XformCache(time_code).GetLocalToWorldTransform(splat_prim)
    if UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.z:
        matrix = matrix * Gf.Matrix4d().SetRotate(Gf.Rotation(Gf.Vec3d(1, 0, 0), -90))
    return matrix * Gf.Matrix4d().SetRotate(Gf.Rotation(Gf.Vec3d(1, 0, 0), 180))


def transform_splats(matrix, positions, orientations, scales):
    """Move, turn and scale the splats in place by a rotation and uniform scale

    Args:
        matrix (Gf.Matrix4d): Row-vector transform (rotation, uniform scale,
            translation).
        positions (array.array): x, y, z per splat.
        orientations (array.array): imaginary x, y, z then real, per splat.
        scales (array.array): Linear scales per splat.

    Raises:
        ValueError: The matrix has a non-uniform scale, a shear or a mirror,
            which a Gaussian splat cannot carry.
    """
    from pxr import Gf

    # Split the 3x3 part into a uniform scale and a pure rotation.
    linear_part = matrix.ExtractRotationMatrix()
    determinant = linear_part.GetDeterminant()
    uniform_scale = abs(determinant) ** (1.0 / 3.0)
    rotation_part = linear_part * (1.0 / uniform_scale) if uniform_scale > 0.0 else linear_part
    if determinant <= 0.0 or not Gf.IsClose(rotation_part * rotation_part.GetTranspose(), Gf.Matrix3d(1.0), 1e-4):
        raise ValueError("the splat transform has a non-uniform scale, a shear or a mirror: "
                         "Gaussian splats can only be moved, turned and uniformly scaled.")
    rotation = Gf.Matrix4d(rotation_part, Gf.Vec3d(0.0)).ExtractRotationQuat()

    for index in range(0, len(positions), 3):
        moved = matrix.Transform(Gf.Vec3d(positions[index], positions[index + 1], positions[index + 2]))
        positions[index:index + 3] = array_of_floats(moved)
    for index in range(0, len(orientations), 4):
        # Turn the splat by its own orientation first, then by the transform.
        local = Gf.Quatd(orientations[index + 3], orientations[index], orientations[index + 1], orientations[index + 2])
        turned = rotation * local
        orientations[index:index + 4] = array_of_floats(tuple(turned.GetImaginary()) + (turned.GetReal(),))
    for index in range(len(scales)):
        scales[index] *= uniform_scale


def array_of_floats(values):
    """Return the values as an array('f'), for slice assignment."""
    from array import array

    return array('f', values)


def write_splat_ply(splat, stage, ply_path):
    """Write one ParticleField3DGaussianSplat prim as an uncompressed 3DGS PLY

    Args:
        splat (UsdVol.ParticleField3DGaussianSplat): Splats to export.
        stage (Usd.Stage): Stage holding the splats.
        ply_path (str): Output path.

    Raises:
        ValueError: An attribute is missing or the transform cannot be applied.
    """
    import math
    from array import array
    from pxr import Gf, Usd, UsdGeom

    time_code = Usd.TimeCode.EarliestTime()
    positions = read_float_attribute(splat.GetPositionsAttr(), splat.GetPositionshAttr(), time_code)
    orientations = read_float_attribute(splat.GetOrientationsAttr(), splat.GetOrientationshAttr(), time_code)
    scales = read_float_attribute(splat.GetScalesAttr(), splat.GetScaleshAttr(), time_code)
    opacities = read_float_attribute(splat.GetOpacitiesAttr(), splat.GetOpacitieshAttr(), time_code)
    sh_float_attribute = splat.GetRadianceSphericalHarmonicsCoefficientsAttr()
    sh_half_attribute = splat.GetRadianceSphericalHarmonicsCoefficientshAttr()
    sh_coefficients = read_float_attribute(sh_float_attribute, sh_half_attribute, time_code)
    # The primvar element size (coefficients per splat) is on the attribute read.
    sh_attribute = sh_float_attribute if sh_float_attribute.HasAuthoredValue() else sh_half_attribute

    missing = [name for name, values in (('positions', positions), ('orientations', orientations),
                                         ('scales', scales), ('opacities', opacities),
                                         ('radiance:sphericalHarmonicsCoefficients', sh_coefficients))
               if values is None]
    if missing:
        raise ValueError("%s has no %s." % (splat.GetPath(), ', '.join(missing)))

    splat_count = len(positions) // 3
    # Each splat has element_size SH coefficients (RGB): DC first, then the rest.
    element_size = UsdGeom.Primvar(sh_attribute).GetElementSize()
    rest_coefficient_count = element_size - 1

    matrix = get_ply_transform(stage, splat.GetPrim(), time_code)
    if not Gf.IsClose(matrix, Gf.Matrix4d(1.0), 1e-6):
        print("Applying the prim transform (rotation, uniform scale, translation)...")
        transform_splats(matrix, positions, orientations, scales)
        if rest_coefficient_count > 0:
            # shortcut: view-dependent SH bands are not rotated with the splats,
            # rotate them (Wigner D matrices) if exports of turned splats show wrong highlights.
            print("Warning: the view-dependent colour (SH degree >= 1) is not rotated with the splats.")

    # PLY columns, built in the INRIA layout order; f_rest is channel-major:
    # all R coefficients, then G, then B.
    columns = [('x', positions[0::3]), ('y', positions[1::3]), ('z', positions[2::3])]
    sh_stride = element_size * 3
    columns += [('f_dc_%d' % channel, sh_coefficients[channel::sh_stride]) for channel in range(3)]
    for channel in range(3):
        for coefficient in range(1, element_size):
            rest_index = channel * rest_coefficient_count + coefficient - 1
            columns.append(('f_rest_%d' % rest_index, sh_coefficients[coefficient * 3 + channel::sh_stride]))
    # Opacity is stored as a logit and scales as logarithms (sigmoid / exp on import).
    epsilon = 1e-7
    columns.append(('opacity', array('f', (math.log(o / (1.0 - o)) for o in
                                           (min(max(o, epsilon), 1.0 - epsilon) for o in opacities)))))
    columns += [('scale_%d' % axis, array('f', (math.log(max(s, 1e-30)) for s in scales[axis::3])))
                for axis in range(3)]
    # Quaternions: PLY rot_0 is the real part, Vt stores it last.
    columns += [('rot_0', orientations[3::4]), ('rot_1', orientations[0::4]),
                ('rot_2', orientations[1::4]), ('rot_3', orientations[2::4])]

    # Interleave the columns into rows with strided slice assignment.
    column_count = len(columns)
    rows = array('f', bytes(4 * splat_count * column_count))
    for column_index, (name, values) in enumerate(columns):
        if len(values) != splat_count:
            raise ValueError("%s: %s has %d values for %d splats." % (splat.GetPath(), name, len(values), splat_count))
        rows[column_index::column_count] = values
    if sys.byteorder != 'little':
        rows.byteswap()

    header = ['ply', 'format binary_little_endian 1.0', 'element vertex %d' % splat_count]
    header += ['property float %s' % name for name, _ in columns]
    header.append('end_header')
    with open(ply_path, 'wb') as ply_file:
        ply_file.write(('\n'.join(header) + '\n').encode('ascii'))
        rows.tofile(ply_file)
    print("%s: %d splats, SH degree %d" % (splat.GetPath(), splat_count,
                                          {1: 0, 4: 1, 9: 2, 16: 3}.get(element_size, -1)))


def export_to_ply(input_path):
    """Export every ParticleField3DGaussianSplat of a USD file to a PLY beside it

    One splat prim gives <name>.ply; several give <name>_<prim name>.ply.
    Existing files are never overwritten (see next_free_path).

    Args:
        input_path (str): Path of the USD file.

    Returns:
        list: Paths of the PLY files written.

    Raises:
        ValueError: The stage cannot be opened or holds no Gaussian splats.
    """
    from pxr import Usd, UsdVol

    stage = Usd.Stage.Open(input_path)
    if not stage:
        raise ValueError("cannot open the USD file.")
    splats = [UsdVol.ParticleField3DGaussianSplat(prim) for prim in stage.Traverse()
              if prim.IsA(UsdVol.ParticleField3DGaussianSplat)]
    if not splats:
        raise ValueError("no ParticleField3DGaussianSplat prim in this stage.")

    source_stem = os.path.splitext(input_path)[0]
    written_paths = []
    for splat in splats:
        wanted_path = source_stem + '.ply' if len(splats) == 1 else '%s_%s.ply' % (source_stem, splat.GetPrim().GetName())
        ply_path = next_free_path(wanted_path)
        write_splat_ply(splat, stage, ply_path)
        written_paths.append(ply_path)
    return written_paths


def main():
    if len(sys.argv) < 2:
        print("Usage: UsdGaussianSplat.py <file.ply|file.spz|file.usd>")
        return 1

    input_path = sys.argv[1]
    to_usd = os.path.splitext(input_path)[1].lower() in ('.ply', '.spz')

    print("USD Gaussian Splat Conversion" if to_usd else "USD Gaussian Splat Export to PLY")
    print("=" * 72)
    print("File: %s" % input_path)
    print()

    try:
        output_paths = [convert_to_usd(input_path)] if to_usd else export_to_ply(input_path)
    except ValueError as error:
        print("Error: %s" % error)
        return 1
    except Exception as error:
        print("Error: conversion failed: %s" % error)
        traceback.print_exc()
        return 1

    print()
    print("=" * 72)
    for output_path in output_paths:
        print("Saved: %s" % output_path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
