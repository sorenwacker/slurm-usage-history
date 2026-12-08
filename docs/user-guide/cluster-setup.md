# Cluster Setup Guide

Quick guide for installing and configuring the SLURM data collection agent on your cluster.

## Prerequisites

- SLURM cluster with `sacct` access
- Python 3.11-3.12 (installed by uv if the system Python does not match)
- Git (for GitLab installation)
- Network access to dashboard API

## Installation on Cluster

### Using uv (Recommended)

`uv tool install` creates an isolated environment for the agent and puts `slurm-dashboard` on your PATH (`~/.local/bin`). uv downloads its own Python build, so the system Python version does not matter. `--python 3.12` is required: the agent pins `pyarrow<15` and `numpy<2` for old-GCC compatibility, and those have no wheels for Python 3.13 or later.

```bash
# Install uv (once)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install the agent
uv tool install --python 3.12 'slurm-usage-history[agent] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@vX.Y.Z'

# Verify installation
slurm-dashboard --help
```

Replace `vX.Y.Z` with the latest release tag; the admin panel shows this command with the dashboard's version filled in. A tag fixes the code that runs on the login node, while the `main` branch changes with every push. To update, run the same command with the newer tag and `--force`.

Agents installed before 0.8.10 were installed under the package name `slurm-dashboard`. Replace them once; the `slurm-dashboard` command, the config file and cron lines stay as they are:

```bash
uv tool uninstall slurm-dashboard
uv tool install --python 3.12 'slurm-usage-history[agent] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@vX.Y.Z'
```

### Alternative: Using venv

Requires a system `python3` between 3.11 and 3.12.

```bash
python3 --version
python3 -m venv ~/slurm-dash-venv
source ~/slurm-dash-venv/bin/activate

# Install the agent
pip install "git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@vX.Y.Z#egg=slurm-usage-history[agent]"

# Verify installation
slurm-dashboard --help
```

### Important Notes

- **Python version**: 3.11-3.12. On Python 3.13+ the install fails while building `pyarrow`; use the uv route or a venv with an older Python.
- **PATH setup**: If `slurm-dashboard` command is not found, add `~/.local/bin` to PATH:
  ```bash
  export PATH="$HOME/.local/bin:$PATH"
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
  ```
- **Old systems**: the pinned `pandas`, `numpy`, and `pyarrow` versions ship wheels that run on GCC 4.8-era systems, so no compiler is needed

## Setup Data Collection

The new agent uses API-based submission - no shared filesystem required.

### 1. One-Command Setup (Recommended)

The easiest way to set up the agent is using a deploy key from your dashboard administrator.

**Steps:**

1. Ask your dashboard administrator to generate a deploy key for your cluster
2. Copy the installation command from the admin panel (it includes everything you need)
3. Run it on your cluster:

The admin panel shows the command in two variants; use whichever tool is available on the cluster.

With uv:

```bash
uv tool install --python 3.12 'slurm-usage-history[agent] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@vX.Y.Z' && \
SLURM_DASHBOARD_DEPLOY_KEY=deploy_xxxxxxxxxxxx \
slurm-dashboard setup --api-url https://dashboard.daic.tudelft.nl
```

With pip (inside an activated venv):

```bash
pip install 'git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@vX.Y.Z#egg=slurm-usage-history[agent]' && \
SLURM_DASHBOARD_DEPLOY_KEY=deploy_xxxxxxxxxxxx \
slurm-dashboard setup --api-url https://dashboard.daic.tudelft.nl
```

Without `SLURM_DASHBOARD_DEPLOY_KEY`, `setup` asks for the deploy key at a hidden prompt.

This will:
- Exchange the one-time deploy key for a permanent API key
- Create a `config.json` file with your credentials
- Set up the cluster name automatically

The deploy key:
- Expires after 7 days
- Can only be used once
- Is automatically invalidated after setup
- Is shown once when generated; the dashboard stores only its hash

### 2. Manual Setup (Alternative)

If you prefer manual setup or already have an API key:

```bash
# Asks for the API key at a hidden prompt
slurm-dashboard create-config \
  --api-url https://dashboard.daic.tudelft.nl \
  --cluster-name DAIC \
  --local-data-path /data/slurm-usage/DAIC \
  -o config.json
```

For unattended use, set `SLURM_DASHBOARD_API_KEY` instead of answering the prompt. A prompt keeps the long-lived API key out of shell history; an exported variable does not.

This creates a `config.json` file with mode `0600` (readable only by you) containing:
```json
{
  "api_url": "https://dashboard.daic.tudelft.nl",
  "api_key": "YOUR_API_KEY_HERE",
  "cluster_name": "DAIC",
  "local_data_path": "/data/slurm-usage/DAIC",
  "timeout": 30,
  "collection_window_days": 14
}
```

### Credentials on shared login nodes

