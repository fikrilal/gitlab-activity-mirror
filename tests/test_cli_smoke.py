import subprocess
import sys


def test_module_help_smoke() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "gitlab_sync", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "gitlab-sync" in result.stdout.lower()
