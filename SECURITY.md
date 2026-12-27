# Security policy — hardened fork

This is an experimental source branch, not an independently audited or production-ready release.
Use a dedicated FreeCAD instance, trusted project files and an explicitly configured small workspace.

## Security contract

* No listening socket without `FREECAD_MCP_ENABLE=1`, a valid high-entropy shared
  `FREECAD_MCP_TOKEN` and an existing absolute `FREECAD_MCP_WORKSPACE`.
* Numeric IPv4 loopback only; host and addon share the expected hardened API version.
  Do not expose the port through a proxy, tunnel or forwarding rule.
* Authenticate before reading the HTTP body. Reject oversized requests, compressed
  bodies, ambiguous lengths, XML entities/DTDs and slow HTTP reads.
* Explicit RPC method and operation allowlists. No arbitrary Python tool or override;
  CAM/BIM/FEM are deliberately disabled. Batch jobs are separately allowlisted.
* Validate caller-selected file paths and saved open documents against the canonical
  project root. Reject traversal, escapes, file symlinks, hard links and unsupported
  formats. Native CAD saves, imports, and exports operate with FreeCAD's OS privileges.
* Default destructive confirmation; optional strict `all` confirmation for document
  mutations and file access. Confirmation is not authorization or isolation.
* Runtime dependency lock hashes, source integrity check including startup scripts,
  and dependency vulnerability audit gate. Update only after source review and testing.

## Limits

The bridge does not provide an OS sandbox, cryptographic server identity, encrypted
transport, protection against a malicious same-user process or a guarantee against
vulnerabilities in native parsers, expressions, FreeCAD workbenches or dependencies.
Native documents may contain external references and objects whose recomputation
runs native or Python code; opening untrusted CAD files is not supported. Concurrent
filesystem changes can race path checks. User-opened unsaved documents are accessible.
A local process that can read the environment may obtain the token. CAD and GUI
work can exhaust resources even when HTTP input is bounded. An interrupted or timed-out
operation may still have changed a model; inspect its state before retrying.

Use an isolated OS account or virtual machine, a dedicated data directory and outbound
network policy if these residual risks are unacceptable. A fingerprint comparison is
not a signature: it cannot establish that the reviewed source itself is trustworthy.

## Reporting and releases

Report security issues privately to the fork maintainer if possible; avoid posting
tokens, CAD files, or confidential exploit details publicly. The fork currently has
no published security-supported release. Do not promote this branch until its
dependency audit, host tests and isolated native FreeCAD smoke test pass.
Refer to [the hardening plan](docs/SECURITY_HARDENING.md) for acceptance criteria
and [security validation](docs/SECURITY_VALIDATION.md) for the measured results and blockers.
