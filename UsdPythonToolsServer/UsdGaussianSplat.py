# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
#
# Converts 3D Gaussian splats between files and USD, the direction given by
# the input extension:
# - .ply: to a USD ParticleField3DGaussianSplat written as <name>.usdc beside
#   the source, by a buffer-based reader that gives the same result as the
#   OpenUSD converter (py3dgsPlyToUsd.py) without a Python object per value;
# - .spz: the same, by the OpenUSD converter py3dgsSpzToUsd.py, extracted
#   beside this script (SPZ is Y up already: no flip);
# - .usd*: each ParticleField3DGaussianSplat to an uncompressed 3DGS PLY
#   beside the source, never overwriting an existing file.
# argv layout: [script.py, file.ply|file.spz|file.usd]

import os
import sys
import traceback

os.environ.pop('PXR_PLUGINPATH_NAME', None)

# Extracted beside this script: one crate note instead of a warning per layer.
import UsdCrateCheck  # noqa: E402

UsdCrateCheck.silence_crate_warnings()

# Vertex properties every uncompressed 3DGS PLY has (INRIA layout).
REQUIRED_SPLAT_PROPERTIES = (
    'x', 'y', 'z', 'f_dc_0', 'f_dc_1', 'f_dc_2', 'opacity',
    'scale_0', 'scale_1', 'scale_2', 'rot_0', 'rot_1', 'rot_2', 'rot_3',
)


# PLY scalar types: struct code and size in bytes.
PLY_TYPES = {
    'char': ('b', 1), 'uchar': ('B', 1), 'short': ('h', 2), 'ushort': ('H', 2),
    'int': ('i', 4), 'uint': ('I', 4), 'float': ('f', 4), 'double': ('d', 8),
    'int8': ('b', 1), 'uint8': ('B', 1), 'int16': ('h', 2), 'uint16': ('H', 2),
    'int32': ('i', 4), 'uint32': ('I', 4), 'float32': ('f', 4), 'float64': ('d', 8),
}

# Same limit as the OpenUSD converter for the authored extent.
EXTENT_LIMIT = 50000.0

# Below this opacity a splat changes no channel of an 8 bit pixel by a step.
MIN_VISIBLE_OPACITY = 1.0 / 255.0


def read_ply_header(ply_file):
    """Read the header of a PLY file, leaving the file at the start of the data

    Args:
        ply_file (file): PLY file opened in binary mode, at its start.

    Returns:
        tuple: (format, elements): format is "binary_little_endian",
            "binary_big_endian" or "ascii"; elements is a list of
            (name, count, properties) in file order, each property a
            (type, name) pair, type "list" for list properties.
    """
    file_format = None
    elements = []
    # The header is ASCII, one keyword per line, closed by "end_header".
    for raw_line in ply_file:
        words = raw_line.decode('ascii', errors='replace').split()
        if not words:
            continue
        if words[0] == 'end_header':
            break
        if words[0] == 'format' and len(words) >= 2:
            file_format = words[1]
        elif words[0] == 'element' and len(words) >= 3:
            elements.append((words[1], int(words[2]), []))
        elif words[0] == 'property' and elements:
            # "property <type> <name>" or "property list <count> <item> <name>".
            property_type = 'list' if words[1] == 'list' else words[1]
            elements[-1][2].append((property_type, words[-1]))
    return file_format, elements


def check_splat_ply(ply_path):
    """Check that a PLY file holds uncompressed binary 3D Gaussian splats

    Args:
        ply_path (str): Path of the PLY file.

    Returns:
        str: Why the file cannot be converted, or None when it can.
    """
    with open(ply_path, 'rb') as ply_file:
        file_format, elements = read_ply_header(ply_file)
    element_names = [name for name, _, _ in elements]
    vertex_properties = [property_name for element_name, _, properties in elements if element_name == 'vertex'
                         for _, property_name in properties]

    # SuperSplat / PlayCanvas quantize splats into chunks of packed integers.
    if 'chunk' in element_names or 'packed_position' in vertex_properties:
        return ("this is a compressed PLY (SuperSplat / PlayCanvas). "
                "Export the splats as an uncompressed PLY and convert that file.")

    missing_properties = [name for name in REQUIRED_SPLAT_PROPERTIES if name not in vertex_properties]
    if missing_properties:
        return ("this PLY is not a 3D Gaussian splat (mesh or point cloud?): "
                "missing vertex properties %s." % ', '.join(missing_properties))
    if file_format not in ('binary_little_endian', 'binary_big_endian'):
        return "ASCII PLY files are not supported: export the splats as a binary PLY."
    return None


