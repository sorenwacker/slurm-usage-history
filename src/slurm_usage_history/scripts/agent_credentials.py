"""How the cluster agent obtains, stores and sends its keys.

Login nodes are shared: any user can read another user's command-line arguments
from the process list, and a file is readable by others between its creation
and a later chmod. Keys therefore come from the environment or a hidden prompt,
config files are created private, and keys are only sent over HTTPS.
"""

import getpass
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

DEPLOY_KEY_VARIABLE = "SLURM_DASHBOARD_DEPLOY_KEY"
API_KEY_VARIABLE = "SLURM_DASHBOARD_API_KEY"

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def read_secret(variable: str, prompt: str) -> str:
    """The value of ``variable``, or what the user types at a hidden prompt when it is unset or empty.

    Raises:
        ValueError: If neither source yields a value
    """
    value = os.environ.get(variable) or getpass.getpass(prompt)
    if not value.strip():
        msg = f"No key given: set {variable} or enter it at the prompt"
        raise ValueError(msg)
    return value.strip()


def require_secure_url(url: str) -> None:
    """Refuse a dashboard URL over which the agent's key would travel unencrypted.

    Raises:
        ValueError: If the scheme is not https, unless http points at a loopback host
    """
    parts = urlsplit(url)
    if parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOOPBACK_HOSTS):
        return
    msg = f"Dashboard URL must use https (http is accepted only for localhost): {url}"
    raise ValueError(msg)


def write_private_json(path: Path, data: dict) -> None:
    """Write ``data`` to ``path`` through a file that is mode 0600 from its creation.

    The file is written beside ``path`` and renamed over it, so an existing file
    with broader permissions never receives the key.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    # mkstemp creates the file with mode 0600 regardless of the umask
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
