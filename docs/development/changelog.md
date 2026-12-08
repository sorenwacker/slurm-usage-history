# Changelog

All notable changes to SLURM Dashboard will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.8.14] - 2026-12-08

### Security
- Sessions last 8 hours instead of 24 and end everywhere on logout: the session and admin cookies carry a session ID that `/saml/logout` and `/saml/sls` record as ended, so a copied cookie stops working at once. Cookies without a session ID are refused, so everyone signs in again once after the upgrade
- Agent installs name a release tag instead of the moving `main` branch, in the docs and in the admin panel, which fills in the dashboard's own version
- The GitLab pipeline pins its images by digest and its tools by exact version, and builds the published documentation from `uv.lock`
- Every requirement has an upper bound below its next major version, so a fresh agent install cannot pull an untested major release
- `/api/dashboard/reload-data` is removed: any signed-in user could force full rescans; the admin panel reloads through `/api/data/reload`
- The waiting-times CSV, which names users, is created readable by its owner only

### Removed
- `scripts/cleanup_old_data.py`: with one history file per year it deleted whole years, and all of an archived cluster's history

## [0.8.13] - 2026-12-08

### Security
- Admin roles come from the deployment's `ADMIN_EMAILS`/`SUPERADMIN_EMAILS` and the admin panel's list together; the higher role wins. Before, a saved panel list replaced the environment lists, so removing an operator from the deployment did not revoke them. The panel shows deployment entries read-only and marks panel entries that repeat one
- `/api/dashboard/filter` is removed. It returned every job record of a cluster (job IDs, accounts, node lists, times) to every signed-in user, and no page used it
- Inactive clusters, and clusters deleted with their data left on disk, were hidden from the cluster list but served by name; every data route now answers 404 for them and the datastore reads only visible clusters
- `tests/test_access_matrix.py` requests every route as every role (no session, user, admin, superadmin, agent key) and checks that no user response names a SLURM user; a new route fails until it has an access class. The access table is in the configuration guide

## [0.8.12] - 2026-12-08

### Fixed
- CPUs, GPUs, nodes and memory per job kept only their 20 smallest values, so the largest jobs were missing (on DAIC, all jobs with more than 22 CPUs). They now count every job in power-of-two bins (1, 2, 3-4, 5-8, ...), and each title gives the number of jobs counted
- The legend of the stacked waiting-time and job-duration charts overlapped the axis title; it is now above the plot

### Changed
- Every dashboard section opens with the same row: timeline at half width, distribution and per-job chart at a quarter each. Nodes per Job moves into the Jobs row, the row stays one line from 1200 px of section width, and row titles stay on one line

## [0.8.11] - 2026-12-08

### Fixed
- The first hardware marker said "Cluster starts", but a cluster can run jobs before its accounting record begins: DAIC (new) ran jobs from January 2026 while its SLURM accounting starts on 2026-10-02. The marker now reads "Accounting record starts". Gauges and allocation over time count jobs only in the part of the range the record covers, instead of dividing jobs from before the record by capacity recorded later, and the gauge caption names the covered dates

### Changed
- Create demo cluster makes two years of synthetic jobs ending on the day it runs, stored like agent uploads, with 24 nodes expanded to 40 after fifteen months, a capacity history whose accounting record starts three months after the first jobs, and every node synced with its hardware. CPU jobs in the general partition run on the general nodes

## [0.8.10] - 2026-12-07

### Added
- A cluster hardware card in the summary row: nodes, CPUs, GPUs and memory at the end of the selected range from the capacity history, with the number of hardware changes in the range; without a history, the totals of the last configuration sync
- An allocation-over-time chart in the CPU, GPU and memory sections: the gauge computed per binning period, each period divided by the capacity SLURM recorded for it

### Fixed
- Weekly binning returned a server error: the CPU, GPU and memory usage timelines relabelled weeks with pandas `W-MON` (weeks ending on Monday, so Tuesday timestamps) while every other chart used Monday strings. Period labels are now also derived from the job times when reading, replacing timestamp labels that older files stored

### Changed
- The Python package is renamed from `slurm-dashboard` to `slurm-usage-history`, the repository's name, because `slurm-dashboard` on PyPI belongs to another project. The commands stay `slurm-dashboard`, `slurm-dashboard-server` and `slurm-dashboard-wait-times`, so cron lines and config files are unchanged. Agents installed with uv under the old name need one reinstall: `uv tool uninstall slurm-dashboard`, then install `slurm-usage-history[agent]` from the repository (see Cluster Setup)

