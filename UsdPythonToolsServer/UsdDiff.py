# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
#
# Wrapper for usddiff. Patches Tf.ErrorException for CP1252 safety then
# delegates to the usddiff script found in the USD SDK.
# argv layout: [script.py, usddiff_path, file1.usd, file2.usd]

from __future__ import print_function
import sys
import os

os.environ.pop('PXR_PLUGINPATH_NAME', None)

# Extracted beside this script: one crate note instead of a warning per layer.
import UsdCrateCheck  # noqa: E402

UsdCrateCheck.silence_crate_warnings()


def main():
    if len(sys.argv) < 4:
        print("Usage: UsdDiff.py <usddiff_path> <file1.usd> <file2.usd>")
        return 1

    usddiff_path, file1, file2 = sys.argv[1], sys.argv[2], sys.argv[3]

    try:
        from pxr import Tf
        _orig = Tf.ErrorException.__str__

        def _safe(self):
            try:
                return _orig(self)
            except UnicodeDecodeError as e:
                try:
                    return bytes(e.object).decode('cp1252', errors='replace')
                except Exception:
                    return 'Tf.ErrorException (message undecodable)'
            except UnicodeEncodeError:
                return 'Tf.ErrorException (message undecodable)'

        Tf.ErrorException.__str__ = _safe
    except Exception:
        pass

    print("USD Diff")
    print("=" * 72)
    print("File 1: %s" % file1)
    print("File 2: %s" % file2)
    print()

    try:
        import importlib.util
        from importlib.machinery import SourceFileLoader
        # usddiff has no .py extension, so spec_from_file_location cannot
        # pick a loader: name the source loader explicitly. The module runs
        # as __main__ so the script's command line entry point executes.
        spec = importlib.util.spec_from_loader("__main__", SourceFileLoader("__main__", usddiff_path))
        mod = importlib.util.module_from_spec(spec)
        sys.argv = ["usddiff", file1, file2]
        spec.loader.exec_module(mod)
        exit_code = 0
    except SystemExit as e:
        exit_code = e.code if isinstance(e.code, int) else 0
    except Exception as e:
        print("Error: %s" % str(e))
        return 1
    UsdCrateCheck.print_deprecated_crate_note(
        UsdCrateCheck.collect_layer_paths(file1) + UsdCrateCheck.collect_layer_paths(file2))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
