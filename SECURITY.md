# Security Policy

## Supported versions

Fixes go into a new release of the latest minor version. They are not backported.

| Version | Supported |
|---|---|
| 0.2.x | Yes |
| < 0.2 | No |

## What the server promises

These are the boundaries a report would be measured against:

- **`nodus_exec` runs code with no file access, network, subprocess or environment
  variables.** Its runtime denies each of them explicitly (`server.py`, `_exec_runtime`).
  Goals and workflows run in a second runtime that relies on nodus-lang's
  deny-by-default capabilities, so the floor is `nodus-lang>=5.15.1`.
- **A `graph_id` cannot leave the run-state directory.** `nodus_resume_workflow`
  validates it (letters, digits, `_` and `-`, at most 128 characters) before nodus-lang
  builds a path from it.
- **With `--public-url`, `/mcp` needs an OAuth access token.** An app gets one only after
  the owner enters the passphrase on the consent page and chooses its scopes. A token
  reaches only the tools its scopes allow. `nodus_exec` is offered over the public URL
  only with `--allow-remote-exec`.
- **The passphrase is stored as a scrypt hash**, in `~/.nodus-mcp-server/passphrase.json`.
  Setting a new one signs every app out. Reusing a refresh token signs that app out.

## By design, not a vulnerability

- **`--http` without `--public-url` has no authentication.** It serves
  `http://127.0.0.1:8765/mcp`, and anything that can reach it can use every tool. The
  README says to keep it on loopback and never to put a tunnel in front of it.
- **Stdio (Claude Desktop) has no authentication.** The client that starts the process is
  the only one that can talk to it.
- **`nodus_exec` over the public URL with `--allow-remote-exec`** runs code on your
  machine, inside the sandbox above. A way out of that sandbox is a vulnerability.
  Choosing to offer the tool is not.

## Reporting a vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Report security issues privately to: **shawnknight@the-master-plan.com**

Include a description, steps to reproduce, the version, and the potential impact.
You will receive a response within 72 hours.

A vulnerability in the Nodus runtime itself (`nodus-lang`) belongs to
[Nodus](https://github.com/Masterplanner25/Nodus/security); report it there.
