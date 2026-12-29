# Hardened local setup (migration guide)

**Status: development branch. Do not install into a regular FreeCAD profile until the
verification gates have passed.** The examples below are for review and a future,
dedicated instance; they have not been executed against the user's live FreeCAD.

## Configuration

| Setting | Process | Required value |
| --- | --- | --- |
| `FREECAD_MCP_ENABLE` | FreeCAD | Exactly `1`; unset = disabled |
| `FREECAD_MCP_TOKEN` | Both | Same randomly generated URL-safe ASCII token, 32–512 characters |
| `FREECAD_MCP_WORKSPACE` | FreeCAD | Existing absolute dedicated project directory, not filesystem root |
| `FREECAD_MCP_HOST` | Both | Numeric IPv4 loopback, default `127.0.0.1` |
| `FREECAD_MCP_PORT` | Both | Fixed TCP port, default `9875` |
| `FREECAD_MCP_CONFIRM` | FreeCAD | Default `destructive`; prefer `all` for first sessions |
| `FREECAD_MCP_TOOLSETS` | MCP host | `all` (default), `basic`, or e.g. `basic,assembly,partdesign` |

The previous raw-Python environment override has no effect; the endpoint does not exist.
BIM, FEM and CAM configuration is rejected. An old bridge or host will not be compatible.
File operations must use absolute paths within the dedicated project directory.
Existing destinations require explicit overwrite (legacy save of its own file still
requires confirmation). Legacy mesh and STEP exporters do not replace existing files.

## Dependencies and source

Use a reviewed, fixed Git commit, not a mutable remote branch or the upstream PyPI package.
Inspect `requirements.lock`; audit packages for known vulnerabilities before installing.
The fork supports one MCP host Python minor version: 3.14.x, pinned in
[.python-version](../.python-version) and enforced by package metadata. This is
independent of FreeCAD's embedded Python. Use a current 3.14 security patch release.
See [security validation](SECURITY_VALIDATION.md) for the diagnostic test results
and remaining exact-lock verification work.

With a trusted uv installation, from this fork's root:

```sh
uvx --python 3.14 --from 'pip-audit==2.10.0' pip-audit --require-hashes -r requirements.lock
uv venv .venv
uv pip sync --python .venv --require-hashes --only-binary :all: requirements.lock
uv pip check --python .venv
```

The version file selects Python for uv and every Python-based test workflow.
Do not use plain `uv sync` or `uv run` to resolve unpinned project dependencies.
Use `uv pip sync` with the reviewed hash lock; to run from the exact environment
without dependency resolution use `uv run --no-project --offline --python .venv`.
The lockfile is retained, not replaced with a new uv.lock.

The audit tool is separate from the MCP runtime environment. Its transitive dependencies
and build dependencies used for wheel distribution need separate review. Do not
automatically sync dependencies or use an unpinned `uvx freecad-mcp-server` invocation.
Use the fork's source via `PYTHONPATH` to avoid building an unreviewed distribution.
See the [pip secure installs documentation](https://pip.pypa.io/en/stable/topics/secure-installs/)
and [PyPA pip-audit](https://github.com/pypa/pip-audit).

## Dedicated macOS instance

First check the actual FreeCAD executable location and available arguments with
`/Applications/FreeCAD.app/Contents/MacOS/FreeCAD --help` (case may vary).
Use a distinct profile and project root; do not restart an existing session without consent.
For a dedicated test instance prefer the [smoke harness](../tests/hardened_smoke.py), which
generates a temporary project, home, profile, and random token, verifies FreeCAD's
reported profile paths before launching, and starts only its own process.
Prefer FreeCAD 26.3.0 for further testing. Profile isolation is not a sandbox.

For eventual interactive use, load the reviewed addon using an explicit module path or
install it only to the dedicated profile's Mod directory using:

```sh
PYTHONPATH=src .venv/bin/python -m freecad_mcp.cli install-addon --target /absolute/dedicated/Mod --dry-run
```

Inspect the dry-run, then remove `--dry-run` only after approval. Never install alongside
an old copy from upstream. Use a protected owner-only launcher or secret store for a token
created with `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`. Do not commit
tokens, place them in chat messages, or pass them in command-line arguments. Set the same
secret in both process environments without logging it. A token shown to the model should
be rotated. Do not set these variables globally for unrelated FreeCAD sessions.

Launch the MCP host from the fixed revision with the dedicated Python environment and
the project source path:

```sh
PYTHONPATH=/absolute/reviewed/fork/src /absolute/reviewed/fork/.venv/bin/python -m freecad_mcp.cli serve
```

Configure the assistant's stdio MCP client with that absolute executable, args, and
environment. The token must be supplied through the client/launcher secret mechanism,
not committed to a shared config. Set the same numeric loopback address and port in
both processes. Use `get_capabilities` and the CLI `doctor` against the dedicated
profile to check the exact API version and source identity. The hash describes files
on disk, not a tamperproof measurement of code already loaded into memory.

## Validation

Hosted CI runs the pinned host tests and security audit on Linux and Windows
with Python from `.python-version`. Ruff, the unpinned SDK compatibility
test, wheel smoke, CodeQL and the on-demand Windows FreeCAD GUI gate remain.
Hosted macOS runners repeatedly failed to acquire capacity; macOS checks are
local, not removed from the verification requirements. The PR workflow runs
on PR changes; branch pushes no longer duplicate it, and superseded runs
for the same event/ref are cancelled. Main-branch and scheduled security
checks are retained.

Run the full local host/dependency gate on macOS (or Linux) from the checkout
in a normal terminal with network access:

```sh
./scripts/check_local.sh
```

It audits first, synchronizes hash-verified binary wheels into the dedicated
project .venv, checks installed dependency compatibility, runs host tests and
Ruff. It refuses to use an existing .venv with a different Python minor
version. It does not launch FreeCAD or install the addon.
A failed or unfinished audit is not a successful security gate.

Use these separate native/GUI gates only after verifying the installed
FreeCAD application and its dedicated temporary profile:

```sh
PYTHONPATH=src:freecad_addon .venv/bin/python -B -m unittest discover -s tests -p test_security_hardening.py -v
PYTHONPATH=src:freecad_addon .venv/bin/python -B -m unittest discover -s tests -p 'test_*.py' -v
.venv/bin/python -B tests/hardened_native_console.py --freecadcmd /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd
.venv/bin/python -B tests/hardened_smoke.py --freecad /Applications/FreeCAD.app/Contents/MacOS/FreeCAD
```

The GUI smoke, approval checks, exact dependency audit, and remaining upstream test
migration are release blockers. The native console gate does not exercise RPC or GUI.
The dependency audit detects known vulnerabilities, not deliberate malicious behavior.
Use only files you trust and a dedicated FreeCAD instance; see [SECURITY.md](../SECURITY.md)
for residual risks and stronger isolation options.
