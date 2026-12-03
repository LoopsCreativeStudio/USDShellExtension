# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
"""Tests for UsdGaussianSplat.py, the "Convert to USD Gaussian Splat" command."""

import os
import struct
import sys

import pytest

import UsdGaussianSplat

# Per-splat properties of an uncompressed 3DGS PLY with SH degree 0.
SPLAT_PROPERTIES = [
    "x", "y", "z", "f_dc_0", "f_dc_1", "f_dc_2", "opacity",
    "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3",
]


def write_binary_ply(path, header_lines, rows=()):
    """Write a little-endian binary PLY: header lines, then float32 rows."""
    header = "ply\nformat binary_little_endian 1.0\n" + "".join(line + "\n" for line in header_lines) + "end_header\n"
    with open(path, "wb") as ply_file:
        ply_file.write(header.encode("ascii"))
        for row in rows:
            ply_file.write(struct.pack("<%df" % len(row), *row))


def write_splat_ply(path):
    """Write a two-splat 3DGS PLY (identity rotation, opacity logit 0)."""
    header = ["element vertex 2"] + ["property float %s" % name for name in SPLAT_PROPERTIES]
    rows = [
        (0.0, 1.0, 2.0, 0.1, 0.2, 0.3, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0),
        (3.0, 4.0, 5.0, 0.4, 0.5, 0.6, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0),
    ]
    write_binary_ply(path, header, rows)


def run_main(monkeypatch, input_path):
    monkeypatch.setattr(sys, "argv", ["UsdGaussianSplat.py", str(input_path)])
    return UsdGaussianSplat.main()


def test_rejects_a_mesh_ply(tmp_path, monkeypatch, capsys):
    mesh_path = tmp_path / "chair.ply"
    write_binary_ply(mesh_path, [
        "element vertex 3", "property float x", "property float y", "property float z",
        "element face 1", "property list uchar int vertex_indices",
    ])

    assert run_main(monkeypatch, mesh_path) == 1
    assert "not a 3D Gaussian splat" in capsys.readouterr().out
    assert not (tmp_path / "chair.usdc").exists()


def test_rejects_a_supersplat_compressed_ply(tmp_path, monkeypatch, capsys):
    compressed_path = tmp_path / "scene.compressed.ply"
    write_binary_ply(compressed_path, [
        "element chunk 1", "property float min_x",
        "element vertex 1", "property uint packed_position",
    ])

    assert run_main(monkeypatch, compressed_path) == 1
    assert "compressed PLY" in capsys.readouterr().out


def test_converts_a_splat_ply_beside_the_source_flipped_to_y_up(tmp_path, monkeypatch):
    from pxr import Usd, UsdGeom, UsdVol

    write_splat_ply(tmp_path / "cactus.ply")

    assert run_main(monkeypatch, tmp_path / "cactus.ply") == 0

    stage = Usd.Stage.Open(str(tmp_path / "cactus.usdc"))
    splat = UsdVol.ParticleField3DGaussianSplat(stage.GetDefaultPrim())
    assert splat
    assert len(splat.GetPositionsAttr().Get()) == 2
    # Opacity is stored as a logit in the PLY: sigmoid(0) = 0.5.
    assert list(splat.GetOpacitiesAttr().Get()) == pytest.approx([0.5, 0.5])
    # 3DGS PLY files are Y-down (COLMAP): a 180 degree turn about X makes them Y-up.
    xform_ops = UsdGeom.Xformable(splat).GetOrderedXformOps()
    assert [op.GetOpName() for op in xform_ops] == ["xformOp:rotateX"]
    assert xform_ops[0].Get() == pytest.approx(180.0)


def test_makes_a_valid_prim_name_from_any_file_name(tmp_path, monkeypatch):
    from pxr import Usd

    write_splat_ply(tmp_path / "1 my splat.v2.ply")

    assert run_main(monkeypatch, tmp_path / "1 my splat.v2.ply") == 0

    stage = Usd.Stage.Open(str(tmp_path / "1 my splat.v2.usdc"))
    # Tf.MakeValidIdentifier replaces every invalid character, a leading digit included.
    assert stage.GetDefaultPrim().GetName() == "__my_splat_v2"