Keys are never passed as command-line arguments: on a shared login node any user can read another user's arguments from the process list. `setup` and `create-config` read the key from `SLURM_DASHBOARD_DEPLOY_KEY` or `SLURM_DASHBOARD_API_KEY`, or from a hidden prompt when the variable is unset. A process's environment is readable only by its own user and root. The removed `--deploy-key` and `--api-key` options fail with a message naming the variable.

`config.json` is created with mode `0600` from the start, so the API key is never in a file other users can read, not even briefly.

The agent sends its key only over HTTPS. `setup`, `create-config`, `run` and `sync-config` refuse an `http://` dashboard URL unless its host is `localhost`, `127.0.0.1` or `::1`, which keeps a local test dashboard usable.

### 3. Test with Dry Run

```bash
# Test data extraction without submitting
slurm-dashboard run --config config.json --dry-run --verbose
```

You should see:
- Number of jobs extracted
- Total CPU-hours and GPU-hours
- Sample job record, including `ReqMemMB` and `MaxRSSMB` (see [Memory Usage](memory-usage.md))

### 4. Run for Real

```bash
# Submit data to dashboard
slurm-dashboard run --config config.json
```

Check the dashboard to verify data appears.

### 5. Sync Cluster Configuration

The dashboard needs each node's schedulable CPU count, memory, and GPU count to normalize utilization, and uses partition and account labels in filters and charts. `sync-config` reads all of this from SLURM and pushes it to the dashboard, so nothing has to be typed by hand and nothing is guessed from names:

```bash
# Show what would be sent
slurm-dashboard sync-config --config config.json --dry-run

# Push the cluster configuration to the dashboard
slurm-dashboard sync-config --config config.json
```

What is collected:

| Source | Written to `clusters.yaml` |
|--------|----------------------------|
| `scontrol show config` | `metadata.slurm_version`, `metadata.slurm_cluster_name` |
| `scontrol show node` | per node: `hardware.cpu.cores` (`CPUTot`, the CPUs SLURM schedules), `hardware.cpu.sockets`, `cores_per_socket`, `threads_per_core`, `hardware.ram.total_gb` (`RealMemory`), `hardware.gpus[]` (from `Gres`), `partitions`, `features` (`AvailableFeatures`) |
| `scontrol show partition` | per partition: `slurm.nodes`, `slurm.total_cpus`, `slurm.total_nodes`, `slurm.max_time`, `slurm.default`, `slurm.state` |
| `sacctmgr show account` | per account: `slurm.description`, `slurm.organization` |
| `sacctmgr show event event=cluster` | `capacity_history`: every period SLURM accounting recorded for the cluster, with start, end, node count, CPUs, memory (GB) and GPUs (`gres/gpu`; absent when `AccountingStorageTRES` does not include it) |

Merge rules on the dashboard:

- Everything under `hardware`, `partitions`, `features`, and `slurm` is overwritten with the reported values on every sync.
- Node `type` is set to `gpu` or `cpu` from the reported GPU count; `login`, `storage`, and other hand-set types are kept.
- `synonyms`, `description`, `display_name`, and any other hand-edited field are never touched. The sync does not invent descriptions or display names; a field SLURM has no value for stays absent.
- Nodes, partitions, or accounts that exist in the configuration but are no longer reported by SLURM are kept, so historical data keeps its labels.

`sacctmgr` requires accounting access; if it is unavailable the accounts section and the capacity history are skipped and reported in the output, and the rest of the sync proceeds.

The capacity history is read in full and replaces the stored one on every sync, so it always matches SLURM's record, including periods before the dashboard existed.

`slurm-dashboard run` syncs the cluster configuration before every job upload, so hardware, partition and account changes reach the dashboard on the next scheduled run without any extra option. A failed sync is logged and does not block the job upload; the cluster list warns when the last successful sync is more than 7 days old. Use `--no-sync-config` to skip the sync, for example on a host without accounting access. `--sync-config` is still accepted and has no further effect.

### 6. Automated Collection with Cron

```bash
# Edit crontab
crontab -e

# Add daily collection at 2 AM (uv tool install puts slurm-dashboard in ~/.local/bin)
0 2 * * * $HOME/.local/bin/slurm-dashboard run --config ~/config.json >> ~/agent.log 2>&1
```

**For a venv install:**
```bash
0 2 * * * source ~/slurm-dash-venv/bin/activate && slurm-dashboard run --config ~/config.json >> ~/agent.log 2>&1
```

### 7. Verify Cron Job

```bash
# Check crontab
crontab -l

# Watch the log file
tail -f ~/agent.log
```

The job upload and the configuration sync fail independently: a failed sync is logged and the jobs are still uploaded, so a cluster can keep receiving data while its configuration ages. Check both on the admin cluster page (Overview): *Data status* shows the last submission, *Sync status* the time of the last `sync-config`. With a daily cron run the last sync is at most a day old; if it is older, `~/agent.log` names the cause. An outdated configuration leaves added nodes out of the capacity and keeps the old hardware of changed nodes in it (see [Utilization](utilization.md)).

