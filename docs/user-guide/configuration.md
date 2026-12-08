# Configuration Guide

This document explains the two-level configuration structure used by the SLURM Usage History Dashboard.

## Overview

The dashboard uses two separate configuration files:

1. **Dashboard-wide Configuration** (`.env`) - Global settings for the entire dashboard
2. **Cluster-specific Configuration** (`config/clusters.yaml`) - Settings for each individual cluster

---

## 1. Dashboard-wide Configuration (.env)

Located at: `/opt/slurm-usage-history/.env` (on server) or `backend/.env` (development)

### Authentication Settings

#### Admin panel tokens
```bash
# Secret key for admin JWT tokens (generate with: python -c "import secrets; print(secrets.token_urlsafe(64))")
ADMIN_SECRET_KEY=your-random-secret-key-here
```

`ADMIN_SECRET_KEY` has no built-in default. When it is unset, empty, or still the placeholder from older example files, the server generates a random key at startup and logs a warning; admin sessions then end on every restart. Set it in production. An admin token is only accepted while its subject has the superadmin role on the admin lists; the role is looked up on each request. There is no password login: superadmins sign in through SAML, and the first superadmin comes from `SUPERADMIN_EMAILS` (see [SAML setup](../deployment/saml-setup.md#admin-user-configuration)).

The admin token is set by `/api/admin/saml-token` as the cookie `admin_session` (`HttpOnly`, `SameSite=Strict`, `Secure` over HTTPS, path `/api`, which covers the admin routes and the admin data reload at `/api/data/reload`, valid 8 hours). It is never in a response body or in the page's storage, so a script running in the page cannot read it. Admin requests are authenticated by this cookie only; an `Authorization` header is ignored. `SameSite=Strict` keeps the browser from sending the cookie with requests started on other sites. Signing out through `/saml/logout` ends it, see Sessions below.

#### Sessions

Signing in through SAML sets the session cookie `session_token`, valid 8 hours; the admin cookie has the same lifetime. Each cookie carries a session ID. Signing out (`/saml/logout`, or a logout the IdP sends to `/saml/sls`) records the IDs of both cookies as ended in the cluster database until they would have expired, so a copy of either cookie stops working everywhere at once, not only in the browser that signed out. The 8 hours also bound how long a person removed at the IdP keeps dashboard access; admin rights end at once when the address leaves the admin lists. A cookie without a session ID, as issued before this rule, is refused, so everyone signs in again once after the upgrade.

#### SAML-based Access
```bash
# Admin emails - users with these emails get admin access after SAML login
ADMIN_EMAILS=user1@example.com,user2@example.com

# Superadmin emails - users with these emails get superadmin panel access
SUPERADMIN_EMAILS=admin@example.com
```

#### Roles and access

| Role | Who has it | Dashboard and reports | Per-user data | Admin panel |
|------|------------|-----------------------|---------------|-------------|
| User | Anyone who logs in through SAML | Yes | No | No |
| Admin | `ADMIN_EMAILS` entries with `:admin` or no role; "admin" in the admin panel's email list | Yes | Yes | No |
| Superadmin | `SUPERADMIN_EMAILS`, `ADMIN_EMAILS` entries with `:superadmin`, and "superadmin" in the email list | Yes | Yes | Yes |

The role comes from both sources together: the deployment's environment lists always count, and the admin panel's email list adds to them. An address listed in both gets the higher of its two roles. The admin panel shows the environment entries read-only, marked "from deployment", saves only its own entries, and marks a panel entry that repeats a deployment entry. To revoke a role, remove the address from every source that lists it: from the environment (and redeploy) for a deployment entry, in the admin panel for a panel entry.

Every route of the API belongs to one access class; `tests/test_access_matrix.py` sends each route a request as every role and fails when a route is not in the table:

| Routes | No session | User | Admin | Superadmin | Agent key |
|--------|------------|------|-------|------------|-----------|
| `/api`, `/api/dashboard/health`, `/api/dashboard/version`, the SAML login and logout flow, the frontend files | Yes | Yes | Yes | Yes | Yes |
| Dashboard data: `/api/dashboard/metadata`, `/charts`, `/stats`, `/api/reports/*`, `/saml/me` | 401 | Yes, without per-user data | Yes | Yes | 401 |
| `/api/admin/saml-token` (issues the admin panel cookie) | 401 | 403 | 403 | Yes | 401 |
| Admin panel: `/api/admin/*`, `/api/data/reload` | 401 | 401 | 403 | Yes | 401 |
| Agent: `/api/agent/*`, `/api/data/ingest` | Refused | Refused | Refused | Refused | Yes, for the key's own cluster |
| `/api/agent/exchange-deploy-key` | Only with a valid, unused deploy key | | | | |

A dashboard session does not open the admin panel: that needs the separate admin cookie, which only a superadmin receives. An admin cookie does not upload data, and an agent key opens nothing but the agent routes. Every data route answers 404 for a cluster the cluster list does not show, whatever the role.

**Per-user data** is anything that names a SLURM user: the username list of each cluster, the Users filter and colour by User. Users see counts, such as the number of active users, but no names. The API enforces this, not only the interface: for a user, `/api/dashboard/metadata` returns no usernames, and a chart request that filters by user or colours by User is refused with 403. The API returns aggregated charts, statistics and reports only; there is no endpoint that returns individual job records.

**The admin panel** covers clusters (create, edit, delete), agent API keys and deploy keys, node, partition and account labels, cluster configuration, data reload, and the admin email list. Every admin panel route requires the superadmin role. The role is looked up on each request, so a superadmin removed from every list loses access at once (for an environment entry, once the redeployed server runs), not when the token expires. An admin is refused the admin panel token, so an admin cannot change the email list or promote themselves.

**Signing in to the admin panel.** The admin login page (`/admin/login`) signs in through SAML only. **Sign in with your institutional account** goes through SAML and returns to the admin login page; a superadmin is then taken to the panel. A visitor already signed in to the dashboard is checked without a second login. A signed-in user who may not open the panel stays on the page and is told why: it names the address that was compared and says whether that address is on no list, or has the admin role, which does not open the panel. There is no password login, so the admin panel is unavailable while the IdP is unreachable.

When `ENABLE_SAML` is not `true`, which the dashboard allows only with `ENVIRONMENT=development` (see [Environment Configuration](../deployment/saml-setup.md#environment-configuration)), every visitor is anonymous and has the per-user data of an admin, and the admin login page opens the admin panel without a login.

### Other Dashboard Settings

```bash
# Data storage path
DATA_PATH=/data/slurm-usage-history

# Cluster configuration file (default: backend/config/clusters.yaml inside the checkout).
# Set it to a path outside the checkout in production; the app writes to this file.
CLUSTER_CONFIG_PATH=/data/slurm-usage-history/clusters.yaml

# Cluster database: hashes of each cluster's API and deploy keys, submission statistics,
# and the admin email list set in the admin panel. Default: data/clusters.json in the checkout.
CLUSTER_DB_PATH=/data/slurm-usage-history/clusters.json

# CORS origins (comma-separated)
CORS_ORIGINS=https://dashboard.daic.tudelft.nl,https://dashboard2.example.com

# Auto-refresh interval (seconds)
AUTO_REFRESH_INTERVAL=600

# SAML session secret key
SECRET_KEY=your-saml-secret-key

# Compare SAML netids as <netid>@<domain> with the admin lists; only for a single institution's own IdP, never a federation hub
SAML_UID_DOMAIN=tudelft.nl
```

---

### Cluster database

`CLUSTER_DB_PATH` holds the hashes of every cluster's API key and deploy key, submission statistics, and the admin email list set in the admin panel. Losing it invalidates every agent's API key, so keep it on persistent, backed-up storage; with Docker it must be on the `/data` volume. The dashboard writes it to a temporary file in the same directory and renames that over the old file, so a crash leaves either the old or the new version, and the file is created with mode `0600`. All worker processes take a lock on `<CLUSTER_DB_PATH>.lock` before changing it. A file that exists but cannot be parsed stops the dashboard at startup with an error naming the file; it is never treated as empty. Restore it from backup.

## 2. Cluster-specific Configuration (clusters.yaml)

Located at the path in `CLUSTER_CONFIG_PATH`; without that setting, `backend/config/clusters.yaml` inside the checkout is used. The application writes this file (agent sync, node discovery, admin edits), so in production it must live outside the git checkout, otherwise every deployment competes with it. `backend/config/clusters.example.yaml` in the repository shows the structure.

Each cluster can have its own configuration with node labels, hardware specs, account mappings, and partition information.

### Structure

```yaml
clusters:
  CLUSTER_NAME:  # Must match cluster name in database (case-sensitive)
    display_name: "Human-readable Cluster Name"
    description: "Description of the cluster"

    metadata:
      location: "Physical location"
      owner: "Organization/Department"
      contact: "contact@example.com"
      url: "https://cluster-docs.example.com"

    # Node configuration
    node_labels:
      canonical_node_name:
        synonyms: ["alias1", "alias2", "Alias3"]  # Case variations and aliases
        type: "gpu|cpu|login|storage"
        description: "Node description"
        hardware:
          cpu:
            model: "Intel Xeon Gold 6248R"
            cores: 48
            threads: 96
          ram:
            total_gb: 384
            type: "DDR4"
          gpus:
            - model: "NVIDIA A100"
              count: 4
              memory_gb: 40
              nvlink: true
              nvlink_topology: "4x NVLink"

    # Account/project mappings
    account_labels:
      account_id:
        display_name: "Full Department Name"
        short_name: "DEPT"
        faculty: "Faculty Name"
        department: "Department Name"

    # Partition/queue information
    partition_labels:
      partition_name:
        display_name: "Partition Display Name"
        description: "Partition description"

settings:
  # Global settings for all clusters
  default_node_type: "cpu"
  case_sensitive: false
  auto_generate_labels: true  # Auto-discover nodes from data
```

### Example Configuration

```yaml
clusters:
  DAIC:
    display_name: "DAIC Cluster"
    description: "TU Delft AI Cluster"

    metadata:
      location: "TU Delft"
      owner: "REIT"
      contact: "reit@tudelft.nl"

    node_labels:
      # GPU nodes
      gpu05:
        synonyms: ["gpu5", "Gpu05", "GPU05", "gpu-05"]
        type: "gpu"
        description: "GPU Node 05"
        hardware:
          cpu:
            model: "Intel Xeon Gold 6248R"
            cores: 48
            threads: 96
          ram:
            total_gb: 384
            type: "DDR4"
          gpus:
            - model: "NVIDIA A100"
              count: 4
              memory_gb: 40
              nvlink: true
              nvlink_topology: "4x NVLink"

      # CPU nodes
      compute01:
        synonyms: ["compute1", "Compute01", "comp01"]
        type: "cpu"
        description: "Compute Node 01"
        hardware:
          cpu:
            model: "Intel Xeon Silver 4214R"
            cores: 24
            threads: 48
          ram:
            total_gb: 192
            type: "DDR4"

    account_labels:
      ewi-insy-prb:
        display_name: "INSY - Pattern Recognition & Bioinformatics"
        short_name: "PRB"
        faculty: "EWI"
        department: "INSY"

    partition_labels:
      gpu:
        display_name: "GPU Partition"
        description: "GPU-enabled compute nodes"
      compute:
        display_name: "Compute Partition"
        description: "General purpose compute nodes"

settings:
  default_node_type: "cpu"
  case_sensitive: false
  auto_generate_labels: true
```

---

## Configuration Workflow

### Adding Admin/Superadmin Users

#### Method 1: Via Admin Panel (Recommended)

1. **Login to admin panel:**
   - Visit https://dashboard.daic.tudelft.nl/admin/login
   - Sign in with your institutional account; the admin panel requires the superadmin role

2. **Navigate to Users page:**
   - Click "Users" in the navigation menu
   - Or visit https://dashboard.daic.tudelft.nl/admin/users

3. **Add email addresses:**
   - Enter email addresses in the appropriate sections (Admin or Superadmin)
   - Click "Add" to add each email
   - Click "Save Changes" to apply; roles are looked up on each request, so no restart is needed

#### Method 2: Via .env File (Alternative)

```bash
# Edit .env file; used only while no list has been saved in the admin panel
ADMIN_EMAILS=user1@example.org,user2@example.org
SUPERADMIN_EMAILS=admin@example.org

# Restart the dashboard
sudo systemctl restart slurm-usage-dashboard
```

This is how the first superadmin is set on a new installation.

### Configuring a New Cluster

1. **Admin > Clusters > Add Cluster**: enter the cluster name; the API key is generated and a `clusters.yaml` entry is created with the name, description, contact, and location. The YAML entry is written before the cluster record, so a cluster is never created without its configuration; if `clusters.yaml` is not writable by the service user, creation fails and nothing is created.
2. **Install the agent** on the cluster with the deploy-key command shown on the cluster page and run `slurm-dashboard sync-config`. This fills in nodes, hardware, partitions, accounts, and the SLURM version from SLURM itself (see [Cluster Sync](#cluster-sync)).
3. **Add labels** on the cluster page: node synonyms and descriptions, partition and account display names. These are the only hand-maintained values.

### Admin Cluster Page

Every cluster has one page, `/admin/clusters/<name>`, reached from the cluster list. The page has five tabs.

**Overview**

- Identity: display name, description, location, owner, contact, URL. Editable in place; the description, contact, and location are also stored on the cluster record.
- SLURM: version and cluster name as reported by the agent.
- Sync status: time of the last `sync-config`, number of nodes with SLURM hardware, number of nodes known only from job data, number of partitions and accounts. If the cluster was never synced, the page shows the command to run.
- Data status: first and last job date, jobs submitted through the API, time of the last submission.
- Credentials: the API key prefix and creation time, with rotate; and the one-time deploy key with the install command. API keys are stored as SHA-256 hashes, so the full key is shown exactly once: when the cluster is created, when the key is rotated, and to the agent when it exchanges a deploy key (which issues a fresh key). A lost key is replaced by rotating it. Deploy keys are stored the same way: the dashboard keeps only the SHA-256 hash and shows the key once, when it is generated. Plaintext API keys and deploy keys left by earlier versions are replaced by their hashes when the dashboard starts.

**Nodes**

One row per node: name, type, CPUs, memory, GPUs, partitions, features, source, synonyms, description. Source is `SLURM` when the node has synced hardware and `job data` when it was only discovered from uploaded jobs; nodes in the configuration that SLURM no longer reports are marked. Search, filter by type and partition, and a toggle to show only nodes not reported by SLURM. Synonyms, description, and type are editable in place; hardware, partitions, and features are read-only because they come from SLURM. Type can be set to `login` or `storage` for nodes that must not count as compute capacity.

**Partitions**

Name (with a marker for the SLURM default partition), nodes, CPUs, maximum wall time, state, display name, description. Display name and description are editable in place.

**Accounts**

Account, SLURM description, organization, display name, short name, faculty, department. The label fields are editable in place.

**YAML**

The raw cluster entry for edits the tabs do not cover, and an export button. Saving validates the YAML and reloads the configuration.

There is no automatic label generation: the page never invents descriptions, display names, or node types. Values come from SLURM through the agent or are typed by an administrator.

Per-entry edits use `PATCH /api/admin/clusters/by-name/<name>/nodes/<node>`, `/partitions/<partition>`, `/accounts/<account>`, and `/identity`; each accepts only the label fields listed above and returns the updated entry. `GET /api/admin/clusters/by-name/<name>/status` returns the sync and data status.

The demo cluster (Create demo cluster on the Clusters page) is replaced each time it is generated. It holds two years of synthetic jobs ending on the day it is generated, stored like agent uploads (one `jobs_<year>.parquet` per year). Its hardware follows the same pattern as a real cluster:

- 24 nodes for the first fifteen months, then 40 (10 general, 15 CPU and 15 GPU nodes; CPU and general nodes have 32 cores and 192 GB, GPU nodes 48 cores, 384 GB and 4 GPUs). Jobs run only on nodes that exist at the time.
- A capacity history whose accounting record starts three months after the first jobs, like a cluster whose accounting database was recreated, and that records the expansion. The dashboard therefore shows the "Accounting record starts" and expansion markers, gaps in allocation over time before the record, and gauges that cover only the recorded part of a range.
- Every node is marked as reported by the last sync, with the hardware of the latest period.

The API has no endpoint that deletes a cluster's data directory; delete a cluster's data on the server's file system.

### Cluster Status

A cluster is **active**, **inactive** or **archived**; the cluster list shows the status and the buttons to change it.

- **Active**: the agent's key is accepted and the cluster appears in the dashboard's cluster selector. A new cluster appears with its first upload, without a restart.
- **Inactive**: uploads are refused and the cluster is hidden from the dashboard, but its keys are kept. Its data is not served either: every chart, statistics and report request for it is answered with 404, like a cluster that was deleted while its data stayed on disk. Activating it again resumes uploads with the same key. Use this to pause a cluster temporarily or to hide a test cluster.
- **Archived**: for a decommissioned cluster. Archiving deletes the cluster's API key hash and any unused deploy key, so no agent can upload to it. Its history stays visible in the dashboard, marked "(archived)" in the cluster selector and listed after the active clusters. An archived cluster has no key to rotate and no deploy key can be generated for it; it cannot be activated or deactivated. Restoring it makes it active again without a key; to resume uploads, generate a deploy key and run `setup` on the cluster again.

A status change takes effect in the dashboard's cluster selector at once, without a restart.

The cluster list marks an active cluster whose last configuration sync is more than 7 days old ("Config synced N days ago") or that never synced ("Config never synced"), because a failed sync does not stop the job uploads.

### Default Cluster

A superadmin can mark one cluster as the default on the cluster list. The dashboard opens on this cluster; a cluster chosen in the sidebar replaces it until the page is reloaded. Without a default, or when the default is inactive or deleted, the dashboard opens on the first cluster in the list. The default can be an archived cluster.

### Cluster Without Configuration

When a cluster record exists without a `clusters.yaml` entry (for example after a failed creation), the cluster page reports it and offers to create a default entry; it never shows another cluster's configuration in its place.

### Adding Node Aliases

If SLURM reports nodes with different names (e.g., "gpu5", "GPU05", "gpu-05"), add them as synonyms:

```yaml
node_labels:
  gpu05:  # Canonical name
    synonyms: ["gpu5", "Gpu05", "GPU05", "gpu-05"]
    type: "gpu"
```

The dashboard will aggregate all data from these aliases under the canonical name "gpu05".

### Auto-discovery

With `auto_generate_labels: true`, the dashboard adds every node name found in uploaded job data to the configuration (after checking canonical names and synonyms), with `type` set to `default_node_type` and no hardware. Such nodes show `Source: job data` on the cluster page until a `sync-config` run replaces the default type with the one derived from the reported GPU count.

### Cluster Sync

The agent command `slurm-dashboard sync-config` reads the cluster from SLURM (`scontrol show config`, `scontrol show node`, `scontrol show partition`, `sacctmgr show account`) and uploads it to `POST /api/agent/upload-config`. The dashboard merges it into `clusters.yaml`:

- nodes: `hardware.cpu.cores` (schedulable CPUs), `sockets`, `cores_per_socket`, `threads_per_core`, `hardware.ram.total_gb`, `hardware.gpus[]` (`model`, `count`), `partitions`, `features` are overwritten; `type` is set to `gpu` or `cpu` from the GPU count unless it is `login`, `storage`, or another hand-set type; `synonyms` and `description` are kept
- partitions: `slurm.nodes`, `slurm.total_cpus`, `slurm.total_nodes`, `slurm.max_time`, `slurm.default`, `slurm.state` are overwritten; `display_name` and `description` are kept
- accounts: `slurm.description` and `slurm.organization` are overwritten; `display_name`, `short_name`, `faculty`, `department` are kept
- cluster: `metadata.slurm_version`, `metadata.slurm_cluster_name`, and `metadata.last_hardware_sync` (UTC ISO 8601) are set
- capacity history: `capacity_history`, the periods SLURM accounting recorded with their node count, CPUs, memory and GPUs, is replaced as a whole
- entries no longer reported by SLURM are kept

Fields the agent sends beyond those listed are ignored, so a cluster's agent key cannot change the identity fields set on the cluster page (`url`, `contact`, `owner`, `location`, description) or store other values in `clusters.yaml`.

The sync never generates descriptions or display names. The configuration is reloaded after each sync. See the [Cluster Setup Guide](cluster-setup.md#5-sync-cluster-configuration) for the agent side.

---

## Security Best Practices

1. **Generate the signing keys** `SECRET_KEY` and `ADMIN_SECRET_KEY` at random:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(64))"
   ```

2. **Rotate API keys periodically** via the admin panel

3. **Use HTTPS** for all dashboard access

4. **Restrict .env file permissions** to the service user:
   ```bash
   chmod 600 .env
   chown <service user> .env
   ```

5. **Server errors reveal no internals:** a server error (500) returns only a short message naming the operation that failed, such as `Error generating charts`; the exception and its traceback go to the server's error log. Client errors (400) on agent uploads include the parser's message, such as the line of a YAML syntax error, because it concerns the uploaded file and helps the operator fix it.

6. **Response headers:** every response carries a Content-Security-Policy: scripts, styles, images, fonts and API requests only from the dashboard's own origin (styles also inline, which Plotly needs; images also `data:` and `blob:` for chart export), no plugins, forms only to the dashboard, and `frame-ancestors 'none'`, so no other site can embed the dashboard in a frame. Under production rules the interactive API documentation (`/docs`, `/redoc`, `/openapi.json`) is off, because it lists every admin route; it is available in development, and the footer links to it only in development builds.

---

## Troubleshooting

### SAML users not getting admin access
- Check `ADMIN_EMAILS` and `SUPERADMIN_EMAILS` in `.env`
- The released `mail` or `eduPersonPrincipalName` must be on a list; case is ignored. The netid is compared as `<netid>@<SAML_UID_DOMAIN>` only when `SAML_UID_DOMAIN` is set (see [SAML attributes](../deployment/saml-setup.md#attribute-mapping))
- The admin login page shows the address that was compared
- Changes to `.env` need a restart; changes on the Users page take effect at once

### Configuration not updating
- Click "Reload" in admin config panel
- Or restart backend: `sudo systemctl restart slurm-usage-backend`
- Check file permissions: `ls -l /opt/slurm-usage-history/config/clusters.yaml`

### Node aliases not working
- Check YAML syntax (use 2 spaces, not tabs)
- Ensure `case_sensitive: false` in settings
- Reload configuration after changes
