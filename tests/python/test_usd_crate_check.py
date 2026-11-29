# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
"""Tests for UsdCrateCheck.py (deprecated crate note) and UsdUpdateCrate.py."""

import io
import os
import sys

import UsdCrateCheck
import UsdUpdateCrate


def write_crate_header(path, version):
    """Write a file that starts like a crate file of the given version."""
    with open(path, "wb") as crate_file:
        crate_file.write(b"PXR-USDC" + bytes(version) + b"\0" * 32)


def test_silences_the_per_file_warning_and_the_env_setting_banner(monkeypatch):
    monkeypatch.delenv("PXR_USDC_EMIT_DEPRECATION_WARNINGS", raising=False)
    monkeypatch.delenv("TF_ENV_SETTING_ALERTS_ENABLED", raising=False)

    UsdCrateCheck.silence_crate_warnings()

    assert os.environ["PXR_USDC_EMIT_DEPRECATION_WARNINGS"] == "0"
    assert os.environ["TF_ENV_SETTING_ALERTS_ENABLED"] == "0"


def test_finds_only_crate_files_older_than_0_8_0(tmp_path):
    old_path, new_path, text_path = tmp_path / "old.usd", tmp_path / "new.usdc", tmp_path / "text.usda"
    write_crate_header(old_path, (0, 7, 0))
    write_crate_header(new_path, (0, 8, 0))
    text_path.write_text("#usda 1.0\n")

    found = UsdCrateCheck.find_deprecated_crate_files([str(old_path), str(new_path), str(text_path),
                                                       str(tmp_path / "missing.usd"), "pkg.usdz[inner.usdc]"])

    assert found == [(str(old_path), (0, 7, 0))]


def test_collects_the_layers_of_a_stage_payloads_included(tmp_path):
    from pxr import Sdf, Usd

    payload_layer = Sdf.Layer.CreateNew(str(tmp_path / "geom.usda"))
    Sdf.CreatePrimInLayer(payload_layer, "/Geom")
    payload_layer.defaultPrim = "Geom"
    payload_layer.Save()
    stage = Usd.Stage.CreateNew(str(tmp_path / "root.usda"))
    stage.DefinePrim("/Root").GetPayloads().AddPayload("./geom.usda")
    stage.GetRootLayer().Save()

    paths = UsdCrateCheck.collect_layer_paths(str(tmp_path / "root.usda"))

    assert sorted(os.path.basename(p) for p in paths) == ["geom.usda", "root.usda"]


def test_prints_one_note_line_only_when_old_crate_files_are_used(tmp_path, capsys):
    write_crate_header(tmp_path / "a.usd", (0, 7, 0))
    write_crate_header(tmp_path / "b.usd", (0, 7, 0))

    UsdCrateCheck.print_deprecated_crate_note([str(tmp_path / "a.usd"), str(tmp_path / "b.usd")])
    UsdCrateCheck.print_deprecated_crate_note([])

    output = capsys.readouterr().out
    assert output.count("Note:") == 1
    assert "2 layers use the deprecated crate format" in output
    assert "Update Crate Version" in output


def test_counts_a_layer_shared_by_two_stages_once(tmp_path, capsys):
    write_crate_header(tmp_path / "shared.usd", (0, 7, 0))
    shared_path = str(tmp_path / "shared.usd")

    # Diff collects the layers of both stages: the same file can come back
    # twice, with a different case on Windows.
    UsdCrateCheck.print_deprecated_crate_note([shared_path, shared_path.upper()
                                               if os.name == "nt" else shared_path])

    assert "1 layer uses the deprecated crate format" in capsys.readouterr().out


def test_update_crate_asks_before_touching_files(tmp_path, monkeypatch, capsys):
    write_crate_header(tmp_path / "old.usd", (0, 7, 0))
    monkeypatch.setattr(UsdCrateCheck, "collect_layer_paths", lambda path: [str(tmp_path / "old.usd")])
    calls = []
    monkeypatch.setattr(UsdUpdateCrate.subprocess, "call", lambda command: calls.append(command) or 0)
    monkeypatch.setattr(sys, "stdin", io.StringIO("n\n"))
    monkeypatch.setattr(sys, "argv", ["UsdUpdateCrate.py", "usdupdatecrate", str(tmp_path / "old.usd")])

    assert UsdUpdateCrate.main() == 0

    assert calls == []
    assert "Nothing was changed" in capsys.readouterr().out


def test_update_crate_runs_usdupdatecrate_on_the_old_files_only(tmp_path, monkeypatch):
    write_crate_header(tmp_path / "old.usd", (0, 7, 0))
    write_crate_header(tmp_path / "new.usd", (0, 10, 0))
    monkeypatch.setattr(UsdCrateCheck, "collect_layer_paths",
                        lambda path: [str(tmp_path / "old.usd"), str(tmp_path / "new.usd")])
    work_lists = []

    def fake_call(command):
        # Read the work list while it still exists.
        work_list_path = command[command.index("--fromWorkList") + 1]
        with open(work_list_path) as work_list:
            work_lists.append([line.strip() for line in work_list if line.strip()])
        assert command[:2] == [sys.executable, "usdupdatecrate"]
        assert "--update" in command
        return 0

    monkeypatch.setattr(UsdUpdateCrate.subprocess, "call", fake_call)
    monkeypatch.setattr(sys, "stdin", io.StringIO("y\n"))
    monkeypatch.setattr(sys, "argv", ["UsdUpdateCrate.py", "usdupdatecrate", str(tmp_path / "old.usd")])

    assert UsdUpdateCrate.main() == 0

    assert work_lists == [[str(tmp_path / "old.usd")]]


def test_update_crate_reports_when_everything_is_up_to_date(tmp_path, monkeypatch, capsys):
    write_crate_header(tmp_path / "new.usd", (0, 10, 0))
    monkeypatch.setattr(UsdCrateCheck, "collect_layer_paths", lambda path: [str(tmp_path / "new.usd")])
    monkeypatch.setattr(sys, "argv", ["UsdUpdateCrate.py", "usdupdatecrate", str(tmp_path / "new.usd")])

    assert UsdUpdateCrate.main() == 0
    assert "up to date" in capsys.readouterr().out