# ---------------------------------------------------------------------------
# USD to PLY export
# ---------------------------------------------------------------------------

def read_binary_ply(path):
    """Read a little-endian float32 PLY: (vertex property names, rows)."""
    with open(path, "rb") as ply_file:
        property_names = []
        vertex_count = 0
        while True:
            words = ply_file.readline().decode("ascii").split()
            if words[0] == "end_header":
                break
            if words[0] == "element" and words[1] == "vertex":
                vertex_count = int(words[2])
            elif words[0] == "property":
                assert words[1] == "float"
                property_names.append(words[2])
        row_size = len(property_names)
        values = struct.unpack("<%df" % (vertex_count * row_size), ply_file.read())
    return property_names, [values[i * row_size:(i + 1) * row_size] for i in range(vertex_count)]


def write_degree_one_splat_ply(path):
    """Write a two-splat 3DGS PLY with SH degree 1 (9 f_rest values)."""
    names = SPLAT_PROPERTIES[:6] + ["f_rest_%d" % i for i in range(9)] + SPLAT_PROPERTIES[6:]
    # Normalized quaternions (w, x, y, z): identity and 90 degrees about Z.
    half_sqrt2 = 0.5 ** 0.5
    rows = [
        (0.0, 1.0, 2.0, 0.1, 0.2, 0.3) + tuple(float(i) for i in range(9))
        + (-1.5, -2.0, -3.0, -4.0, 1.0, 0.0, 0.0, 0.0),
        (3.0, 4.0, 5.0, 0.4, 0.5, 0.6) + tuple(10.0 + i for i in range(9))
        + (2.5, 0.5, 0.25, -1.0, half_sqrt2, 0.0, 0.0, half_sqrt2),
    ]
    write_binary_ply(path, ["element vertex 2"] + ["property float %s" % name for name in names], rows)
    return names, rows


def define_y_up_splat(usd_path, positions, orientations):
    """Write a stage holding one ParticleField3DGaussianSplat with DC-only SH, Y up."""
    from pxr import Gf, Usd, UsdGeom, UsdVol, Vt

    stage = Usd.Stage.CreateNew(str(usd_path))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    splat = UsdVol.ParticleField3DGaussianSplat.Define(stage, "/Splat")
    stage.SetDefaultPrim(splat.GetPrim())
    count = len(positions)
    splat.CreatePositionsAttr(Vt.Vec3fArray([Gf.Vec3f(*p) for p in positions]))
    splat.CreateOrientationsAttr(Vt.QuatfArray([Gf.Quatf(*q) for q in orientations]))
    splat.CreateScalesAttr(Vt.Vec3fArray([Gf.Vec3f(1.0, 2.0, 3.0)] * count))
    splat.CreateOpacitiesAttr(Vt.FloatArray([0.5] * count))
    splat.CreateRadianceSphericalHarmonicsDegreeAttr(0)
    splat.CreateRadianceSphericalHarmonicsCoefficientsAttr(Vt.Vec3fArray([Gf.Vec3f(0.1, 0.2, 0.3)] * count))
    stage.Save()
    return stage, splat


def test_converts_an_spz_without_flip_since_spz_is_y_up(tmp_path, monkeypatch):
    from pxr import Usd, UsdGeom
    import py3dgsSpzToUsd

    # The SPZ spec stores positions in RUB (Y up), unlike PLY (RDF, Y down):
    # nothing to add to what the OpenUSD converter writes. Stand in for it so
    # the test needs no SPZ file.
    monkeypatch.setattr(py3dgsSpzToUsd, "convert_spz_to_usd",
                        lambda spz_path, usd_path, prim_name: define_y_up_splat(
                            usd_path, [(0.0, 1.0, 0.0)], [(1.0, 0.0, 0.0, 0.0)]))
    (tmp_path / "lizard.spz").write_bytes(b"")

    assert run_main(monkeypatch, tmp_path / "lizard.spz") == 0

    stage = Usd.Stage.Open(str(tmp_path / "lizard.usdc"))
    assert UsdGeom.Xformable(stage.GetDefaultPrim()).GetOrderedXformOps() == []


