"""Saving a results file so that an interruption cannot destroy the one it replaces."""

import contextlib
import json
import os


def save_json(path: str, data, **dump_options) -> None:
    """Write `data` at `path` whole or not at all.

    Opening the file itself for writing empties it first, and an episode is
    paid data no read mode can rebuild. The part-written name does not end in
    .json, so nothing that looks for results finds it."""
    partial = f"{path}.tmp"
    try:
        with open(partial, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, **dump_options)
        os.replace(partial, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(partial)
        raise