**Advantages of this approach:**
- No NFS required
- HTTPS encryption
- API key authentication
- Works across networks/firewalls
- Simple configuration file
- Optional local data backup

### Error Handling and Recovery

**If API submission fails:**

The agent extracts data from SLURM's accounting database (sacct), which retains historical data. If submission fails:

1. Error is logged to `~/agent.log` (or wherever your cron logs)
2. Next cron run covers the collection window again (`collection_window_days` in the config, 14 by default, 7 when the setting is absent)
3. Overlapping submissions are handled - dashboard deduplicates jobs by JobID

**Which jobs a run collects:** every job that *ended* inside the window, whatever its submit or start time; running and pending jobs are left for a later run. A job is therefore stored once it has finished, by the first run whose window contains its end time. Nothing is lost as long as the agent runs at least once per `collection_window_days`. A job that finished longer ago than the window is only collected by an explicit backfill (`--start-date`).

**Checking for failures:**

```bash
# Check recent log entries
tail -20 ~/agent.log

# Look for errors
grep -i error ~/agent.log

# Check if agent is running
ps aux | grep slurm-dashboard
```

**Manual recovery after outage:**

If the dashboard was down for an extended period, you can backfill data:

```bash
# Collect specific date range
slurm-dashboard run \
  --config config.json \
  --start-date 2025-01-01 \
  --end-date 2025-01-31
```

**Future enhancement:**

Local data backup (via `local_data_path` config option) will save extracted data locally before submission, providing an additional safety layer. This feature is planned for a future release.

---

## Advanced Configuration

### Collect Specific Date Range

```bash
# Collect specific period
slurm-dashboard run \
  --config config.json \
  --start-date 2024-01-01 \
  --end-date 2024-12-31
```

### Override Cluster Name

```bash
# Override cluster name from config
slurm-dashboard run \
  --config config.json \
  --cluster-name MyCluster
```

### Custom SLURM Path

If SLURM commands are not in your PATH:

```bash
# Add SLURM to PATH before running
export PATH=/usr/local/slurm/bin:$PATH
slurm-dashboard run --config config.json
```

## Troubleshooting

### "sacct: command not found"

Ensure SLURM client tools are installed and in PATH:

```bash
# Find sacct
which sacct

# If not in PATH, add it
export PATH=/path/to/slurm/bin:$PATH
```

### Permission Denied on Output Directory

```bash
# Check permissions
ls -ld /data/slurm-usage

# Fix permissions (adjust as needed)
chmod 755 /data/slurm-usage
```

### No Data in Parquet Files

```bash
# Check if sacct returns data
sacct --starttime $(date -d '7 days ago' +%Y-%m-%d) --format=JobID,Start,End,State

# If no output, check SLURM accounting configuration
sacctmgr show configuration
```

### Install Fails Building pyarrow (Python 3.13+)

The agent pins `pyarrow<15` and `numpy<2`, which have no wheels for Python 3.13 or later, so pip or uv tries to compile them and fails. Install with a supported interpreter:

```bash
uv tool uninstall slurm-usage-history
uv tool install --python 3.12 'slurm-usage-history[agent] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@vX.Y.Z'
```

### Git Not Found During Install

uv and pip call `git` for `git+https://` sources. If the node has no `git`, install from the repository archive instead:

```bash
uv tool install --python 3.12 'slurm-usage-history[agent] @ https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history/-/archive/vX.Y.Z/slurm-usage-history-vX.Y.Z.tar.gz'
```

### Command Not Found

If `slurm-dashboard` is not found after installation:

```bash
# Add ~/.local/bin to PATH
export PATH="$HOME/.local/bin:$PATH"

# Make permanent
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc

# Or use full path
~/.local/bin/slurm-dashboard --help
```

### GitLab Access Issues

If you can't access GitLab from the cluster, ask your administrator to:

1. Build the wheel file on a machine with GitLab access
2. Copy it to the cluster
3. Install with: `pip install slurm_usage_history-*.whl[agent]`

## Security Considerations

1. **Read-only SLURM access**: Agent only reads from SLURM accounting database
2. **Config file permissions**: config.json is created with mode 0600 (user-readable only)
3. **API authentication**: All uploads use HTTPS with API key authentication; the server stores submitted jobs under the cluster the key belongs to and rejects a `cluster_name` that names another cluster
4. **No data leakage**: Agent only uploads job metadata (no job outputs or user data)

## Next Steps

After setting up data collection:

1. Set up the dashboard server - see [INSTALL.md](../getting-started/installation.md)
2. Configure automated reports - see documentation
3. Set up SAML authentication (optional) - see [INSTALL.md](../getting-started/installation.md#saml-authentication-optional)

## Support

- Issues: https://gitlab.ewi.tudelft.nl/sdrwacker/slurm-usage-history/-/issues
- Documentation: See README.md and QUICKSTART.md