### Security
- Install instructions no longer install `slurm-dashboard` from PyPI. That name on PyPI belongs to another project (andropar/slurmboard), so the quick start, the installation guide (including the service-user install of a production server) and the agent guide installed that software instead of this dashboard. Every install now names the GitLab repository; the PyPI publishing guide, the PyPI badges and the `sdrwacker/` repository URLs are removed. A test fails on any install command that does not name this project's repository, a wheel or the checkout

## [0.8.9] - 2026-12-07

### Fixed
- Weekly, monthly and yearly charts failed with a server error for data stored without period columns, such as the demo cluster's: the datastore labelled the periods differently from upload and from the chart axis. Both now use one derivation

### Added
- The agent's configuration sync uploads the cluster's capacity history from SLURM accounting (`sacctmgr show event event=cluster`) in full on every sync, and the dashboard stores it per cluster
- The cluster gauges use the capacity SLURM recorded for each period of the range, so past ranges keep their old hardware; clusters without a history use the last sync, and the caption says which
- Time-series charts mark the days on which the cluster's hardware changed, with a label of what changed

### Changed
- `slurm-dashboard run` syncs the cluster configuration on every run; `--no-sync-config` skips it and `--sync-config` is still accepted. A cron line without `--sync-config` left the configuration unsynced, which went unnoticed for months on DAIC

## [0.8.8] - 2026-12-07

### Added
- The cluster list warns when an active cluster's configuration sync is more than 7 days old or never happened

### Fixed
- A new cluster appears in the dashboard with its first upload; its data directory was only found at startup, so it stayed invisible, or listed without a date range, until the service restarted

### Security
- The admin token is an `HttpOnly`, `SameSite=Strict` cookie instead of a value in the page's `localStorage`, where any script running in the page could read it; Bearer headers are no longer accepted on admin routes
- The container image builds and serves the frontend itself, runs as an unprivileged user without auto-reload, and pins its base images by digest; compose publishes ports on `127.0.0.1` only, and the separate nginx frontend image is removed. The install guide creates `.env` with mode 600

### Changed
- CI, the GitLab mirror, the container images and the production deployment run Python 3.12; 3.11 stays supported. GitLab CI ran Python 3.10, which the package does not support, and Node 20, which cannot build plotly.js 4
- The cluster setup guide explains how to see that a cluster's configuration sync has stopped while its jobs still arrive, and the utilization page states that one capacity per node, from the last sync, is used for every date range
- The proxy examples forward every path to the dashboard and no longer set `X-Frame-Options`: a proxy that serves the frontend from disk sends pages without the Content-Security-Policy, whose `frame-ancestors` replaces `X-Frame-Options`

## [0.8.7] - 2026-12-07

### Security
- The documentation no longer publishes an internal code review, the stale `public/` build or Google Fonts requests; the stale prebuilt frontend in `backend/app/static/` is no longer tracked, so packages always carry a fresh build
- Every response carries a Content-Security-Policy that limits scripts, styles, images and requests to the dashboard's origin and forbids framing by other sites
- The interactive API documentation (`/docs`, `/redoc`, `/openapi.json`) is off under production rules, because it listed every admin route to anonymous visitors

## [0.8.6] - 2026-12-07

### Security
- After SAML login and logout the dashboard redirects only to its own pages or to an origin in `CORS_ORIGINS`; `redirect_to` and `RelayState` pointing elsewhere redirect to `/`. A crafted login link could send a user to another site after a genuine sign-in
- `sync-config` uploads set only the documented cluster, partition and account fields; other fields are ignored. An agent key could overwrite the cluster's contact, owner, URL and location set in the admin panel
- Server errors (500) return only the name of the failed operation; exception text and tracebacks, which named file paths and library internals, go to the error log only
- Charts show account, partition, node and user names as plain text; Plotly markup in a name reported by an agent could add links to charts shown to every user

## [0.8.5] - 2026-12-07

### Added
- Archiving a decommissioned cluster: its keys are deleted, so no agent can upload to it, and its history stays visible in the dashboard, marked "(archived)". Restoring makes it active again without a key
- A default cluster, set on the admin cluster list: the dashboard opens on it instead of the first cluster in the list

## [0.8.4] - 2026-12-07

### Removed
- Legacy `API_KEYS`. They were not bound to a cluster, so a holder could write any cluster's history and create clusters by naming them. Every upload now needs a per-cluster key from the admin panel; move an agent that uses a legacy key to a deploy key first. `API_KEYS` in `.env` is now ignored; delete it