def read_vertex_columns(ply_path):
    """Read every scalar vertex property of a binary PLY as an array('f')

    The vertex block is read at once; each column is then gathered with one
    strided slice per byte of its type, so no Python object is created per
    value whatever the layout (mixed types, little or big endian).

    Args:
        ply_path (str): Path of a binary PLY file.

    Returns:
        tuple: (vertex count, dict of array('f') keyed by property name).

    Raises:
        ValueError: The file has no vertex element, a list property in the
            vertex element or before it, or is truncated.
    """
    from array import array

    with open(ply_path, 'rb') as ply_file:
        file_format, elements = read_ply_header(ply_file)
        swap_bytes = (file_format == 'binary_big_endian') != (sys.byteorder == 'big')

        # Skip the fixed-size elements written before the vertices.
        for element_name, element_count, properties in elements:
            if any(property_type == 'list' for property_type, _ in properties):
                raise ValueError("list property in the PLY element '%s' is not supported." % element_name)
            row_size = sum(PLY_TYPES[property_type][1] for property_type, _ in properties)
            if element_name == 'vertex':
                break
            ply_file.seek(element_count * row_size, os.SEEK_CUR)
        else:
            raise ValueError("the PLY file has no vertex element.")

        vertex_block = ply_file.read(element_count * row_size)
    if len(vertex_block) != element_count * row_size:
        raise ValueError("the PLY file is truncated.")

    columns = {}
    byte_offset = 0
    for property_type, property_name in properties:
        struct_code, value_size = PLY_TYPES[property_type]
        # Byte k of every value, taken in one strided slice of the block.
        column_bytes = bytearray(value_size * element_count)
        for byte_index in range(value_size):
            source_byte = byte_offset + (value_size - 1 - byte_index if swap_bytes else byte_index)
            column_bytes[byte_index::value_size] = vertex_block[source_byte::row_size]
        values = array(struct_code)
        values.frombytes(column_bytes)
        columns[property_name] = values if struct_code == 'f' else array('f', values)
        byte_offset += value_size
    return element_count, columns


def interleave(columns):
    """Return equal-length columns interleaved row by row in one array('f')."""
    from array import array

    column_count = len(columns)
    rows = array('f', bytes(4 * column_count * len(columns[0])))
    for column_index, values in enumerate(columns):
        rows[column_index::column_count] = values
    return rows


