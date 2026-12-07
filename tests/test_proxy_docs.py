"""The documented proxy setups forward every path to the dashboard, so the pages carry its CSP."""

import re
from pathlib import Path

GUIDE = Path(__file__).parents[1] / "docs" / "deployment" / "saml-setup.md"


def code_block(language: str) -> str:
    match = re.search(rf"```{language}\n(.*?)```", GUIDE.read_text(), re.S)
    assert match, f"no {language} example in {GUIDE.name}"
    return match.group(1)


def test_the_nginx_example_forwards_every_path_and_serves_no_files():
    nginx = code_block("nginx")

    assert re.search(r"location / \{\s*proxy_pass http://localhost:8100;", nginx)
    assert not re.search(r"^\s*(root|alias|try_files)\b", nginx, re.M)


def test_the_caddy_example_forwards_every_path():
    assert "reverse_proxy localhost:8100" in code_block("caddyfile")


def test_the_examples_leave_framing_to_the_csp():
    assert "X-Frame-Options" not in code_block("nginx") + code_block("caddyfile")