## [0.8.3] - 2026-12-06

### Removed
- The password login: `ADMIN_USERS`, `/api/admin/login`, the username and password form and `backend/create_admin.py`. Superadmins sign in through SAML; the first superadmin comes from `SUPERADMIN_EMAILS`. With `ENVIRONMENT=development` and SAML off, the admin login page opens the admin panel without a login. `ADMIN_USERS` in `.env` is now ignored; delete it

### Fixed
- The cluster table's action buttons line up: Delete no longer shifts with the Activate or Deactivate label, Open has no underline, and the buttons are centred in taller rows

## [0.8.2] - 2026-12-05

### Security
- A SAML login logs only the names of the released attributes. Before, the service log recorded every user's NameID and attribute values on each login

### Fixed
- SAML admins whose IdP releases no mail address or `eduPersonPrincipalName`, such as TU Delft's, were refused the admin role since 0.7.6. With the new `SAML_UID_DOMAIN` setting the netid is compared as `<netid>@<domain>` again; set it only for a single institution's own IdP, never a federation hub

## [0.8.1] - 2026-12-05

### Security
- The dashboard refuses to start without `ENABLE_SAML=true` unless `ENVIRONMENT` is `development` or `dev`. Before, a deployment that left SAML off served every page, including per-user data, to anyone who could reach it. Production rules (HTTPS for SAML logins, strict SAML settings) now apply to every other `ENVIRONMENT` value, including `staging` and misspelt values; before, only `production` and `prod` got them. Docker Compose passes `ENVIRONMENT` and `ENABLE_SAML` through; run it with `ENVIRONMENT=development` for a local trial
- Roles are enforced by the API. Every admin panel route requires the superadmin role, looked up on each request; admins are refused the admin panel token. Before, any admin could manage clusters and keys and rewrite the admin email list, including promoting themselves
- Per-user data is served to admins only. For other users `/api/dashboard/metadata` returns no usernames, `/api/dashboard/filter` omits the `User` column, and filtering by user or colouring by User returns 403. Before, only the interface hid colour by User, and every logged-in user could list usernames and filter charts by user

### Fixed
- The admin login page offers SAML sign-in and says why a signed-in user is not let into the panel; it used to fall back to the password form without a reason, which hid that a SAML identity no longer matched the admin list

## [0.8.0] - 2026-12-04

### Removed
- `scripts/consolidate_data.py`. It consolidated `weekly-data/` files, a layout ingest no longer writes; on the production host its cron job never ran. It also deleted source files it had failed to read and overwrote an unreadable yearly file

### Fixed
- An upload no longer overwrites a yearly history file that cannot be read; it fails and leaves the file unchanged. Before, a read error replaced the year's history with the uploaded jobs. Yearly files are written beside the old file and renamed over it, under a lock per cluster directory, so concurrent uploads lose no jobs
- A `clusters.json` that cannot be parsed stops the dashboard at startup instead of being read as empty, which made the next write erase every cluster, key hash and the admin list. Writes go through a temporary file renamed over the old one, with mode `0600`, under a lock shared by all worker processes; the admin email list is written the same way
- New setting `CLUSTER_DB_PATH`. The default is still `data/clusters.json` in the checkout, now independent of the working directory. Docker Compose sets it on the `/data` volume; before, the file lived in the container's writable layer and was lost when the container was recreated. To keep existing keys, copy `/app/data/clusters.json` from the old container to `./data/clusters.json` before recreating it
- The DuckDB datastore receives the active clusters from the backend instead of searching four hard-coded locations for `clusters.json`

## [0.7.9] - 2026-12-03

### Security
- DuckDB's extension directory is created with `mkdtemp` (mode `0700`, unpredictable name) instead of `/tmp/.duckdb-<pid>`, which another local user could create in advance and fill with extensions the dashboard then loads

### Changed
- Release pull requests run `pip-audit` and `npm audit` over the lockfiles and fail on any advisory not accepted with a reason in `audit-ignore.toml`. PYSEC-2024-161 is accepted: it maps CVE-2024-52338, a flaw in the Apache Arrow R package, to pyarrow
- ruff enforces the `S` (bandit) and `T20` (print) rules. Backend configuration errors and unreadable admin lists in `clusters.json` are logged instead of printed or ignored. The unused `print_column_info_in_markdown` helper and the `tabulate` dependency are removed
- GitHub CI blocks merges: backend tests no longer pass when failing, and ruff, mypy, vulture, eslint and vitest run on every pull request, as they did only on GitLab. Actions are pinned to commit SHAs and the workflow token is read-only
- gitleaks scans every tracked file and the commits of each pull request in CI, and staged changes in pre-commit; a custom rule catches bcrypt hashes, which the default rules miss
- `.gitignore` lists dotfiles explicitly instead of ignoring every one, so shared configuration such as `.dockerignore` and `frontend/.gitignore` is tracked. `.dockerignore` keeps `.env` files, `data/` directories, `certs/` and key files out of image builds