def test_round_trip_ply_usd_ply_gives_back_the_source_values(tmp_path, monkeypatch):
    names, source_rows = write_degree_one_splat_ply(tmp_path / "cactus.ply")
    assert run_main(monkeypatch, tmp_path / "cactus.ply") == 0

    assert run_main(monkeypatch, tmp_path / "cactus.usdc") == 0

    # The source PLY is never overwritten: the export takes the next free name.
    exported_names, exported_rows = read_binary_ply(tmp_path / "cactus_1.ply")
    assert exported_names == names
    for exported_row, source_row in zip(exported_rows, source_rows):
        assert list(exported_row) == pytest.approx(list(source_row), abs=1e-5)


def test_drops_the_splats_too_transparent_to_show_in_an_8_bit_image(tmp_path, monkeypatch):
    names, rows = write_degree_one_splat_ply(tmp_path / "cactus.ply")
    # A third splat between the two, opacity logit -10 (sigmoid 4.5e-5, below 1/255).
    opacity_column = names.index("opacity")
    transparent_row = tuple(-10.0 if column == opacity_column else 100.0 + column for column in range(len(names)))
    write_binary_ply(tmp_path / "cactus.ply", ["element vertex 3"] + ["property float %s" % name for name in names],
                     [rows[0], transparent_row, rows[1]])

    assert run_main(monkeypatch, tmp_path / "cactus.ply") == 0

    # The kept splats stay aligned across every attribute, SH included.
    converted = read_splat_attributes(tmp_path / "cactus.usdc")
    assert converted["positions"] == [(0.0, 1.0, 2.0), (3.0, 4.0, 5.0)]
    assert len(converted["scales"]) == len(converted["orientations"]) == len(converted["opacities"]) == 2
    assert converted["sh_element_size"] == 4
    assert flatten(converted["sh"][4:8]) == pytest.approx([0.4, 0.5, 0.6] + [10.0 + i for i in (0, 3, 6, 1, 4, 7, 2, 5, 8)])


def test_drops_the_transparent_splats_of_an_spz_too(tmp_path, monkeypatch):
    import py3dgsSpzToUsd

    def convert_with_one_transparent_splat(spz_path, usd_path, prim_name):
        stage, splat = define_y_up_splat(usd_path, [(0.0, 1.0, 0.0), (5.0, 5.0, 5.0)], [(1.0, 0.0, 0.0, 0.0)] * 2)
        splat.GetOpacitiesAttr().Set([0.5, 0.001])
        stage.Save()

    monkeypatch.setattr(py3dgsSpzToUsd, "convert_spz_to_usd", convert_with_one_transparent_splat)
    (tmp_path / "lizard.spz").write_bytes(b"")

    assert run_main(monkeypatch, tmp_path / "lizard.spz") == 0

    from pxr import Usd, UsdVol
    stage = Usd.Stage.Open(str(tmp_path / "lizard.usdc"))
    splat = UsdVol.ParticleField3DGaussianSplat(stage.GetDefaultPrim())
    assert [tuple(position) for position in splat.GetPositionsAttr().Get()] == [(0.0, 1.0, 0.0)]
    assert list(splat.GetOpacitiesAttr().Get()) == [0.5]
    assert len(splat.GetRadianceSphericalHarmonicsCoefficientsAttr().Get()) == 1


