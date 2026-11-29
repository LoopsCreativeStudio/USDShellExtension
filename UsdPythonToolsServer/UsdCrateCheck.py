# USD Shell Extension - Copyright (C) 2025 Loops Creative Studio
# Licensed under the MIT License. See LICENSE.txt for details.
#
# Shared by the console scripts (extracted beside each of them): OpenUSD 26
# prints one deprecation warning per crate file older than 0.8.0, which
# drowns the report on assets made of many layers (KitchenSet). The scripts
# silence that warning and print one summary line instead.

import os

# Crate files start with this magic, then the version (major, minor, patch).
CRATE_MAGIC = b'PXR-USDC'
# Crate versions below this one are deprecated (same default as usdupdatecrate).
OLDEST_SUPPORTED_CRATE_VERSION = (0, 8, 0)


def silence_crate_warnings():
    """Turn off the per-file crate deprecation warning; call before importing pxr."""
    os.environ['PXR_USDC_EMIT_DEPRECATION_WARNINGS'] = '0'
    # Without this, Tf prints a banner because an env setting was changed.
    os.environ['TF_ENV_SETTING_ALERTS_ENABLED'] = '0'


def read_crate_version(file_path):
    """Read the crate version from the header of a file

    Args:
        file_path (str): Path of the file.

    Returns:
        tuple: (major, minor, patch), or None when the file is not a crate file
            or cannot be read.
    """
    try:
        with open(file_path, 'rb') as crate_file:
            header = crate_file.read(len(CRATE_MAGIC) + 3)
    except OSError:
        return None
    if len(header) != len(CRATE_MAGIC) + 3 or not header.startswith(CRATE_MAGIC):
        return None
    return tuple(header[len(CRATE_MAGIC):])


def find_deprecated_crate_files(file_paths):
    """Return the crate files older than OLDEST_SUPPORTED_CRATE_VERSION

    Args:
        file_paths (list): Paths of layer files. Layers inside a package
            ("a.usdz[b.usdc]") are skipped.

    Returns:
        list: (path, version) of each deprecated crate file, in input order.
    """
    deprecated = []
    for file_path in file_paths:
        if '[' in file_path:
            continue
        version = read_crate_version(file_path)
        if version is not None and version < OLDEST_SUPPORTED_CRATE_VERSION:
            deprecated.append((file_path, version))
    return deprecated


def get_stage_layer_paths(stage):
    """Return the real paths of every layer a stage uses (anonymous ones excluded)."""
    return [layer.realPath for layer in stage.GetUsedLayers() if layer.realPath]


def collect_layer_paths(usd_path):
    """Open a stage with its payloads and return the paths of its layers

    Args:
        usd_path (str): Path of the root layer.

    Returns:
        list: Real paths of the used layers; just usd_path if the stage
            cannot be opened.
    """
    from pxr import Usd

    try:
        return get_stage_layer_paths(Usd.Stage.Open(usd_path, Usd.Stage.LoadAll))
    except Exception:
        return [usd_path]


def print_deprecated_crate_note(layer_paths):
    """Print one note line when some of the layers are deprecated crate files

    Args:
        layer_paths (list): Paths of the layers the tool read; a layer listed
            twice (Diff reads two stages that share assets) counts once.
    """
    unique_paths = list({os.path.normcase(os.path.abspath(path)): path for path in layer_paths}.values())
    deprecated = find_deprecated_crate_files(unique_paths)
    if not deprecated:
        return
    count_text = '1 layer uses' if len(deprecated) == 1 else '%d layers use' % len(deprecated)
    print()
    print("Note: %s the deprecated crate format, which future USD versions will not read. "
          "Upgrade with Convert to... > Update Crate Version." % count_text)