## [0.7.8] - 2026-12-02

### Security
- Plaintext API keys left by earlier versions are hashed when the dashboard starts, including those of inactive clusters and of agents that have not submitted since hashing was introduced; before, they were hashed only on their next use

### Fixed
- Plaintext deploy keys are hashed when the dashboard starts, as the 0.7.7 notes state; in 0.7.7 this happened only at the first admin or agent request

## [0.7.7] - 2026-12-02

### Security
- The agent no longer takes keys as command-line arguments, where other users of a login node can read them from the process list. `setup` reads the deploy key from `SLURM_DASHBOARD_DEPLOY_KEY` and `create-config` the API key from `SLURM_DASHBOARD_API_KEY`, each falling back to a hidden prompt. `--deploy-key` and `--api-key` are removed and fail with a message naming the variable; the setup command in the admin panel uses the variable
- `config.json` is created with mode `0600` instead of being written first and restricted afterwards
- The agent refuses `http://` dashboard URLs except for `localhost`, `127.0.0.1` and `::1`, so its key is not sent unencrypted
- Deploy keys are stored as SHA-256 hashes instead of plaintext in `clusters.json`, so a reader of the file cannot use an unexpired deploy key to obtain a cluster's API key. Existing plaintext deploy keys are hashed at startup

## [0.7.6] - 2026-12-02

### Security
- react-router 7.18.7 (GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj, high) in the frontend
- cross-spawn 7.1.2 (GHSA-ghv9-86vm-4v8m, critical) in the frontend build tooling; not part of the served bundle
- The declared pyarrow range now starts at 14.0.1, excluding versions affected by CVE-2023-47248 (deserialisation of untrusted extension types). The lockfile already used 14.0.2; the floor protects installs without the lock. The unused `backend/requirements.txt` (`pyarrow>=13.0.0`) is removed. A test fails when any declared range admits a vulnerable pyarrow
- SAML responses are accepted only for a login started at `/saml/login` in the same browser: the AuthnRequest ID travels in a signed cookie and must equal the response's `InResponseTo`. Captured or IdP-initiated responses are rejected. Logins that start at the IdP portal instead of the dashboard no longer work
- With `ENVIRONMENT=production`, SAML refuses settings with `strict` false or `debug` true. Check `saml/settings.json` on each deployment before upgrading; a non-strict file stops all SAML logins
- SAML admin rights are granted only for the released mail address or the scoped `eduPersonPrincipalName`. Previously a user whose mail was not on the admin lists was also checked as `<uid>@tudelft.nl`, so in a federation a user of another institution with the same `uid` as an admin's netid became admin. Admins listed by netid address must have that address released as mail or `eduPersonPrincipalName`
- `/saml/me` no longer prints the admin lists and the user's attributes to standard output
- `docker-compose.yml` no longer sets a fixed password admin; `ADMIN_USERS` is taken from the environment. The configuration guide no longer shows a complete password hash. Any deployment that copied either value has an admin whose hash is public and should replace it
- A test fails when any tracked file contains a complete bcrypt hash or `docker-compose.yml` sets a credential variable to a literal value

## [0.7.5] - 2026-12-02

### Security
- dnspython 2.9.2 (GHSA-vvf4-9x63-8xvv, high) and opentelemetry-api 1.45.2 (GHSA-mf5v-w3w3-f6cg, medium) in the backend, for installs from `uv.lock`. Both are pinned only in the lockfile; an install with `pip install` or `uv pip install` keeps an older version already present. The DAIC production deploy installed that way and ran dnspython 2.8.0 until its deploy was changed to `uv sync --frozen` and 0.7.6 was redeployed
- follow-redirects 1.16.2 (GHSA-mrwp-f3q8-3g9p, high) in the frontend
- minimatch 11.0.8 with typescript-eslint (GHSA-cf2h-pxjq-68xw) in the frontend lint tooling; not part of the served bundle

## [0.7.4] - 2026-12-02