def convert_ply_to_usd(ply_path, usd_path, prim_name):
    """Write the splats of a 3DGS PLY as a ParticleField3DGaussianSplat

    Same attributes as py3dgsPlyToUsd.convertPlyUSD (sigmoid opacities,
    exponential scales, normalized quaternions, SH coefficients grouped per
    splat), plus a 180 degree rotateX: 3DGS PLY files use the COLMAP camera
    convention (Y down) while the stage is Y up.

    Args:
        ply_path (str): Path of the PLY file (checked by check_splat_ply).
        usd_path (str): Path of the USD file to write.
        prim_name (str): Name of the splat prim, a valid identifier.

    Raises:
        ValueError: The PLY cannot be read or has an invalid SH layout.
    """
    import math
    from array import array
    from pxr import Gf, Usd, UsdGeom, UsdVol, Vt

    print("Reading %s..." % ply_path)
    splat_count, columns = read_vertex_columns(ply_path)
    print("%d splats" % splat_count)

    stage = Usd.Stage.CreateNew(usd_path)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.GetRootLayer().comment = "Converted from PLY by USD Shell Extension\nSource file: %s" % ply_path
    splat = UsdVol.ParticleField3DGaussianSplat.Define(stage, '/' + prim_name)
    stage.SetDefaultPrim(splat.GetPrim())

    # Positions and their extent, clamped like the OpenUSD converter.
    position_columns = [columns['x'], columns['y'], columns['z']]
    splat.CreatePositionsAttr(Vt.Vec3fArray.FromBuffer(interleave(position_columns)))
    if splat_count:
        extent_min = Gf.Vec3f(*(max(-EXTENT_LIMIT, min(values)) for values in position_columns))
        extent_max = Gf.Vec3f(*(min(EXTENT_LIMIT, max(values)) for values in position_columns))
        UsdGeom.Boundable(splat.GetPrim()).CreateExtentAttr(Vt.Vec3fArray([extent_min, extent_max]))

    # PLY stores log scales and logit opacities. The clamps only avoid an
    # OverflowError on absurd values (float32 saturates there anyway).
    scale_columns = [array('f', (math.exp(min(value, 88.0)) for value in columns['scale_%d' % axis]))
                     for axis in range(3)]
    splat.CreateScalesAttr(Vt.Vec3fArray.FromBuffer(interleave(scale_columns)))
    opacities = array('f', (1.0 / (1.0 + math.exp(-max(min(value, 88.0), -88.0))) for value in columns['opacity']))
    splat.CreateOpacitiesAttr(Vt.FloatArray.FromBuffer(opacities))

    # Quaternions: PLY rot_0 is the real part, Vt stores it last. Normalized
    # like GfQuatf::Normalize: a near-zero one becomes the identity.
    orientations = array('f')
    for quaternion in zip(columns['rot_1'], columns['rot_2'], columns['rot_3'], columns['rot_0']):
        length = math.sqrt(sum(component * component for component in quaternion))
        orientations.extend((component / length for component in quaternion) if length > 1e-10
                            else (0.0, 0.0, 0.0, 1.0))
    splat.CreateOrientationsAttr(Vt.QuatfArray.FromBuffer(orientations))

    # SH degree from the number of f_rest values (0, 9, 24 or 45).
    rest_count = 0
    while 'f_rest_%d' % rest_count in columns:
        rest_count += 1
    degree_by_rest_count = {0: 0, 9: 1, 24: 2, 45: 3}
    if rest_count not in degree_by_rest_count:
        raise ValueError("invalid number of SH coefficients in the PLY (%d f_rest values)." % rest_count)
    splat.CreateRadianceSphericalHarmonicsDegreeAttr(degree_by_rest_count[rest_count])
    # Per splat: DC (RGB), then each rest coefficient (RGB); PLY f_rest is
    # channel-major: all R coefficients, then G, then B.
    rest_per_channel = rest_count // 3
    sh_columns = [columns['f_dc_%d' % channel] for channel in range(3)]
    for coefficient in range(rest_per_channel):
        sh_columns += [columns['f_rest_%d' % (channel * rest_per_channel + coefficient)] for channel in range(3)]
    sh_coefficients = Vt.Vec3fArray.FromBuffer(interleave(sh_columns))
    sh_primvar = UsdGeom.Primvar(splat.CreateRadianceSphericalHarmonicsCoefficientsAttr(sh_coefficients))
    sh_primvar.SetElementSize(rest_per_channel + 1)
    sh_primvar.SetInterpolation(UsdGeom.Tokens.vertex)

    UsdGeom.Xformable(splat).AddRotateXOp().Set(180.0)
    print("Writing %s..." % usd_path)
    stage.Save()


