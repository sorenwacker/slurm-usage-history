"""Writing JSON that holds keys: private from creation, and never half-written."""

import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any


def write_private_json(path: Path, data: dict, default: Callable[[Any], Any] | None = None) -> None:
    """Write ``data`` to ``path`` through a file that is mode 0600 from its creation.

    The file is written beside ``path`` and renamed over it, so a crash or a full disk
    leaves the previous file intact, and an existing file with broader permissions
    never receives the content.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    # mkstemp creates the file with mode 0600 regardless of the umask
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2, default=default)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