### Security
- Removed `DELETE /api/admin/config/{name}/cleanup`, which deleted any directory named in the URL under the data path, including the data root (`.`) and its parent (`..`), for any admin. No page used it; the demo cluster is still replaced when it is regenerated

## [0.7.3] - 2026-10-28

### Changed
- Python 3.11 is the minimum supported version. The fixed releases of Pillow, filelock and dnspython for the open security advisories require Python 3.11, so on 3.10 the vulnerable versions could not be replaced. Existing installations on Python 3.10, including the cluster agent's pip route, must move to 3.11 or 3.12
- The frontend uses plotly.js 4 and vitest 4. plotly.js 4 requires Node.js 22 to build, so building the frontend needs Node.js 22 or newer; the frontend Dockerfiles and CI use Node.js 22

### Security
- plotly.js 4 brings maplibre-gl 6.11 in place of a vulnerable 4.x, and vitest 4 replaces the vulnerable tinypool and @vitest/mocker
- The plotly.js 4 modebar button that uploads chart data to cloud.plotly.com is switched off for every chart, so usage data is not sent off the dashboard

### Fixed
- The P25-P75 band of the waiting-time and job-duration trend charts was filled straight across empty periods, so a gap next to a high percentile drew a large wedge. The band is now drawn per contiguous run of periods and leaves the same gap as the median line
- A waiting-time or job-duration trend with no measured period in the selected range made the dashboard go blank, because the trend arrived with a full time axis but without percentile values. The trend now carries every statistic, empty in every period
- The P25-P75 band of an isolated period had no width and was not visible. It is now drawn as a vertical bar from P25 to P75

## [0.7.2] - 2026-10-13

### Changed
- The CPU and memory efficiency charts span the full content width instead of half of it
- Nodes per Job has its own full-width row under the two jobs charts instead of sharing their row; per-job histograms over integer counts (nodes, CPUs, GPUs) draw one bar per value with a tick on every integer, instead of bars widened to the gap between sparse values

## [0.7.1] - 2026-10-13

### Fixed
- The cluster agent kept only jobs *submitted* inside its collection window after dropping running and pending jobs, so a job whose submit-to-end span exceeded the window (7 days) was never collected. Jobs are now selected by their end time, sacct is asked for the whole last day of the window, and `collection_window_days` from the agent config is honoured (it was written but never read)
- Changing the cluster reset the date range to the default six weeks and cleared every partition, account, user, QOS and state selection; the selections are now kept, dates clamped to the new cluster's data range and list selections reduced to the values the new cluster has (see docs/user-guide/dashboard.md)
- Hiding the filter sidebar left the dashboard content at its sidebar-adjacent width with an empty band on the right; the content now spans the full row when the sidebar is hidden
- Time-series charts skipped periods in which no job started and drew a straight line between the neighbouring periods. The time axis now covers the whole selected range: counts and sums show zero in empty periods, averages and efficiencies leave a gap (see docs/user-guide/dashboard.md)

### Security
- Python and npm lockfiles are refreshed within the declared version ranges, which resolves the open dependabot alerts for axios, react-router, js-yaml, postcss, nanoid, urllib3, cryptography, PyJWT, pymdown-extensions, virtualenv, anyio and mkdocs-material. The remaining advisories need major upgrades of vitest and plotly.js and are not included

### Changed
- Repository links point at the GitHub mirror `sorenwacker/slurm-usage-history`; the previously linked `tudelft-reit/slurm-dashboard` repository does not exist. README badges show the latest release, PyPI version, and test status. `SECURITY.md`, `CONTRIBUTING.md`, and `CITATION.cff` are added

## [0.7.0] - 2026-09-03

### Security
- Dashboard filter values (dates, partitions, accounts, users, QOS, states) and the hostname were interpolated into DuckDB SQL; an unauthenticated request could read or write server files through `read_text` and `COPY`. Values are now bound parameters and the hostname must be a known cluster
- The admin JWT signing key defaulted to a fixed string in code, so anyone could mint a superadmin token for a deployment that did not set `ADMIN_SECRET_KEY` (the Docker quick start and `.env.example` did not). There is no default anymore: an unset or placeholder key is replaced by a random key at startup with a logged warning, and a token is accepted only when its subject is a configured admin
- Agent uploads used the client-supplied filename as a path, so a cluster key could write `.parquet` files outside its own cluster directory. The filename must be a single path component and the content must be valid parquet
- `POST /api/data/ingest` used the body `hostname` as a directory without checking it against the API key's cluster, so any cluster key could write another cluster's data or files outside `DATA_PATH`. The target directory is now the key's cluster; a different hostname is rejected with `403`

