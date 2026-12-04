"""Agent credentials stay out of argv, config files are private from creation, and keys travel only over HTTPS."""

import json
import os
import stat

import pytest

from slurm_usage_history import private_file
from slurm_usage_history.scripts import agent_credentials, cluster_agent, exporter

HTTPS_URL = "https://dash.example.org"


class _Exchanged:
    status_code = 200
    text = ""

    @staticmethod
    def json():
        return {"api_key": "api-key-from-server", "cluster_name": "CLUSTER"}


@pytest.fixture
def posts(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # a command without -o writes config.json to the working directory
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return _Exchanged()

    monkeypatch.setattr(cluster_agent.requests, "post", fake_post)
    monkeypatch.delenv("SLURM_DASHBOARD_DEPLOY_KEY", raising=False)
    monkeypatch.delenv("SLURM_DASHBOARD_API_KEY", raising=False)
    return calls


def run_cli(monkeypatch, *argv):
    monkeypatch.setattr("sys.argv", ["slurm-dashboard", *argv])
    cluster_agent.main()


def no_prompt(_prompt=""):
    pytest.fail("must not prompt")


@pytest.mark.parametrize(
    ("argv", "variable"),
    [
        (["setup", "--api-url", HTTPS_URL, "--deploy-key", "deploy_abc"], "SLURM_DASHBOARD_DEPLOY_KEY"),
        (["create-config", "--api-url", HTTPS_URL, "--api-key", "secret"], "SLURM_DASHBOARD_API_KEY"),
    ],
)
def test_key_options_are_refused_with_the_variable_named(monkeypatch, capsys, posts, argv, variable):
    with pytest.raises(SystemExit) as exit_info:
        run_cli(monkeypatch, *argv)

    assert exit_info.value.code != 0
    assert variable in capsys.readouterr().err
    assert posts == []


def test_setup_reads_the_deploy_key_from_the_environment(monkeypatch, tmp_path, posts):
    monkeypatch.setenv("SLURM_DASHBOARD_DEPLOY_KEY", "deploy_abc")
    monkeypatch.setattr(agent_credentials.getpass, "getpass", no_prompt)

    run_cli(monkeypatch, "setup", "--api-url", "https://dash.example.org", "-o", str(tmp_path / "config.json"))

    assert posts[0][1]["data"] == {"deploy_key": "deploy_abc"}
    assert json.loads((tmp_path / "config.json").read_text())["api_key"] == "api-key-from-server"


def test_setup_prompts_for_the_deploy_key_when_the_variable_is_unset(monkeypatch, tmp_path, posts):
    monkeypatch.setattr(agent_credentials.getpass, "getpass", lambda _prompt="": "deploy_typed")

    run_cli(monkeypatch, "setup", "--api-url", "https://dash.example.org", "-o", str(tmp_path / "config.json"))

    assert posts[0][1]["data"] == {"deploy_key": "deploy_typed"}


def test_create_config_reads_the_api_key_from_the_environment(monkeypatch, tmp_path, posts):
    monkeypatch.setenv("SLURM_DASHBOARD_API_KEY", "api_env")
    monkeypatch.setattr(agent_credentials.getpass, "getpass", no_prompt)

    run_cli(monkeypatch, "create-config", "--api-url", "https://dash.example.org", "-o", str(tmp_path / "c.json"))

    assert json.loads((tmp_path / "c.json").read_text())["api_key"] == "api_env"


def test_create_config_prompts_for_the_api_key(monkeypatch, tmp_path, posts):
    monkeypatch.setattr(agent_credentials.getpass, "getpass", lambda _prompt="": "api_typed")

    run_cli(monkeypatch, "create-config", "--api-url", "https://dash.example.org", "-o", str(tmp_path / "c.json"))

    assert json.loads((tmp_path / "c.json").read_text())["api_key"] == "api_typed"


@pytest.mark.parametrize("command", ["setup", "create-config"])
def test_config_file_is_private_while_the_key_is_written(monkeypatch, tmp_path, posts, command):
    # With umask 0 a plain open() creates 0666; the key must never be written to such a file
    monkeypatch.setenv("SLURM_DASHBOARD_DEPLOY_KEY", "deploy_abc")
    monkeypatch.setenv("SLURM_DASHBOARD_API_KEY", "api_env")
    old_umask = os.umask(0)
    modes = []
    real_dump = private_file.json.dump

    def spying_dump(obj, fp, **kwargs):
        modes.append(stat.S_IMODE(os.fstat(fp.fileno()).st_mode))
        real_dump(obj, fp, **kwargs)

    monkeypatch.setattr(private_file.json, "dump", spying_dump)
    try:
        run_cli(monkeypatch, command, "--api-url", "https://dash.example.org", "-o", str(tmp_path / "c.json"))
    finally:
        os.umask(old_umask)

    assert modes == [0o600]
    assert stat.S_IMODE((tmp_path / "c.json").stat().st_mode) == 0o600


@pytest.mark.parametrize("command", ["setup", "create-config"])
def test_plain_http_dashboard_is_refused(monkeypatch, tmp_path, capsys, posts, command):
    monkeypatch.setenv("SLURM_DASHBOARD_DEPLOY_KEY", "deploy_abc")
    monkeypatch.setenv("SLURM_DASHBOARD_API_KEY", "api_env")

    with pytest.raises(SystemExit) as exit_info:
        run_cli(monkeypatch, command, "--api-url", "http://dash.example.org", "-o", str(tmp_path / "c.json"))

    assert exit_info.value.code != 0
    assert "https" in capsys.readouterr().err.lower()
    assert posts == []
    assert not (tmp_path / "c.json").exists()


@pytest.mark.parametrize("url", ["http://localhost:8100", "http://127.0.0.1:8100", "http://[::1]:8100"])
def test_plain_http_is_allowed_for_loopback(monkeypatch, tmp_path, posts, url):
    monkeypatch.setenv("SLURM_DASHBOARD_DEPLOY_KEY", "deploy_abc")

    run_cli(monkeypatch, "setup", "--api-url", url, "-o", str(tmp_path / "c.json"))

    assert posts[0][0].startswith(url)


def test_sync_config_refuses_plain_http(monkeypatch, tmp_path, posts):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"api_url": "http://dash.example.org", "api_key": "k"}))
    monkeypatch.setattr(cluster_agent, "collect_cluster_inventory", lambda: {"nodes": {}})

    with pytest.raises(RuntimeError, match="https"):
        cluster_agent.sync_config(path, dry_run=False)

    assert posts == []


def test_exporter_client_refuses_plain_http():
    with pytest.raises(ValueError, match="https"):
        exporter.DashboardClient("http://dash.example.org", "k")


def test_exporter_client_accepts_https_and_loopback():
    exporter.DashboardClient("https://dash.example.org", "k")
    exporter.DashboardClient("http://localhost:8100", "k")
