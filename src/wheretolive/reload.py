"""Keep a long-running Streamlit app on the code it was deployed with.

Streamlit Community Cloud pulls new commits into a running app and reruns the
script, but Python keeps the modules it already imported. The page then mixes
new code with old modules. This reloads the package's modules, in dependency
order, whenever one of their files is newer than the process or the last
reload.
"""

from __future__ import annotations

import importlib
import os
import sys
import time

ORDER = ("dataset", "taxes", "costs", "compare", "forecast", "jobs", "design", "assistant")


def process_start() -> float:
    """When this process started, from /proc on Linux; now elsewhere (so nothing is reloaded)."""
    try:
        with open("/proc/self/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        with open("/proc/stat") as f:
            boot = next(int(line.split()[1]) for line in f if line.startswith("btime"))
        return boot + int(fields[19]) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, StopIteration, IndexError):
        return time.time()


def stale_modules(package: str = "wheretolive", since: float | None = None) -> list[str]:
    """Loaded modules of the package whose files changed after `since` (default: the last reload or process
    start)."""
    pkg = sys.modules[package]
    since = since if since is not None else getattr(pkg, "_reloaded_at", None) or process_start()
    out = []
    for name in ORDER:
        mod = sys.modules.get(f"{package}.{name}")
        if mod is not None and os.path.getmtime(mod.__file__) > since:
            out.append(name)
    return out


def reload_if_changed(package: str = "wheretolive") -> bool:
    """Reload every loaded module of the package, in order, if any changed. Returns whether it did."""
    if not stale_modules(package):
        return False
    for name in ORDER:
        mod = sys.modules.get(f"{package}.{name}")
        if mod is not None:
            importlib.reload(mod)
    sys.modules[package]._reloaded_at = time.time()
    return True
