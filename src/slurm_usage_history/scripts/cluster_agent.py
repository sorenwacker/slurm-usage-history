"""Cluster agent CLI for data collection and submission to dashboard."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import requests
import yaml

from slurm_usage_history.private_file import write_private_json
from slurm_usage_history.scripts.agent_credentials import (
    API_KEY_VARIABLE,
    DEPLOY_KEY_VARIABLE,
    read_secret,
    require_secure_url,
)
from slurm_usage_history.scripts.node_inventory import collect_cluster_inventory


def _fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


class _RemovedKeyOption(argparse.Action):
    """An option that used to take a key on the command line; using it is an error naming the variable."""

    def __init__(self, option_strings, dest, variable, **kwargs):
        self.variable = variable
        super().__init__(option_strings, dest, nargs="?", help=argparse.SUPPRESS, **kwargs)

    def __call__(self, parser, _namespace, _values, option_string=None):
        parser.error(
            f"{option_string} was removed: other users can read command-line arguments. "
            f"Set {self.variable} or enter the key at the prompt."
        )


def setup_command(args):
    """Setup agent using deploy key."""
    api_url = args.api_url.rstrip("/")
    try:
        require_secure_url(api_url)
        deploy_key = read_secret(DEPLOY_KEY_VARIABLE, "Deploy key: ")
    except ValueError as e:
        _fail(str(e))

    print(f"Exchanging deploy key with {api_url}...")

    try:
        # Exchange deploy key for API key
        response = requests.post(
            f"{api_url}/api/agent/exchange-deploy-key", data={"deploy_key": deploy_key}, timeout=30
        )

        if response.status_code != 200:
            print(f"ERROR: Failed to exchange deploy key: {response.text}", file=sys.stderr)
            sys.exit(1)

        result = response.json()
        api_key = result.get("api_key")
        cluster_name = result.get("cluster_name")

        if not api_key:
            print("ERROR: No API key returned from server", file=sys.stderr)
            sys.exit(1)

        print(f"Successfully authenticated as cluster: {cluster_name}")

        # Create configuration
        config = {
            "api_url": api_url,
            "api_key": api_key,
            "cluster_name": cluster_name,
            "local_data_path": args.local_data_path or "",
            "timeout": 120,
            "collection_window_days": 14,
        }

        config_path = Path(args.output)
        write_private_json(config_path, config)

        print(f"\nConfiguration created at: {config_path}")
        print(f"Cluster: {cluster_name}")
        print(f"API URL: {api_url}")
        print("\nSetup complete! You can now run:")
        print(f"  slurm-dashboard run --config {config_path}")

    except requests.exceptions.RequestException as e:
        print(f"ERROR: Failed to connect to dashboard: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: Setup failed: {e}", file=sys.stderr)
        sys.exit(1)


def create_config_command(args):
    """Create configuration file."""
    try:
        require_secure_url(args.api_url)
        api_key = read_secret(API_KEY_VARIABLE, "API key: ")
    except ValueError as e:
        _fail(str(e))

    config = {
        "api_url": args.api_url,
        "api_key": api_key,
        "cluster_name": args.cluster_name or "",
        "local_data_path": args.local_data_path or "",
        "timeout": 120,
        "collection_window_days": 14,
    }

    config_path = Path(args.output)
    write_private_json(config_path, config)
    print(f"Configuration created at: {config_path}")
    print(f"API URL: {config['api_url']}")
    print(f"Cluster: {config['cluster_name'] or '(auto-detect)'}")
    if config["local_data_path"]:
        print(f"Local data path: {config['local_data_path']}")


def sync_config(config_path, dry_run):
    """Read node hardware from scontrol and upload it to the dashboard.

    Args:
        config_path: Path to the agent config.json
        dry_run: Print the inventory instead of uploading it

    Returns:
        Server response with ``added``/``updated`` counts, or None for a dry run

    Raises:
        RuntimeError: If scontrol fails or the server rejects the upload
    """
    with open(config_path) as f:
        config = json.load(f)

    try:
        require_secure_url(config["api_url"])
    except ValueError as e:
        raise RuntimeError(str(e)) from e

    inventory = collect_cluster_inventory()
    document = yaml.dump(inventory, default_flow_style=False, sort_keys=False)

    if dry_run:
        print(document)
        return None

    response = requests.post(
        f"{config['api_url'].rstrip('/')}/api/agent/upload-config",
        headers={"X-API-Key": config["api_key"]},
        files={"file": ("inventory.yaml", document, "application/x-yaml")},
        timeout=config.get("timeout", 120),
    )
    if response.status_code != 201:
        message = f"Hardware sync rejected ({response.status_code}): {response.text}"
        raise RuntimeError(message)
    return response.json()


def sync_config_command(args):
    """CLI entry for sync-config."""
    try:
        result = sync_config(Path(args.config), args.dry_run)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    if result is not None:
        print(format_sync_result(result))


def format_sync_result(result):
    """One-line summary of the server's sync response."""
    parts = [
        f"{section}: {counts['periods']} periods"
        if "periods" in counts
        else f"{section}: {counts.get('added', 0)} added, {counts.get('updated', 0)} updated"
        for section, counts in result.items()
        if isinstance(counts, dict)
    ]
    return "Cluster configuration synced (" + "; ".join(parts) + ")"


DEFAULT_COLLECTION_WINDOW_DAYS = 7


def window_start(days: int) -> str:
    """First day of a collection window of ``days`` days ending today, as YYYY-MM-DD."""
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")


