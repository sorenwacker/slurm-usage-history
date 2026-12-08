"""JSON database of clusters, their key hashes, submission statistics and the admin email list.

Losing or corrupting this file invalidates every agent's key, so every change is a locked
read-modify-write that replaces the file atomically (see docs/user-guide/configuration.md).
"""

import fcntl
import hashlib
import hmac
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from slurm_usage_history.private_file import write_private_json

from ..core.admin_auth import generate_api_key
from ..core.clock import parse_utc, utc_now

PREFIX_LENGTH = 8


class ClusterDBError(RuntimeError):
    """The cluster database exists but cannot be read; it is never treated as empty."""


class ClusterArchivedError(ValueError):
    """The change needs a cluster that is not archived, or, for a restore, one that is."""


def default_cluster_db_path() -> Path:
    """CLUSTER_DB_PATH from settings, or data/clusters.json in the checkout, independent of the working directory."""
    from ..core.config import get_settings

    configured = get_settings().cluster_db_path
    if configured:
        return Path(configured).expanduser()
    return Path(__file__).parents[3] / "data" / "clusters.json"


def hash_api_key(api_key: str) -> str:
    """Keys are 32 random bytes, so an unsalted SHA-256 is enough to make the stored value useless."""
    return hashlib.sha256(api_key.encode()).hexdigest()


def _store_api_key(cluster: dict, api_key: str) -> None:
    cluster["api_key_hash"] = hash_api_key(api_key)
    cluster["api_key_prefix"] = api_key[:PREFIX_LENGTH]
    cluster.pop("api_key", None)


ARCHIVED_REMOVES = (
    "api_key",
    "api_key_hash",
    "api_key_prefix",
    "deploy_key",
    "deploy_key_hash",
    "deploy_key_created",
    "deploy_key_expires_at",
    "deploy_key_used",
    "deploy_key_used_at",
    "deploy_key_used_from_ip",
)


def _refuse_archived(cluster: dict) -> None:
    if cluster.get("archived", False):
        msg = f"Cluster '{cluster['name']}' is archived; restore it first"
        raise ClusterArchivedError(msg)


def _hash_plaintext_deploy_key(cluster: dict) -> bool:
    """Replace a plaintext ``deploy_key`` written by an earlier version with its hash; True if one was replaced."""
    plaintext = cluster.pop("deploy_key", None)
    if plaintext is None:
        return False
    cluster["deploy_key_hash"] = hash_api_key(plaintext)
    return True