def test_exports_a_y_up_splat_to_the_y_down_ply_convention(tmp_path, monkeypatch):
    from pxr import Gf

    define_y_up_splat(tmp_path / "scene.usda", [(1.0, 2.0, 3.0)], [(1.0, 0.0, 0.0, 0.0)])

    assert run_main(monkeypatch, tmp_path / "scene.usda") == 0

    names, rows = read_binary_ply(tmp_path / "scene.ply")
    row = dict(zip(names, rows[0]))
    assert (row["x"], row["y"], row["z"]) == pytest.approx((1.0, -2.0, -3.0), abs=1e-6)
    # The splat turns with the scene: its local Y axis now points down.
    orientation = Gf.Quatd(row["rot_0"], row["rot_1"], row["rot_2"], row["rot_3"])
    local_y_axis = Gf.Rotation(orientation).TransformDir(Gf.Vec3d(0.0, 1.0, 0.0))
    assert tuple(local_y_axis) == pytest.approx((0.0, -1.0, 0.0), abs=1e-6)
    # PLY stores log scales and logit opacities.
    assert row["opacity"] == pytest.approx(0.0, abs=1e-6)
    assert row["scale_1"] == pytest.approx(0.6931472, abs=1e-6)


def test_rejects_a_non_uniform_scale(tmp_path, monkeypatch, capsys):
    from pxr import Gf, UsdGeom

    stage, splat = define_y_up_splat(tmp_path / "stretched.usda", [(0.0, 0.0, 0.0)], [(1.0, 0.0, 0.0, 0.0)])
    UsdGeom.Xformable(splat).AddScaleOp().Set(Gf.Vec3f(1.0, 2.0, 1.0))
    stage.Save()

    assert run_main(monkeypatch, tmp_path / "stretched.usda") == 1
    assert "non-uniform scale" in capsys.readouterr().out
    assert not (tmp_path / "stretched.ply").exists()


def test_rejects_a_stage_without_gaussian_splats(tmp_path, monkeypatch, capsys):
    from pxr import Usd, UsdGeom

    stage = Usd.Stage.CreateNew(str(tmp_path / "cube.usda"))
    UsdGeom.Cube.Define(stage, "/Cube")
    stage.Save()

    assert run_main(monkeypatch, tmp_path / "cube.usda") == 1
    assert "no ParticleField3DGaussianSplat" in capsys.readouterr().out


def test_export_ends_with_the_crate_note_of_the_stage_layers(tmp_path, monkeypatch, capsys):
    from pxr import Usd, UsdGeom

    stage = Usd.Stage.CreateNew(str(tmp_path / "cube.usda"))
    UsdGeom.Cube.Define(stage, "/Cube")
    stage.Save()
    monkeypatch.setattr(UsdGaussianSplat.UsdCrateCheck, "print_deprecated_crate_note",
                        lambda layer_paths: print("NOTE %s" % [os.path.basename(path) for path in layer_paths]))

    run_main(monkeypatch, tmp_path / "cube.usda")

    output = capsys.readouterr().out
    assert "NOTE ['cube.usda']" in output
    assert output.index("Error:") < output.index("NOTE")


# ---------------------------------------------------------------------------
# Fast PLY reader: same result as the OpenUSD converter
# ---------------------------------------------------------------------------

STRUCT_CODES = {"float": "f", "double": "d", "uchar": "B", "int": "i"}


def write_typed_ply(path, properties, rows, big_endian=False):
    """Write a binary PLY with typed vertex properties [(type, name), ...]."""
    byte_order = ">" if big_endian else "<"
    row_format = byte_order + "".join(STRUCT_CODES[kind] for kind, _ in properties)
    header = ["ply", "format binary_%s_endian 1.0" % ("big" if big_endian else "little"),
              "element vertex %d" % len(rows)]
    header += ["property %s %s" % (kind, name) for kind, name in properties]
    header.append("end_header")
    with open(path, "wb") as ply_file:
        ply_file.write(("\n".join(header) + "\n").encode("ascii"))
        for row in rows:
            ply_file.write(struct.pack(row_format, *row))


