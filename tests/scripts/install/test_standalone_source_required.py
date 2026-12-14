"""A standalone build bakes in no clone source: a fresh clone must name one.

`SNXX_REPO_URL` opts in to cloning a mirror or fork; without it the installer refuses
before provisioning a toolchain instead of reaching for an upstream that is not there.
A rerun over an existing checkout keeps working (its origin is the source) — that path
is covered by test_install_sh_chosen_channel / test_install_diverged_rescue_ref.
"""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

INSTALL_SH = Path(__file__).resolve().parents[3] / "scripts" / "install.sh"
INSTALL_PS1 = Path(__file__).resolve().parents[3] / "scripts" / "install.ps1"


def _env(tmp_path: Path, **extra: str) -> dict[str, str]:
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path / "home"), "NO_COLOR": "1",
           "GIT_CONFIG_NOSYSTEM": "1", **extra}
    (tmp_path / "home").mkdir(exist_ok=True)
    env.pop("SNXX_REPO_URL", None)
    return env


@pytest.mark.platforms("posix")
def test_fresh_repository_stage_refuses_without_a_source(tmp_path):
    install = tmp_path / "home" / ".snxx" / "snxx-agent"
    result = subprocess.run(
        ["bash", str(INSTALL_SH), "--stage", "repository", "--dir", str(install),
         "--hermes-home", str(tmp_path / "home" / ".snxx"), "--non-interactive"],
        cwd=tmp_path, env=_env(tmp_path), capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=120, check=False)

    output = result.stdout + result.stderr
    assert result.returncode == 2, output
    assert "standalone build" in output, output
    assert "SNXX_REPO_URL" in output, output
    assert not install.exists(), output


@pytest.mark.platforms("posix")
def test_full_ladder_refuses_before_provisioning(tmp_path):
    """No --stage: the refusal precedes the ladder, so nothing is downloaded for a run that cannot finish."""
    install = tmp_path / "home" / ".snxx" / "snxx-agent"
    result = subprocess.run(
        ["bash", str(INSTALL_SH), "--dir", str(install), "--hermes-home", str(tmp_path / "home" / ".snxx"),
         "--non-interactive"],
        cwd=tmp_path, env=_env(tmp_path), capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=120, check=False)

    output = result.stdout + result.stderr
    assert result.returncode == 2, output
    assert "standalone build" in output, output
    assert not install.exists(), output


@pytest.mark.platforms("windows")
def test_fresh_repository_stage_refuses_without_a_source_windows(tmp_path):
    powershell = shutil.which("powershell")
    assert powershell
    install = tmp_path / "install"
    tools = tmp_path / "tools"
    result = subprocess.run(
        [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(INSTALL_PS1),
         "-Stage", "repository", "-InstallDir", str(install), "-SnxxHome", str(tmp_path / "home"),
         "-NonInteractive"],
        cwd=tmp_path, env=_env(tmp_path, SNXX_RUNTIME_DIR=str(tools)), capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=240, check=False)

    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "standalone build" in output, output
    assert "SNXX_REPO_URL" in output, output
    assert not install.exists(), output
    assert not tools.exists(), output
