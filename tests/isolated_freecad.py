"""Fail-closed temporary FreeCAD profile setup for development gates."""

import os
import subprocess
from pathlib import Path


PROFILE_PATHS = (
    "AppTempPath", "SystemParameter", "UserAppData", "UserCachePath",
    "UserConfigPath", "UserHomePath", "UserMacroPath", "UserParameter",
)


def validate_profile(root, output):
    """Reject missing, ambiguous or non-project profile paths reported by FreeCAD."""
    root = Path(root).resolve(strict=True)
    for name in PROFILE_PATHS:
        values = [line.partition("=")[2].strip() for line in output.splitlines()
                  if line.startswith(name + "=")]
        if len(values) != 1 or not values[0]:
            raise RuntimeError(f"Cannot verify isolated FreeCAD configuration: {name}")
        path = Path(values[0])
        if not path.is_absolute() or not path.resolve().is_relative_to(root):
            raise RuntimeError(f"FreeCAD configuration escapes isolated profile: {name}")


def prepare(executable, root):
    root = Path(root).resolve(strict=True)
    project, profile, home, temp = (root / name for name in ("project", "profile", "home", "temp"))
    for directory in (project, profile, home, temp):
        directory.mkdir()
    env = dict(os.environ)
    for key in ("FREECAD_MCP_TOKEN", "PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    env.update(
        HOME=str(home), USERPROFILE=str(home), TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp),
        XDG_CONFIG_HOME=str(home / "config"), XDG_CACHE_HOME=str(home / "cache"),
        XDG_DATA_HOME=str(home / "data"),
        APPDATA=str(home / "appdata"), LOCALAPPDATA=str(home / "localappdata"),
        FREECAD_USER_HOME=str(home), FREECAD_USER_DATA=str(profile),
        FREECAD_MCP_ENABLE="0", FREECAD_MCP_WORKSPACE=str(project),
        FREECAD_MCP_CONFIRM="off", PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
    )
    command = [str(executable), "-u", str(profile / "user.cfg"), "-s", str(profile / "system.cfg")]
    preflight = subprocess.run(command + ["--dump-config"], env=env, cwd=root, capture_output=True,
                               text=True, timeout=30, check=True)
    validate_profile(root, preflight.stdout + "\n" + preflight.stderr)
    return command, env, project