### Fixed
- Admin pages and the report view referenced seven CSS custom properties (`--white`, `--border-radius`, `--box-shadow`, `--border-color`, `--bg-color`, `--text-color`, `--card-bg`) that were never declared, so cards had no background or shadow, corners were square, and button labels inherited the page text color. They now use the declared design tokens; a test fails on any undeclared `var(--name)`
- Memory efficiency is weighted by job runtime; unweighted per-job ratios were dominated by sub-6-minute jobs (72% of DAIC jobs) and sat far below the actual occupancy
- Node utilization: jobs overlapping the window are counted for the overlapping hours only, multi-node jobs are split across their nodes instead of counted once per node, gauges are capacity-weighted over all configured nodes, and nodes without synced capacity are no longer normalized against default values (see docs/user-guide/utilization.md)
- Dashboard date filters are kept inside the cluster's data range: the initial start date is the first data point when the cluster has less than six weeks of data, and typed dates outside the range snap to the nearest bound
- Ingest endpoint crashed with 500 on jobs that never started (null Start) while deriving the week column; it now stores them with empty timing columns and logs the traceback on failure
- Exporter sent the literal string `None` as `Start`/`End` for jobs that never started, which made the dashboard reject the whole batch with 422

### Changed
- Dashboard summary cards carry one accent color per metric instead of a left border and a gradient top bar, and the wide-screen grid no longer leaves an empty fifth slot when memory data is absent; the footer's API documentation link and the loading screen no longer point at localhost
- Report preview and its sidebar controls use stylesheet classes instead of inline styles; the report page is one `.report-page` block that stays light in dark mode, fits narrow screens, and uses the shared metric colors for every chart. The unused `ReportGenerator` and `ReportOverview` components are removed
- Admin pages share one layout (header, navigation, theme toggle, logout) and one token-based stylesheet, so they follow the dashboard's fonts and colors and support dark mode; the four page-specific stylesheets with hardcoded Bootstrap colors are removed. Reload and demo results are shown as page messages instead of browser alert dialogs
- mypy is a configured gate (pre-commit hook and CI lint job) at mypy's default strictness; the 36 pre-existing errors are fixed. --strict reports 342 errors and remains tracked work
- Waiting-time bins match the job-duration grid (11 bins from < 30s to > 7d) in both the histogram and the stacked timeline, so waits of jobs that start near-immediately are separated from real queueing
- Dashboard grouped by resource: each of CPU, GPU, and Memory has one section with usage over time, distribution, per-node chart with its gauge, per-job histogram, and efficiency; node-chart options moved to the sidebar; Nodes per Job joined the Jobs group
- Lint is enforced: ruff and vulture run as pre-commit hooks and as a failing CI job; the repository is at zero findings with accepted rules documented in pyproject.toml; the dead Plotly-Dash app and legacy weekly-usage agent are removed
- API keys are stored hashed; the full key is shown once at creation, rotation, or deploy-key exchange, and the admin UI shows only its prefix afterwards. Existing plaintext keys are hashed on first use.
- `CLUSTER_CONFIG_PATH` setting moves the writable cluster configuration out of the git checkout; `backend/config/clusters.yaml` is no longer tracked (`clusters.example.yaml` documents the structure)
- Admin: one cluster page per cluster (`/admin/clusters/<name>`) with Overview, Nodes, Partitions, Accounts, and YAML tabs replaces the Cluster Details and Configuration pages; labels are edited in place per entry; the Auto-Generate action is removed
- `requires-python` bounded to `<3.13` because the pinned `pyarrow`/`numpy` have no wheels for 3.13; install commands pass `--python 3.12` and the conda instructions are replaced by uv and venv

### Added
- CPU efficiency: agent reports consumed core-time (`TotalCPU`); dashboard shows CPU efficiency over time and efficiency by account for CPU and memory
- `slurm-dashboard sync-config` and `run --sync-config`: agent reads cluster metadata, node hardware and features, partitions, and accounts from `scontrol` and `sacctmgr`; the dashboard merges them into `clusters.yaml` without generating descriptions or guessing node types from names
- Agent install command shown with uv (`uv tool install`) as well as pip in the admin panel and docs
- Memory usage charts: agent collects requested memory and peak RSS per job; dashboard shows memory-hours over time, memory efficiency, memory per job, and per-node memory utilization

## [0.6.0] - 2025-11-24

