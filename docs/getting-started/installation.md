# Installation Guide - SLURM Dashboard

Modern web dashboard for SLURM cluster usage analytics with DuckDB-powered data processing.

## Quick Start

### From GitLab

The package is `slurm-usage-history`; it installs the commands `slurm-dashboard`, `slurm-dashboard-server` and `slurm-dashboard-wait-times`. Install it from the GitLab repository as shown; it is not on PyPI. The name `slurm-dashboard` on PyPI belongs to another project ([andropar/slurmboard](https://github.com/andropar/slurmboard), a Flask app for managing Slurm jobs), so installing `slurm-dashboard` from PyPI gives you that software instead of this dashboard.

**With pip:**
```bash
# Latest from main branch - core only
pip install git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git

# With agent extra
pip install "slurm-usage-history[agent] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"

# With web extra
pip install "slurm-usage-history[web] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"

# Everything
pip install "slurm-usage-history[all] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"

# Specific tag/version
pip install "slurm-usage-history[all] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@v0.3.0"

# Specific commit
pip install "slurm-usage-history[all] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@382c032"
```

**With uv (faster):**
```bash
# Everything from latest
uv pip install "slurm-usage-history[all] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"

# Specific version
uv pip install "slurm-usage-history[all] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@v0.3.0"
```

**Note:** GitLab installation requires git to be installed and GitLab access configured.

## Installation Scenarios

### 1. Cluster Agent (Data Collection)

Install on SLURM head node or compute node with `sacct` access:

```bash
pip install "slurm-usage-history[agent] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"
```

**Usage:**
```bash
# One-time setup with a deploy key from the admin panel
SLURM_DASHBOARD_DEPLOY_KEY=deploy_xxx slurm-dashboard setup --api-url https://your-dashboard.example.com

# Collect and upload job data (last 7 days by default)
slurm-dashboard run --config config.json
```

**Automated Collection (cron):**
```bash
# Add to crontab: daily at 2 AM, keeping the cluster configuration synced
0 2 * * * $HOME/.local/bin/slurm-dashboard run --config $HOME/config.json >> $HOME/agent.log 2>&1
```

See the [Cluster Setup Guide](../user-guide/cluster-setup.md) for the full setup.

### 2. Web Dashboard

Install on dashboard server:

```bash
pip install "slurm-usage-history[web] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"
```

**Requirements:**
- Python 3.11+
- Access to data directory (e.g., NFS mount)
- For production: systemd, optional nginx/apache for reverse proxy

**Quick Test:**
```bash
# Set data path
export DATA_PATH=/data/slurm-usage

# Start backend with integrated frontend
slurm-dashboard
```

The `[web]` extra includes the pre-built React frontend served directly by FastAPI.

**Production Deployment:**

See [deployment guide](#production-deployment) below.

### 3. Development Environment

```bash
# Clone repository
git clone https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git
cd slurm-usage-history

# Install with uv (recommended)
uv pip install -e ".[all,dev]"

# Or with pip
pip install -e ".[all,dev]"
```

## Production Deployment

### Using Ansible (Recommended)

We provide Ansible playbooks for automated deployment:

```bash
cd ansible
ansible-playbook -i inventory.yml playbook.yml
```

See [https://gitlab.ewi.tudelft.nl/sdrwacker/slurm-usage-history-ansible](https://gitlab.ewi.tudelft.nl/sdrwacker/slurm-usage-history-ansible) for configuration options.

### Container image

`docker/Dockerfile.backend` builds the frontend and installs the backend from `uv.lock`; the backend serves both on port 8100. The image runs as an unprivileged user and starts uvicorn without auto-reload. Behind a TLS proxy, set `FORWARDED_ALLOW_IPS` to the proxy's address so the dashboard trusts its `X-Forwarded-Proto` and sees requests as HTTPS; without it only `127.0.0.1` is trusted. Keep `DATA_PATH`, `CLUSTER_DB_PATH` and `CLUSTER_CONFIG_PATH` on a volume. All base images are pinned by digest.

### Manual Deployment

#### 1. Backend Setup

```bash
# Create user
sudo useradd -r -s /bin/bash -d /opt/slurm-dashboard slurmusage

# Install package
sudo -u slurmusage pip install "slurm-usage-history[web] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"

# Create the environment file readable only by the service user; tee keeps this mode
sudo install -m 600 -o slurmusage -g slurmusage /dev/null /opt/slurm-dashboard/.env
sudo tee /opt/slurm-dashboard/.env << EOF
DATA_PATH=/data/slurm-usage
API_PREFIX=/api
AUTO_REFRESH_INTERVAL=600
# Required: the dashboard refuses to start without SAML; create the settings in step 3
ENABLE_SAML=true
SAML_SETTINGS_PATH=/opt/slurm-dashboard/saml/settings.json
SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(64))")
ADMIN_SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(64))")
EOF

# Create systemd service
sudo tee /etc/systemd/system/slurm-dashboard-backend.service << EOF
[Unit]
Description=SLURM Dashboard Backend API
After=network.target

[Service]
Type=simple
User=slurmusage
Group=slurmusage
WorkingDirectory=/opt/slurm-dashboard
Environment="PATH=/opt/slurm-dashboard/.venv/bin"
Environment="PYTHONUNBUFFERED=1"
EnvironmentFile=/opt/slurm-dashboard/.env
ExecStart=/opt/slurm-dashboard/.venv/bin/gunicorn \\
    backend.app.main:app \\
    --workers 4 \\
    --worker-class uvicorn.workers.UvicornWorker \\
    --bind 127.0.0.1:8100 \\
    --timeout 120
Restart=always
RestartSec=10s

[Install]
WantedBy=multi-user.target
EOF

# Enable; start it once the SAML settings from step 3 exist
sudo systemctl daemon-reload
sudo systemctl enable slurm-dashboard-backend
```

#### 2. Nginx Reverse Proxy (Optional)

For HTTPS/TLS termination:

```bash
sudo tee /etc/nginx/sites-available/slurm-dashboard << 'EOF'
server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate /etc/ssl/certs/your-cert.pem;
    ssl_certificate_key /etc/ssl/private/your-key.pem;

    # Proxy all requests to FastAPI (serves both frontend and API)
    location / {
        proxy_pass http://127.0.0.1:8100;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
EOF

sudo ln -s /etc/nginx/sites-available/slurm-dashboard /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

FastAPI serves both the frontend and API endpoints.

#### 3. SAML Authentication

```bash
# Install python3-saml
pip install python3-saml

# Create SAML settings
sudo mkdir -p /opt/slurm-dashboard/saml
sudo tee /opt/slurm-dashboard/saml/settings.json << EOF
{
  "strict": true,
  "debug": false,
  "sp": {
    "entityId": "https://your-domain.com/saml/metadata",
    "assertionConsumerService": {
      "url": "https://your-domain.com/saml/acs",
      "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"
    },
    "singleLogoutService": {
      "url": "https://your-domain.com/saml/sls",
      "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
    },
    "NameIDFormat": "urn:oasis:names:tc:SAML:1.1:nameid-format:unspecified"
  },
  "idp": {
    "entityId": "https://your-idp.com/saml/metadata",
    "singleSignOnService": {
      "url": "https://your-idp.com/saml/sso",
      "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
    },
    "x509cert": "YOUR_IDP_CERTIFICATE"
  }
}
EOF

# Start the backend
sudo systemctl start slurm-dashboard-backend
```

## Data Directory Structure

Job history lives under `DATA_PATH`, one directory per cluster and one parquet file per submit year:

```
<DATA_PATH>/
├── CLUSTER1/
│   └── data/
│       ├── jobs_2025.parquet
│       └── jobs_2026.parquet
└── CLUSTER2/
    └── data/
        └── jobs_2026.parquet
```

The dashboard writes these files when agents upload data. Each upload is merged into the file of each job's submit year, and a job already stored is replaced by its newer record. The new file is written beside the old one and renamed over it, under a lock per cluster directory. If an existing yearly file cannot be read, the upload fails with an error and the file is left unchanged. The dashboard still reads clusters stored in the older `weekly-data/` layout.

## Configuration

### Environment Variables

Backend configuration via `.env` file:

```bash
# Required
DATA_PATH=/data/slurm-usage
ADMIN_SECRET_KEY=<random string; without it admin sessions end on every restart>

# Optional
API_PREFIX=/api
AUTO_REFRESH_INTERVAL=600  # seconds

# SAML: required unless ENVIRONMENT=development, which makes every page public
ENABLE_SAML=true
SAML_SETTINGS_PATH=/path/to/saml/settings.json

# CORS (optional)
CORS_ORIGINS=https://your-domain.com,https://other-domain.com
```

### Frontend Configuration

The dashboard serves the frontend and the API from one origin, and its Content-Security-Policy allows requests only to that origin. A production build therefore needs no `VITE_API_URL`: without it the frontend calls the API on its own origin. The development server (Vite, port 5173) calls `http://localhost:8100`.

## Troubleshooting

### Backend won't start
```bash
# Check logs
sudo journalctl -u slurm-dashboard-backend -n 100 --no-pager

# Check data path
ls -la $DATA_PATH

# Test DuckDB
python3 -c "import duckdb; print('DuckDB OK')"
```

### High memory usage
- Ensure using DuckDB backend (not legacy Pandas)
- Reduce workers: `--workers 2`
- Check data size: `du -sh $DATA_PATH`

### Frontend build fails
```bash
# Check Node.js version
node --version  # Should be 22+

# Clear cache and rebuild
rm -rf node_modules dist
npm install
npm run build
```

### Charts show no data
- Check date range matches data availability
- Verify filter values exist in the period
- Check browser console for API errors
- Test backend directly: `curl http://localhost:8100/api/dashboard/metadata`

## Upgrading

```bash
# Backup data (optional)
cp -r /data/slurm-usage /data/slurm-usage.backup

# Upgrade package
pip install --upgrade "slurm-usage-history[web] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git"

# Rebuild frontend (if using web extra)
cd frontend
npm install
VITE_API_URL=https://your-domain.com npm run build

# Restart services
sudo systemctl restart slurm-dashboard-backend
sudo systemctl reload nginx
```

## Performance Tuning

### DuckDB Configuration

For large datasets (>100GB), tune DuckDB settings:

```python
# In backend config
DUCKDB_MEMORY_LIMIT=8GB
DUCKDB_THREADS=4
```

### Gunicorn Workers

Adjust based on CPU cores:

```bash
# Rule of thumb: (2 x cores) + 1
--workers 9  # for 4-core machine
```

## Security Considerations

1. **SAML Authentication**: Recommended for production
2. **HTTPS**: Required for SAML and security
3. **File Permissions**: Restrict data directory access
4. **Firewall**: Only expose port 443 (HTTPS)
5. **Updates**: Regularly update dependencies

## Support

- Issues: https://gitlab.ewi.tudelft.nl/sdrwacker/slurm-usage-history/-/issues
- Documentation: https://gitlab.ewi.tudelft.nl/sdrwacker/slurm-usage-history