class ClusterDB:
    """JSON database of clusters; see the module docstring for how it is written."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.lock_path = self.db_path.with_name(self.db_path.name + ".lock")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._hash_plaintext_keys()

    @contextmanager
    def _transaction(self) -> Iterator[dict]:
        """Yield the database for changes and write it back, holding a lock all worker processes share."""
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            db = self._read_db()
            yield db
            write_private_json(self.db_path, db, default=str)
        finally:
            os.close(fd)  # closing releases the lock

    def _hash_plaintext_keys(self):
        """Remove plaintext API and deploy keys left by earlier versions, so the file never holds a usable one.

        Runs for every cluster, active or not: migrating on use would skip inactive clusters and idle agents.
        """
        with self._transaction() as db:
            for cluster in db["clusters"].values():
                _hash_plaintext_deploy_key(cluster)
                if cluster.get("api_key"):
                    _store_api_key(cluster, cluster["api_key"])

    def _read_db(self) -> dict:
        """The database, or an empty one if the file does not exist yet.

        Raises:
            ClusterDBError: If the file exists but is not a valid database
        """
        try:
            text = self.db_path.read_text()
        except FileNotFoundError:
            return {"clusters": {}, "stats": {}}
        try:
            db = json.loads(text)
        except json.JSONDecodeError as e:
            msg = f"{self.db_path} is not valid JSON ({e}); restore it from backup"
            raise ClusterDBError(msg) from e
        if not isinstance(db, dict) or not isinstance(db.get("clusters"), dict):
            msg = f"{self.db_path} has no clusters table; restore it from backup"
            raise ClusterDBError(msg)
        db.setdefault("stats", {})
        return db

    def create_cluster(
        self,
        name: str,
        description: str | None = None,
        contact_email: str | None = None,
        location: str | None = None,
    ) -> dict:
        """Create a new cluster and generate API key."""
        with self._transaction() as db:
            # Check if cluster name already exists
            for cluster in db["clusters"].values():
                if cluster["name"] == name:
                    msg = f"Cluster with name '{name}' already exists"
                    raise ValueError(msg)

            cluster_id = str(uuid4())
            api_key = generate_api_key()
            now = utc_now()

            cluster = {
                "id": cluster_id,
                "name": name,
                "description": description,
                "contact_email": contact_email,
                "location": location,
                "api_key_created": now.isoformat(),
                "active": True,
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }

            _store_api_key(cluster, api_key)
            db["clusters"][cluster_id] = cluster

            # Initialize stats
            db["stats"][cluster_id] = {
                "last_submission": None,
                "total_jobs_submitted": 0,
            }

            return {**cluster, "api_key": api_key}

    def get_cluster(self, cluster_id: str) -> dict | None:
        """Get cluster by ID."""
        db = self._read_db()
        cluster = db["clusters"].get(cluster_id)

        if cluster:
            # Merge with stats
            stats = db["stats"].get(cluster_id, {})
            cluster["last_submission"] = stats.get("last_submission")
            cluster["total_jobs_submitted"] = stats.get("total_jobs_submitted", 0)

        return cluster

    def get_cluster_by_name(self, name: str) -> dict | None:
        """Get cluster by name."""
        db = self._read_db()
        for cluster in db["clusters"].values():
            if cluster["name"] == name:
                cluster_id = cluster["id"]
                stats = db["stats"].get(cluster_id, {})
                cluster["last_submission"] = stats.get("last_submission")
                cluster["total_jobs_submitted"] = stats.get("total_jobs_submitted", 0)
                return cluster
        return None

    def get_all_clusters(self) -> list[dict]:
        """Get all clusters."""
        db = self._read_db()
        clusters = []

        for cluster_id, cluster in db["clusters"].items():
            stats = db["stats"].get(cluster_id, {})
            cluster["last_submission"] = stats.get("last_submission")
            cluster["total_jobs_submitted"] = stats.get("total_jobs_submitted", 0)
            clusters.append(cluster)

        return sorted(clusters, key=lambda x: x["created_at"], reverse=True)

    def update_cluster(
        self,
        cluster_id: str,
        description: str | None = None,
        contact_email: str | None = None,
        location: str | None = None,
        active: bool | None = None,
    ) -> dict | None:
        """Update cluster information."""
        with self._transaction() as db:
            if cluster_id not in db["clusters"]:
                return None

            cluster = db["clusters"][cluster_id]

            if description is not None:
                cluster["description"] = description
            if contact_email is not None:
                cluster["contact_email"] = contact_email
            if location is not None:
                cluster["location"] = location
            if active is not None:
                _refuse_archived(cluster)
                cluster["active"] = active

            cluster["updated_at"] = utc_now().isoformat()

        return self.get_cluster(cluster_id)

    def archive_cluster(self, cluster_id: str) -> dict | None:
        """Archive a decommissioned cluster: delete its API key hash and deploy key, keep its history visible.

        Returns:
            The archived cluster, or None if the ID is unknown

        Raises:
            ClusterArchivedError: If the cluster is already archived
        """
        with self._transaction() as db:
            cluster = db["clusters"].get(cluster_id)
            if cluster is None:
                return None
            _refuse_archived(cluster)
            for field in ARCHIVED_REMOVES:
                cluster.pop(field, None)
            cluster["archived"] = True
            cluster["active"] = False
            cluster["updated_at"] = utc_now().isoformat()
        return self.get_cluster(cluster_id)

    def restore_cluster(self, cluster_id: str) -> dict | None:
        """Make an archived cluster active again, without a key; a deploy key gives it a new one.

        Returns:
            The restored cluster, or None if the ID is unknown

        Raises:
            ClusterArchivedError: If the cluster is not archived
        """
        with self._transaction() as db:
            cluster = db["clusters"].get(cluster_id)
            if cluster is None:
                return None
            if not cluster.get("archived", False):
                msg = f"Cluster '{cluster['name']}' is not archived"
                raise ClusterArchivedError(msg)
            cluster["archived"] = False
            cluster["active"] = True
            cluster["updated_at"] = utc_now().isoformat()
        return self.get_cluster(cluster_id)

    def delete_cluster(self, cluster_id: str) -> bool:
        """Delete a cluster."""
        with self._transaction() as db:
            if cluster_id not in db["clusters"]:
                return False

            del db["clusters"][cluster_id]
            if cluster_id in db["stats"]:
                del db["stats"][cluster_id]
            if db.get("default_cluster") == cluster_id:
                del db["default_cluster"]

            return True

    def rotate_api_key(self, cluster_id: str) -> str | None:
        """Generate a new API key for a cluster."""
        with self._transaction() as db:
            if cluster_id not in db["clusters"]:
                return None

            _refuse_archived(db["clusters"][cluster_id])
            new_api_key = generate_api_key()
            _store_api_key(db["clusters"][cluster_id], new_api_key)
            db["clusters"][cluster_id]["api_key_created"] = utc_now().isoformat()
            db["clusters"][cluster_id]["updated_at"] = utc_now().isoformat()

            return new_api_key

    def verify_api_key(self, api_key: str) -> str | None:
        """Return the active cluster name for a key, or None."""
        db = self._read_db()
        key_hash = hash_api_key(api_key)
        for cluster in db["clusters"].values():
            if not cluster.get("active", True):
                continue
            if hmac.compare_digest(cluster.get("api_key_hash", ""), key_hash):
                return cluster["name"]
        return None

    def has_active_api_keys(self) -> bool:
        """Whether any active cluster has a key configured."""
        db = self._read_db()
        return any(c.get("active", True) and c.get("api_key_hash") for c in db["clusters"].values())

    def visible_cluster_names(self) -> set[str] | None:
        """Names of the clusters the dashboard shows: active and archived ones.

        Returns:
            The names, or None when no cluster is registered (then nothing is filtered)
        """
        clusters = self._read_db()["clusters"].values()
        if not clusters:
            return None
        return {c["name"] for c in clusters if c.get("active", True) or c.get("archived", False)}

    def archived_cluster_names(self) -> set[str]:
        """Names of the archived clusters."""
        return {c["name"] for c in self._read_db()["clusters"].values() if c.get("archived", False)}

    def set_default_cluster(self, cluster_id: str | None) -> bool:
        """Make a cluster the one the dashboard opens on, or clear the default with None.

        Returns:
            False if the ID is unknown; the default is then unchanged
        """
        with self._transaction() as db:
            if cluster_id is None:
                db.pop("default_cluster", None)
                return True
            if cluster_id not in db["clusters"]:
                return False
            db["default_cluster"] = cluster_id
            return True

    def default_cluster_id(self) -> str | None:
        """ID of the default cluster set in the admin panel, if any."""
        return self._read_db().get("default_cluster")

    def default_cluster_name(self) -> str | None:
        """Name of the default cluster if the dashboard shows it (active or archived), else None."""
        db = self._read_db()
        cluster = db["clusters"].get(db.get("default_cluster", ""))
        if cluster is None or not (cluster.get("active", True) or cluster.get("archived", False)):
            return None
        return cluster["name"]

    def end_session(self, session_id: str, expires: datetime) -> None:
        """Record a session as ended until it would have expired; entries past their expiry are dropped."""
        with self._transaction() as db:
            ended = db.setdefault("ended_sessions", {})
            now = utc_now()
            for sid, until in list(ended.items()):
                if parse_utc(until) <= now:
                    del ended[sid]
            if expires > now:
                ended[session_id] = expires.isoformat()

    def session_ended(self, session_id: str) -> bool:
        """Whether a session was ended by a logout and has not yet expired."""
        until = self._read_db().get("ended_sessions", {}).get(session_id)
        return until is not None and parse_utc(until) > utc_now()

    def get_admin_emails(self) -> tuple[list[str], list[str]]:
        """The admin and superadmin email lists set in the admin panel; empty when never set."""
        admin_users = self._read_db().get("admin_users", {})
        return admin_users.get("admin_emails", []), admin_users.get("superadmin_emails", [])

    def set_admin_emails(self, admin_emails: list[str], superadmin_emails: list[str]) -> None:
        """Replace the admin and superadmin email lists."""
        with self._transaction() as db:
            db["admin_users"] = {"admin_emails": admin_emails, "superadmin_emails": superadmin_emails}

    def update_submission_stats(self, cluster_name: str, job_count: int):
        """Update submission statistics for a cluster."""
        with self._transaction() as db:
            # Find cluster by name
            cluster_id = None
            for cid, cluster in db["clusters"].items():
                if cluster["name"] == cluster_name:
                    cluster_id = cid
                    break

            if not cluster_id:
                return

            if cluster_id not in db["stats"]:
                db["stats"][cluster_id] = {
                    "last_submission": None,
                    "total_jobs_submitted": 0,
                }

            db["stats"][cluster_id]["last_submission"] = utc_now().isoformat()
            db["stats"][cluster_id]["total_jobs_submitted"] += job_count

    def generate_deploy_key(self, cluster_id: str, expires_days: int = 7) -> str | None:
        """Generate a one-time deployment key for a cluster.

        Args:
            cluster_id: The cluster ID
            expires_days: Number of days until the deploy key expires (default: 7)

        Returns the deploy key or None if cluster not found.
        """
        with self._transaction() as db:
            if cluster_id not in db["clusters"]:
                return None
            _refuse_archived(db["clusters"][cluster_id])

            deploy_key = f"deploy_{generate_api_key()}"
            now = utc_now()
            expires_at = now + timedelta(days=expires_days)

            db["clusters"][cluster_id]["deploy_key_hash"] = hash_api_key(deploy_key)
            db["clusters"][cluster_id]["deploy_key_created"] = now.isoformat()
            db["clusters"][cluster_id]["deploy_key_expires_at"] = expires_at.isoformat()
            db["clusters"][cluster_id]["deploy_key_used"] = False
            db["clusters"][cluster_id]["deploy_key_used_at"] = None
            db["clusters"][cluster_id]["deploy_key_used_from_ip"] = None
            db["clusters"][cluster_id]["updated_at"] = now.isoformat()

            return deploy_key

    def exchange_deploy_key(self, deploy_key: str, client_ip: str | None = None) -> dict | None:
        """Exchange a deploy key for a freshly issued API key.

        Keys are stored hashed, so the exchange rotates the cluster's key and
        returns the new plaintext once. Invalidates the deploy key and records the IP.

        Args:
            deploy_key: The deploy key to exchange
            client_ip: IP address of the client making the request
        """
        with self._transaction() as db:
            key_hash = hash_api_key(deploy_key)
            cluster_id = None
            for cid, cluster in db["clusters"].items():
                if hmac.compare_digest(cluster.get("deploy_key_hash", ""), key_hash):
                    cluster_id = cid
                    break

            if not cluster_id:
                return None

            cluster = db["clusters"][cluster_id]

            # Check if deploy key was already used
            if cluster.get("deploy_key_used", False):
                return None

            # Check if deploy key has expired
            expires_at = cluster.get("deploy_key_expires_at")
            if expires_at and utc_now() > parse_utc(expires_at):
                return None

            api_key = generate_api_key()
            _store_api_key(db["clusters"][cluster_id], api_key)
            db["clusters"][cluster_id]["api_key_created"] = utc_now().isoformat()

            # Mark deploy key as used
            db["clusters"][cluster_id]["deploy_key_used"] = True
            db["clusters"][cluster_id]["deploy_key_used_at"] = utc_now().isoformat()
            db["clusters"][cluster_id]["deploy_key_used_from_ip"] = client_ip
            db["clusters"][cluster_id]["updated_at"] = utc_now().isoformat()

            return {
                "cluster_id": cluster_id,
                "cluster_name": cluster["name"],
                "api_key": api_key,
            }


# Singleton instance
_cluster_db = None


def get_cluster_db() -> ClusterDB:
    """Get singleton instance of cluster database."""
    global _cluster_db
    if _cluster_db is None:
        _cluster_db = ClusterDB(default_cluster_db_path())
    return _cluster_db