def make_degree_three_splats(count):
    """Return (properties, rows): SH degree 3, a normal, an extra uchar, one zero quaternion."""
    import random

    generator = random.Random(7)
    properties = [("float", n) for n in ("x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2")]
    properties += [("float", "f_rest_%d" % i) for i in range(45)]
    properties += [("float", n) for n in ("opacity", "scale_0", "scale_1", "scale_2")]
    properties += [("uchar", "flags")]
    properties += [("double", "rot_0")] + [("float", "rot_%d" % i) for i in (1, 2, 3)]
    rows = []
    for index in range(count):
        values = [generator.uniform(-5.0, 5.0) for _ in range(len(properties) - 5)]
        quaternion = [0.0, 0.0, 0.0, 0.0] if index == 3 else [generator.uniform(-1.0, 1.0) for _ in range(4)]
        rows.append(tuple(values) + (index % 256,) + tuple(quaternion))
    return properties, rows


def read_splat_attributes(usd_path):
    """Read the converted attributes as plain lists for comparison."""
    from pxr import Usd, UsdGeom, UsdVol

    stage = Usd.Stage.Open(str(usd_path))
    splat = UsdVol.ParticleField3DGaussianSplat(stage.GetDefaultPrim())
    sh_attribute = splat.GetRadianceSphericalHarmonicsCoefficientsAttr()
    return {
        "positions": [tuple(v) for v in splat.GetPositionsAttr().Get()],
        "scales": [tuple(v) for v in splat.GetScalesAttr().Get()],
        "orientations": [(q.GetReal(),) + tuple(q.GetImaginary()) for q in splat.GetOrientationsAttr().Get()],
        "opacities": list(splat.GetOpacitiesAttr().Get()),
        "sh": [tuple(v) for v in sh_attribute.Get()],
        "sh_element_size": UsdGeom.Primvar(sh_attribute).GetElementSize(),
        "sh_degree": splat.GetRadianceSphericalHarmonicsDegreeAttr().Get(),
        "extent": [tuple(v) for v in splat.GetExtentAttr().Get()],
        "up_axis": UsdGeom.GetStageUpAxis(stage),
    }


def flatten(values):
    return [component for value in values for component in value]


def test_fast_reader_matches_the_openusd_converter(tmp_path):
    import py3dgsPlyToUsd

    properties, rows = make_degree_three_splats(40)
    write_typed_ply(tmp_path / "splats.ply", properties, rows)

    UsdGaussianSplat.convert_ply_to_usd(str(tmp_path / "splats.ply"), str(tmp_path / "ours.usdc"), "splats")
    py3dgsPlyToUsd.convertPlyUSD(str(tmp_path / "splats.ply"), str(tmp_path / "openusd.usdc"), "splats")

    ours, reference = read_splat_attributes(tmp_path / "ours.usdc"), read_splat_attributes(tmp_path / "openusd.usdc")
    for key in ("sh_element_size", "sh_degree", "up_axis"):
        assert ours[key] == reference[key], key
    assert ours["opacities"] == pytest.approx(reference["opacities"], rel=1e-6)
    for key in ("positions", "scales", "orientations", "sh", "extent"):
        assert flatten(ours[key]) == pytest.approx(flatten(reference[key]), rel=1e-6, abs=1e-6), key


def test_fast_reader_reads_big_endian_files_like_little_endian_ones(tmp_path):
    properties, rows = make_degree_three_splats(5)
    write_typed_ply(tmp_path / "little.ply", properties, rows)
    write_typed_ply(tmp_path / "big.ply", properties, rows, big_endian=True)

    UsdGaussianSplat.convert_ply_to_usd(str(tmp_path / "little.ply"), str(tmp_path / "little.usdc"), "splats")
    UsdGaussianSplat.convert_ply_to_usd(str(tmp_path / "big.ply"), str(tmp_path / "big.usdc"), "splats")

    assert read_splat_attributes(tmp_path / "big.usdc") == read_splat_attributes(tmp_path / "little.usdc")