def configured_window_start(config_path: str | None) -> str:
    """Window start from ``collection_window_days`` in the config file; the default when unset or unreadable."""
    days = DEFAULT_COLLECTION_WINDOW_DAYS
    if config_path:
        try:
            with open(config_path) as f:
                days = int(json.load(f).get("collection_window_days", days))
        except (OSError, ValueError) as e:
            print(f"WARNING: cannot read collection_window_days from {config_path}: {e}", file=sys.stderr)
    return window_start(days)


def run_command(args):
    """Run the cluster agent exporter over the configured collection window."""
    if args.sync_config:
        try:
            result = sync_config(Path(args.config), args.dry_run)
            if result is not None:
                print(format_sync_result(result))
        except RuntimeError as e:
            print(f"WARNING: configuration sync failed, continuing with job collection: {e}", file=sys.stderr)

    # Get the exporter script path
    script_path = Path(__file__).parent / "exporter.py"

    if not script_path.exists():
        print(f"ERROR: Exporter script not found at {script_path}", file=sys.stderr)
        print(
            "Please reinstall the package with: uv tool install --python 3.12 "
            "'slurm-usage-history[agent] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git'",
            file=sys.stderr,
        )
        sys.exit(1)

    # Build command arguments
    cmd = [sys.executable, str(script_path)]

    if args.config:
        cmd.extend(["--config", args.config])
    if args.cluster_name:
        cmd.extend(["--cluster-name", args.cluster_name])
    cmd.extend(["--start-date", args.start_date or configured_window_start(args.config)])
    if args.end_date:
        cmd.extend(["--end-date", args.end_date])
    if args.dry_run:
        cmd.append("--dry-run")
    if args.verbose:
        cmd.append("--verbose")

    # Run the exporter
    result = subprocess.run(cmd, check=False)
    sys.exit(result.returncode)


def build_parser():
    """Build the argument parser for the agent CLI."""
    parser = argparse.ArgumentParser(
        prog="slurm-dashboard",
        description="SLURM Usage History Dashboard - Cluster Agent",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # setup command (recommended for first-time setup)
    setup_parser = subparsers.add_parser(
        "setup",
        help=f"Setup agent using deploy key from {DEPLOY_KEY_VARIABLE} or a prompt (recommended for first-time setup)",
    )
    setup_parser.add_argument(
        "--api-url",
        required=True,
        help="Dashboard API URL (e.g., https://dashboard.daic.tudelft.nl)",
    )
    setup_parser.add_argument("--deploy-key", action=_RemovedKeyOption, variable=DEPLOY_KEY_VARIABLE)
    setup_parser.add_argument(
        "--local-data-path",
        help="Local path to save extracted data as backup (optional)",
    )
    setup_parser.add_argument(
        "-o",
        "--output",
        default="config.json",
        help="Output configuration file path (default: config.json)",
    )
    setup_parser.set_defaults(func=setup_command)

    # create-config command
    config_parser = subparsers.add_parser(
        "create-config",
        help=f"Create agent configuration file; the API key comes from {API_KEY_VARIABLE} or a prompt",
    )
    config_parser.add_argument(
        "--api-url",
        required=True,
        help="Dashboard API URL (e.g., https://dashboard.example.com)",
    )
    config_parser.add_argument("--api-key", action=_RemovedKeyOption, variable=API_KEY_VARIABLE)
    config_parser.add_argument(
        "--cluster-name",
        help="Cluster name (auto-detected if not provided)",
    )
    config_parser.add_argument(
        "--local-data-path",
        help="Local path to save extracted data as backup (optional)",
    )
    config_parser.add_argument(
        "-o",
        "--output",
        default="config.json",
        help="Output configuration file path (default: config.json)",
    )
    config_parser.set_defaults(func=create_config_command)

    # run command
    run_parser = subparsers.add_parser(
        "run",
        help="Run the cluster agent to collect and submit data",
    )
    run_parser.add_argument(
        "--config",
        default="config.json",
        help="Path to configuration file (default: config.json)",
    )
    run_parser.add_argument(
        "--cluster-name",
        help="Override cluster name from config",
    )
    run_parser.add_argument(
        "--start-date",
        help="Start date for data collection (YYYY-MM-DD; default: collection_window_days before today)",
    )
    run_parser.add_argument(
        "--end-date",
        help="End date for data collection (YYYY-MM-DD)",
    )
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract and format but don't submit to API",
    )
    run_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose debug logging",
    )
    # The configuration is synced on every run, so hardware changes reach the dashboard without an extra option
    run_parser.add_argument(
        "--no-sync-config",
        dest="sync_config",
        action="store_false",
        help="Skip uploading the cluster configuration (nodes, partitions, accounts) before collecting jobs",
    )
    run_parser.add_argument(
        "--sync-config",
        dest="sync_config",
        action="store_true",
        help="Accepted for existing cron lines; the configuration is synced by default",
    )
    run_parser.set_defaults(sync_config=True)
    run_parser.set_defaults(func=run_command)

    # sync-config command
    sync_parser = subparsers.add_parser(
        "sync-config",
        help="Upload the cluster configuration (nodes, partitions, accounts, versions) from SLURM to the dashboard",
    )
    sync_parser.add_argument(
        "--config",
        default="config.json",
        help="Path to configuration file (default: config.json)",
    )
    sync_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the cluster inventory without uploading",
    )
    sync_parser.set_defaults(func=sync_config_command)

    return parser


def main():
    """Main CLI entry point."""
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Execute command
    args.func(args)


if __name__ == "__main__":
    main()
