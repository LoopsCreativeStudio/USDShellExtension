# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
"""Tests for UsdView.py: how usdview runs the USD tools of its Composition menu."""

import ast
import os

from conftest import REPO_ROOT

USD_VIEW_SCRIPT = os.path.join(REPO_ROOT, "UsdPythonToolsServer", "UsdView.py")


def load_function(function_name):
    """Return one function of UsdView.py without running the script

    Importing UsdView.py would launch usdview: compile only the named function.
    """
    with open(USD_VIEW_SCRIPT, encoding="utf-8") as script_file:
        tree = ast.parse(script_file.read())
    function_node = next(node for node in tree.body
                         if isinstance(node, ast.FunctionDef) and node.name == function_name)
    namespace = {"os": os}
    exec(compile(ast.Module(body=[function_node], type_ignores=[]), USD_VIEW_SCRIPT, "exec"), namespace)
    return namespace[function_name]


def test_runs_an_extensionless_tool_script_with_python(tmp_path):
    resolve = load_function("resolve_spawned_usd_command")
    usdedit_path = str(tmp_path / "usdedit")

    command = resolve("usdedit", [usdedit_path], str(tmp_path / "UsdView.py"), "pythonw.exe")

    assert command == ["pythonw.exe", usdedit_path]


def test_runs_usdview_through_this_wrapper_while_it_exists(tmp_path):
    resolve = load_function("resolve_spawned_usd_command")
    usdview_path = str(tmp_path / "usdview")
    wrapper_path = tmp_path / "UsdView.py"
    wrapper_path.write_text("")

    command = resolve("usdview", [usdview_path], str(wrapper_path), "pythonw.exe")

    assert command == ["pythonw.exe", str(wrapper_path), usdview_path]


def test_runs_usdview_directly_once_the_extracted_wrapper_is_gone(tmp_path):
    # The server deletes its extracted scripts when it exits.
    resolve = load_function("resolve_spawned_usd_command")
    usdview_path = str(tmp_path / "usdview")

    command = resolve("usdview", [usdview_path], str(tmp_path / "deleted.py"), "pythonw.exe")

    assert command == ["pythonw.exe", usdview_path]


def test_keeps_executables_and_missing_tools_unchanged(tmp_path):
    resolve = load_function("resolve_spawned_usd_command")
    usdcat_path = str(tmp_path / "usdcat.exe")

    assert resolve("usdcat", [usdcat_path], "UsdView.py", "pythonw.exe") == [usdcat_path]
    assert resolve("usdcat", ["python.exe", "usdcat"], "UsdView.py", "pythonw.exe") == ["python.exe", "usdcat"]
    assert resolve("usdview", None, "UsdView.py", "pythonw.exe") is None


def test_sets_the_renderer_before_the_file_argument():
    with_renderer = load_function("with_renderer")

    assert with_renderer(["usdview", "scene.usdc"], "HdParticleFieldRendererPlugin") == [
        "usdview", "--renderer", "HdParticleFieldRendererPlugin", "scene.usdc"]


def test_replaces_the_renderer_of_the_ini_file():
    with_renderer = load_function("with_renderer")

    assert with_renderer(["usdview", "--renderer", "GL", "scene.usdc"], "HdParticleFieldRendererPlugin") == [
        "usdview", "--renderer", "HdParticleFieldRendererPlugin", "scene.usdc"]


def function_source(script_path, function_name):
    """Return the source of one top-level function of a script."""
    with open(script_path, encoding="utf-8") as script_file:
        source = script_file.read()
    function_node = next(node for node in ast.parse(source).body
                         if isinstance(node, ast.FunctionDef) and node.name == function_name)
    return ast.get_source_segment(source, function_node)


def test_every_copy_of_the_splat_renderer_rule_is_the_same():
    # The preview script runs from a resource and cannot import a shared
    # module: UsdView.py and UsdPreviewHandlerPython.py carry a copy of the
    # rule tested in test_usd_thumbnail.py.
    reference = function_source(os.path.join(REPO_ROOT, "UsdPythonToolsServer", "UsdThumbnail.py"),
                                "splat_renderer_for_stage")
    for script in (USD_VIEW_SCRIPT, os.path.join(REPO_ROOT, "UsdPreviewHandlerServer", "UsdPreviewHandlerPython.py")):
        assert function_source(script, "splat_renderer_for_stage") == reference, script