def remove_transparent_splats(usd_path):
    """Remove the splats too transparent to change an 8 bit pixel

    A splat of opacity below 1/255 changes no channel of an 8 bit image by a
    full step, yet each one costs sorting and drawing time. 3DGS training
    leaves many of them (often 10 to 30 percent of the file).

    Args:
        usd_path (str): USD file holding ParticleField3DGaussianSplat prims,
            rewritten in place when splats are removed.

    Returns:
        int: Number of splats removed.
    """
    from pxr import Usd, UsdVol

    stage = Usd.Stage.Open(usd_path)
    removed_count = 0
    for prim in stage.Traverse():
        if not prim.IsA(UsdVol.ParticleField3DGaussianSplat):
            continue
        splat = UsdVol.ParticleField3DGaussianSplat(prim)
        opacities = splat.GetOpacitiesAttr().Get()
        if not opacities:
            continue
        splat_count = len(opacities)

        # Runs [start, end) of consecutive splats to keep: one slice per run
        # instead of one per splat.
        kept_runs = []
        run_start = None
        for index, opacity in enumerate(opacities):
            if opacity >= MIN_VISIBLE_OPACITY:
                if run_start is None:
                    run_start = index
            elif run_start is not None:
                kept_runs.append((run_start, index))
                run_start = None
        if run_start is not None:
            kept_runs.append((run_start, splat_count))
        kept_count = sum(end - start for start, end in kept_runs)
        if kept_count == splat_count:
            continue

        # Every per-splat array, whatever its precision (float or half) and
        # its values per splat (SH: elementSize vectors per splat).
        per_splat_attributes = [splat.GetPositionsAttr(), splat.GetOrientationsAttr(), splat.GetScalesAttr(),
                                splat.GetOpacitiesAttr(), splat.GetRadianceSphericalHarmonicsCoefficientsAttr()]
        for attribute in per_splat_attributes:
            values = attribute.Get()
            if not values or len(values) % splat_count:
                continue
            raw_view = memoryview(values)
            value_bytes = raw_view.cast('B')
            bytes_per_splat = len(value_bytes) // splat_count
            kept_bytes = b''.join(value_bytes[start * bytes_per_splat:end * bytes_per_splat]
                                  for start, end in kept_runs)
            attribute.Set(type(values).FromBuffer(memoryview(kept_bytes).cast(raw_view.format)))
        # The authored extent still bounds the kept splats: left as is.
        removed_count += splat_count - kept_count

    if removed_count:
        stage.Save()
    return removed_count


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
        convert_ply_to_usd(input_path, output_path, prim_name)
    elif extension == '.spz':
        # The SPZ spec stores positions in RUB (Y up, like the stage), unlike
        # PLY (RDF, Y down): no flip. A file saved without conversion by the
        # spz library (UNSPECIFIED) stays Y down; the header cannot tell.
        import py3dgsSpzToUsd
        py3dgsSpzToUsd.convert_spz_to_usd(input_path, output_path, prim_name)
    else:
        raise ValueError("unsupported file type '%s' (expected .ply or .spz)." % source_extension)

    removed_count = remove_transparent_splats(output_path)
    if removed_count:
        print("Removed %d splats too transparent to show (opacity below 1/255)" % removed_count)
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


def open_stage(input_path):
    """Open a USD stage, or raise ValueError when it cannot be opened."""
    from pxr import Usd

    try:
        stage = Usd.Stage.Open(input_path)
    except Exception as error:
        raise ValueError("cannot open the USD file: %s" % error)
    if not stage:
        raise ValueError("cannot open the USD file.")
    return stage


def export_to_ply(stage, input_path):
    """Export every ParticleField3DGaussianSplat of a USD stage to a PLY beside it

    One splat prim gives <name>.ply; several give <name>_<prim name>.ply.
    Existing files are never overwritten (see next_free_path).

    Args:
        stage (Usd.Stage): Stage opened on input_path.
        input_path (str): Path of the USD file, used to name the PLY files.

    Returns:
        list: Paths of the PLY files written.

    Raises:
        ValueError: The stage holds no Gaussian splats.
    """
    from pxr import UsdVol

    splats = [UsdVol.ParticleField3DGaussianSplat(prim) for prim in stage.Traverse()
              if prim.IsA(UsdVol.ParticleField3DGaussianSplat)]
    if not splats:
        raise ValueError("this stage has no Gaussian splats (no ParticleField3DGaussianSplat prim), "
                         "nothing to export.")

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

    # Kept to list its layers in the crate note, whatever the export result.
    stage = None
    exit_code = 0
    try:
        if to_usd:
            output_paths = [convert_to_usd(input_path)]
        else:
            stage = open_stage(input_path)
            output_paths = export_to_ply(stage, input_path)
    except ValueError as error:
        print("Error: %s" % error)
        exit_code = 1
    except Exception as error:
        print("Error: conversion failed: %s" % error)
        traceback.print_exc()
        exit_code = 1
    else:
        print()
        print("=" * 72)
        for output_path in output_paths:
            print("Saved: %s" % output_path)

    if stage:
        UsdCrateCheck.print_deprecated_crate_note(UsdCrateCheck.get_stage_layer_paths(stage))
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
