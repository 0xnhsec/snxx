from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


def test_platform_modules_only_import_stdlib_and_snxx_platform() -> None:
    root = Path(__file__).resolve().parents[2]
    code = """
import sys
before = set(sys.modules)
import snxx_platform.host.facts
import snxx_platform.host.gpu_adapters
import snxx_platform.host.runtime
import snxx_platform.host.products
import snxx_platform.host.summary
import snxx_platform.declaration
import snxx_platform.resolver
import snxx_platform.resolver.app
import snxx_platform.resolver.availability
import snxx_platform.resolver.known_dirs
new_top_levels = {name.partition('.')[0] for name in set(sys.modules) - before}
unexpected = sorted(
    name
    for name in new_top_levels
    if name not in sys.stdlib_module_names and not name.startswith('snxx_platform')
)
assert not unexpected, unexpected
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = "."

    subprocess.run(
        [sys.executable, "-c", code],
        cwd=root,
        env=env,
        check=True,
    )