### Changed
- CPU and GPU charts aggregate by job start time; job and user charts aggregate by submit time
- Charts grouped by `color_by` show every group instead of the top 10; coloring active users by user shows every user
- Job count labels say "submitted jobs"; daily period axis labels include the day of the week
- Agent retries data submission more times with a longer timeout

### Fixed
- Date boundary filtering no longer leaks jobs across adjacent periods
- Date range and report selections show validation messages instead of failing silently

### Added
- Dashboard screenshot in the README and documentation

## [0.5.1] - 2025-11-21

### Fixed
- Compressed SLURM node notation (`gpu[01-04]`) in legacy data is expanded in the usage-by-node charts, keeping the original zero padding; malformed names such as `gpu[30` and `14-15]` no longer raise errors
- Node lists were expanded twice and node names normalized during chart generation, which produced duplicate and misnamed nodes

## [0.5.0] - 2025-11-20

Deploy Key System & Security Enhancements

### Added
- Deploy key system for secure one-time agent setup with 7-day expiration
- One-command agent setup: `slurm-dashboard setup --api-url URL --deploy-key KEY`
- IP address tracking for deploy key usage with proxy support (X-Forwarded-For, X-Real-IP)
- Dedicated cluster details page at `/admin/clusters/{id}` for key management
- Deploy key status display (Valid/Used/Expired) in admin panel
- Custom SLURM icon with #09a4d6 background color
- Admin user management stored in database instead of .env file

### Changed
- Default data collection period increased from 7 to 14 days
- Sensitive API keys and deploy keys moved from cluster list to dedicated details page
- Agent installation command updated to use GitLab repository
- Improved key rotation workflow with better UI/UX

### Security
- Deploy keys expire after 7 days and can only be used once
- Deploy key exchange tracked with timestamp and IP address
- API keys no longer visible in main cluster list view
- Config files created with 0600 permissions (user-readable only)

### Fixed
- Missing timedelta import in cluster database module
- Agent installation command now uses correct GitLab repository URL
- Package name corrected from slurm-usage-history to slurm-dashboard

## [0.4.2] - 2025-11-XX

### Added
- Docker development environment improvements
- Cluster filtering enhancements

## [0.4.1] - 2025-11-XX

### Added
- Various bug fixes and improvements

## [0.4.0] - 2025-11-XX

### Added
- Admin panel with cluster management
- Multi-cluster support with API key authentication
- Demo cluster generation with synthetic data
- User management interface

## [0.3.0-rc1] - 2024-11-10

Release Candidate for v0.3.0 - ready for testing and feedback.

### Added
- Modern **DuckDB-powered backend** for 95% memory reduction (13GB → 1.1GB)
- **React + TypeScript frontend** with Vite build system
- **FastAPI backend** replacing legacy Flask/Dash
- **Integrated frontend distribution** - pre-built frontend included in Python package
- **Single-command deployment** - `pip install slurm-dashboard[web]` includes everything
- **Dynamic filter population** - filters now only show values from selected date range
- **Column name normalization** for consistent data processing across parquet files
- **Timing column support** - waiting times and job duration charts now working
- **Shared datastore singleton** for efficient memory management across workers
- **Modern pyproject.toml** with optional extras: `[agent]`, `[web]`, `[all]`
- **Comprehensive documentation** - INSTALL.md, QUICKSTART.md guides
- **New CLI commands**: `slurm-dashboard-agent`, `slurm-dashboard`, `slurm-dashboard-wait-times`
- **Simplified backend startup** - `slurm-dashboard` command with sensible defaults
- **Query caching** for 5-minute cache of chart data
- **SAML 2.0 authentication** for enterprise SSO
- **PDF report generation** with customizable templates
- **Ansible playbooks** for automated deployment
- **Environment-based configuration** via .env files
- **Proper logging** throughout the codebase

### Changed
- **Package renamed** from `slurm-usage-history` to `slurm-dashboard`
- **Installation method** now supports pip extras: `pip install slurm-dashboard[web]`
- **Query performance** improved ~15x for yearly data queries
- **Startup time** reduced from 45s to 30s (33% faster)
- **Code quality** - replaced all `print()` with proper `logging` calls
- **Line length** standardized to 120 characters (from 200)
- **Python requirement** bumped to 3.10+ for modern type hints

### Removed
- Debug print statements from production code
- Unnecessary verbose logging
- Legacy pandas-only datastore (kept as fallback)

