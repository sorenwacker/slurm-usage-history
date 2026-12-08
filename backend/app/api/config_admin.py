"""Configuration admin API endpoints for YAML cluster configuration management."""

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, Depends, HTTPException

from ..config import get_cluster_config, reload_cluster_config
from ..core.admin_auth import get_current_superadmin
from ..core.errors import server_error

router = APIRouter()


def get_config_path() -> Path:
    """Get path to configuration file."""
    config = get_cluster_config()
    return config.config_path


@router.get("/config")
async def get_configuration(_admin: str = Depends(get_current_superadmin)):
    """Get current cluster configuration.

    Returns the complete YAML configuration including all clusters,
    node labels, account labels, and settings.
    """
    try:
        config = get_cluster_config()

        return {
            "clusters": config.config.get("clusters", {}),
            "settings": config.config.get("settings", {}),
        }
    except Exception as e:
        raise server_error(operation="Error loading configuration", error=e) from e


@router.get("/config/{cluster_name}")
async def get_cluster_configuration(cluster_name: str, _admin: str = Depends(get_current_superadmin)):
    """Get configuration for a specific cluster.

    Args:
        cluster_name: Name of the cluster (e.g., "DAIC")

    Returns:
        Cluster configuration including labels and metadata
    """
    try:
        config = get_cluster_config()
        clusters = config.config.get("clusters", {})

        if cluster_name not in clusters:
            raise HTTPException(status_code=404, detail=f"Cluster {cluster_name} not found")

        return clusters[cluster_name]
    except HTTPException:
        raise
    except Exception as e:
        raise server_error(operation="Error loading cluster configuration", error=e) from e


@router.post("/config/reload")
async def reload_configuration(_admin: str = Depends(get_current_superadmin)):
    """Reload configuration from file.

    Useful after manual edits to the YAML file.

    Returns:
        Success message with loaded clusters
    """
    try:
        config = reload_cluster_config()
        clusters = config.get_all_clusters()

        return {
            "status": "success",
            "message": "Configuration reloaded successfully",
            "clusters": clusters,
        }
    except Exception as e:
        raise server_error(operation="Error reloading configuration", error=e) from e


@router.put("/config")
async def update_configuration(config_data: dict[str, Any], _admin: str = Depends(get_current_superadmin)):
    """Update the entire cluster configuration.

    This endpoint allows you to update the complete YAML configuration.
    The configuration will be validated and written to the file.

    Args:
        config_data: Complete configuration object with clusters and settings

    Returns:
        Success message
    """
    try:
        # Validate that we have the required structure
        if "clusters" not in config_data:
            raise HTTPException(status_code=400, detail="Configuration must include 'clusters' key")

        # Get config path
        config_path = get_config_path()

        # Create backup of existing config
        if config_path.exists():
            backup_path = config_path.with_suffix(".yaml.backup")
            import shutil

            shutil.copy2(config_path, backup_path)

        # Write new configuration
        with open(config_path, "w") as f:
            yaml.dump(config_data, f, default_flow_style=False, sort_keys=False, allow_unicode=True)

        # Reload configuration to validate
        reload_cluster_config()

        return {
            "status": "success",
            "message": "Configuration updated successfully",
        }
    except HTTPException:
        raise
    except Exception as e:
        # If there was an error, try to restore from backup
        config_path = get_config_path()
        backup_path = config_path.with_suffix(".yaml.backup")
        if backup_path.exists():
            import shutil

            shutil.copy2(backup_path, config_path)
            reload_cluster_config()

        raise server_error(operation="Error updating configuration", error=e) from e


@router.post("/generate-demo-cluster")
async def generate_demo_cluster(_admin: str = Depends(get_current_superadmin)):
    """Replace the demo cluster with two years of synthetic jobs ending today (docs/user-guide/configuration.md).

    The demo has 24 nodes for fifteen months and 40 after, a capacity history whose accounting record starts three
    months after the first jobs, and every node synced with its hardware.

    Returns:
        Status and statistics about generated data
    """
    try:
        import os
        import shutil
        import tempfile
        from datetime import date

        from ..core.config import get_settings
        from ..db.clusters import get_cluster_db
        from ..services.demo_cluster import (
            CLUSTER_NAME,
            demo_cluster_config,
            demo_jobs,
            demo_plan,
            store_demo_history,
        )

        cluster_dir = Path(get_settings().data_path) / CLUSTER_NAME
        if cluster_dir.exists():
            shutil.rmtree(cluster_dir)

        plan = demo_plan(date.today())
        df = demo_jobs(plan)
        store_demo_history(df, cluster_dir / "data")

        config_path = get_config_path()
        config_data: dict[str, Any] = {}
        if config_path.exists():
            with open(config_path) as f:
                config_data = yaml.safe_load(f) or {}
        config_data.setdefault("clusters", {})[CLUSTER_NAME] = demo_cluster_config(
            plan, sorted(df["Account"].dropna().unique())
        )
        with tempfile.NamedTemporaryFile(mode="w", dir=config_path.parent, delete=False, suffix=".yaml") as f:
            temp_path = f.name
            yaml.dump(config_data, f, default_flow_style=False, sort_keys=False)
        os.replace(temp_path, config_path)
        reload_cluster_config()

        from ..datastore_singleton import get_datastore

        get_datastore().load_data()

        cluster_db = get_cluster_db()
        if not any(c["name"] == CLUSTER_NAME for c in cluster_db.get_all_clusters()):
            cluster_db.create_cluster(
                name=CLUSTER_NAME,
                description="Synthetic demo cluster: two years of jobs, an expansion and a capacity history",
                contact_email="demo@example.com",
                location="Demo Environment",
            )

        return {
            "status": "success",
            "message": "Demo cluster generated successfully",
            "cluster_name": CLUSTER_NAME,
            "stats": {
                "total_jobs": len(df),
                "date_range": f"{plan.start.date()} to {plan.end.date()}",
                "accounting_record_starts": str(plan.record_start.date()),
                "expansion": str(plan.expansion.date()),
                "users": int(df["User"].nunique()),
                "accounts": int(df["Account"].nunique()),
                "partitions": int(df["Partition"].nunique()),
                "nodes": sum(len(nodes) for nodes in plan.all_nodes.values()),
                "outages": len(plan.outages),
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        raise server_error(operation="Error generating demo cluster", error=e) from e


@router.post("/config/{cluster_name}/cleanup-invalid-nodes")
async def cleanup_invalid_nodes(cluster_name: str, _admin: str = Depends(get_current_superadmin)):
    """Clean up invalid nodes from cluster configuration.

    Removes nodes that are just numbers, ranges, or contain brackets (malformed SLURM notation).

    Args:
        cluster_name: Name of the cluster to clean

    Returns:
        Statistics about cleaned nodes
    """
    try:
        import re

        config_path = get_config_path()
        if not config_path.exists():
            raise HTTPException(status_code=404, detail="Config file not found")

        # Load config
        with open(config_path) as f:
            config_data = yaml.safe_load(f) or {}

        if cluster_name not in config_data.get("clusters", {}):
            raise HTTPException(status_code=404, detail=f"Cluster {cluster_name} not found")

        # Get nodes
        cluster_config = config_data["clusters"][cluster_name]
        nodes = cluster_config.get("node_labels", {})
        original_count = len(nodes)

        # Filter out invalid nodes
        valid_nodes = {}
        invalid_nodes = []
        for node_name, node_info in nodes.items():
            # Skip invalid: just numbers/ranges/brackets without letters
            if re.match(r"^[\d\-\[\]]+$", node_name) or "]" in node_name or "[" in node_name:
                invalid_nodes.append(node_name)
                continue
            # Keep only nodes starting with letter
            if re.match(r"^[a-zA-Z][a-zA-Z0-9_-]*$", node_name):
                valid_nodes[node_name] = node_info
            else:
                invalid_nodes.append(node_name)

        # Update config
        config_data["clusters"][cluster_name]["node_labels"] = valid_nodes

        # Write atomically
        import os
        import tempfile

        config_dir = config_path.parent
        with tempfile.NamedTemporaryFile(mode="w", dir=config_dir, delete=False, suffix=".yaml") as f:
            temp_path = f.name
            yaml.dump(config_data, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
        os.replace(temp_path, config_path)

        # Reload
        reload_cluster_config()

        return {
            "status": "success",
            "message": f"Cleaned up {len(invalid_nodes)} invalid nodes",
            "stats": {
                "original_count": original_count,
                "removed_count": len(invalid_nodes),
                "remaining_count": len(valid_nodes),
                "sample_removed": invalid_nodes[:10] if invalid_nodes else [],
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        raise server_error(operation="Error cleaning up nodes", error=e) from e


@router.put("/config/{cluster_name}")
async def update_cluster_configuration(
    cluster_name: str, cluster_data: dict[str, Any], _admin: str = Depends(get_current_superadmin)
):
    """Update configuration for a specific cluster.

    This endpoint allows you to update the configuration for a single cluster.
    More convenient than updating the entire configuration file.

    Args:
        cluster_name: Name of the cluster (e.g., "DAIC")
        cluster_data: Cluster configuration object

    Returns:
        Success message
    """
    try:
        # Get config path
        config_path = get_config_path()

        # Load current configuration
        if config_path.exists():
            with open(config_path) as f:
                config_data = yaml.safe_load(f) or {}
        else:
            config_data = {"clusters": {}, "settings": {}}

        # Ensure clusters key exists
        if "clusters" not in config_data:
            config_data["clusters"] = {}

        # Create backup
        backup_path = config_path.with_suffix(".yaml.backup")
        if config_path.exists():
            import shutil

            shutil.copy2(config_path, backup_path)

        # Update the specific cluster
        config_data["clusters"][cluster_name] = cluster_data

        # Write updated configuration
        with open(config_path, "w") as f:
            yaml.dump(config_data, f, default_flow_style=False, sort_keys=False, allow_unicode=True)

        # Reload configuration to validate
        reload_cluster_config()

        return {
            "status": "success",
            "message": f"Configuration updated successfully for cluster {cluster_name}",
        }
    except Exception as e:
        # If there was an error, try to restore from backup
        config_path = get_config_path()
        backup_path = config_path.with_suffix(".yaml.backup")
        if backup_path.exists():
            import shutil

            shutil.copy2(backup_path, config_path)
            reload_cluster_config()

        raise server_error(operation="Error updating cluster configuration", error=e) from e