### Fixed
- **500 errors** on charts endpoint caused by separate datastore instances
- **Empty graphs** when selecting periods without filter value data
- **Column name mismatches** between parquet files (CPU-hours vs CPUHours)
- **Timing data not appearing** in charts (WaitingTime [h] vs WaitingTimeHours)
- **DuckDB extension conflicts** between gunicorn workers
- **Account formatter** method name error
- **Week normalization** for StartYearWeek timestamps
- **Test suite compatibility** with pandas FutureWarnings and chart format validation
- **Chart generation tests** now properly validate pie, bar, stacked, and trends formats

### Performance
- **Memory**: 13GB → 1.1GB (92% reduction)
- **Query time**: 8-12s → 0.3-0.8s for yearly data (~15x faster)
- **Scalability**: Now supports TB+ datasets without OOM errors
- **Thread safety**: Per-process DuckDB connections
- **Auto-refresh**: Efficient file change detection

### Security
- Added SAML 2.0 authentication support
- Environment-based secrets management
- Read-only filesystem protection
- HTTPS/TLS support in deployment guides
- CORS configuration

## [0.2.0] - 2024-11-XX (Previous React Migration)

### Added
- React frontend with TypeScript
- FastAPI backend
- Interactive Plotly.js charts
- Advanced filtering and aggregations

### Changed
- Migrated from Dash to React
- API restructured to RESTful design

## [0.1.0] - 2024-XX-XX (Initial Dash Version)

### Added
- Initial Dash-based dashboard
- Pandas datastore implementation
- SLURM data collection scripts
- Basic visualization capabilities

---

## Migration Guide

### From v0.1.0 (Dash) to v0.3.0 (DuckDB)

**Installation:**
```bash
# Old
pip install slurm-usage-history

# New
pip install slurm-dashboard[web]
```

**CLI Commands:**
```bash
# Old
slushi-dashboard

# New
slurm-dashboard  # Or use uvicorn directly
```

**Configuration:**
```bash
# Old
export SLURM_DATA=/data

# New
export DATA_PATH=/data/slurm-usage
```

**Data Collection:**
```bash
# Old
slushi-get-weekly-usage

# New
slurm-dashboard-agent --output /data/slurm-usage/$(hostname)
```

**Memory Requirements:**
- Old: ~13GB RAM for 2M jobs
- New: ~1.1GB RAM for same dataset

### Breaking Changes

1. **Package name**: `slurm-usage-history` → `slurm-dashboard`
2. **CLI commands**: All commands renamed with `slurm-` prefix
3. **Environment variables**: `SLURM_DATA` → `DATA_PATH`
4. **Python version**: Now requires Python 3.10+

### Backward Compatibility

The DuckDB datastore is fully backward compatible with existing parquet files. No data migration needed - just update the package and restart!

---

## Roadmap

### v0.4.0 (Q1 2025)
- [ ] Multi-cluster aggregated view
- [ ] User quota tracking
- [ ] Email notifications for quota limits
- [ ] Historical trend forecasting

### v0.5.0 (Q2 2025)
- [ ] Cost/chargeback reporting
- [ ] GPU utilization deep-dive
- [ ] Node efficiency metrics
- [ ] Custom dashboard widgets

### v1.0.0 (Q3 2025)
- [ ] Production-ready stable release
- [ ] Full RBAC implementation
- [ ] Multi-tenancy support
- [ ] Comprehensive test coverage (>80%)

---

## Deprecation Notices

### Deprecated in v0.3.0

- **Legacy Dash dashboard** (`slurm-dashboard-legacy` command) will be removed in v1.0.0
- **Pandas-only datastore** will be removed when DuckDB is fully stable (v1.0.0)
- **Old CLI command names**:
  - `slushi-*` commands deprecated, use new `slurm-dashboard-*` commands
  - `slurm-agent` deprecated, use `slurm-dashboard-agent`
  - `slurm-backend` deprecated, use `slurm-dashboard`
  - `slurm-waiting-times` deprecated, use `slurm-dashboard-wait-times`
  - Old names will be removed in v1.0.0

---

## Contributors

- Sören Wacker (@sdrwacker) - Lead Developer
- Claude Code (Anthropic) - Code refactoring and documentation assistance
- REIT Team - Testing and feedback
- DAIC Users - Feature requests and bug reports

---

## Links

- [GitLab Repository](https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history)
- [Issue Tracker](https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history/-/issues)
- [Documentation](../index.md)
- [Installation Guide](../getting-started/installation.md)
- [Quick Start](../getting-started/quickstart.md)
