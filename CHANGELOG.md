# Changelog

Format: [Keep a Changelog](https://keepachangelog.com)
Versioning: [Semantic Versioning](https://semver.org)

This file starts at 0.1.12. Releases 0.1.0–0.1.11 predate it; their history is in
the git log and the GitHub releases.

## [Unreleased]

## [0.2.4] — 2026-12-16

A security release: it requires a nodus-lang in which `nodus_exec` code cannot leave its
sandbox. **Upgrading from any earlier version is recommended.**

### Security

- **Requires `nodus-lang>=6.7.0`** (was `>=5.15.1`). With nodus-lang below 6.3.0, code
  given to `nodus_exec` could run more code through `tool_call("nodus_execute", ...)`
  without the sandbox's limits, and so reach files, the network, subprocesses and
  environment variables (GHSA-q4rf-c4xg-8hf5). An install of this package kept whichever
  nodus-lang it already had, so upgrading only this package did not fix it. `nodus_exec`
  is available to local (stdio) clients, to any client of `--http` without sign-in, and
  over a public URL only with `--allow-remote-exec`.

  The new floor also takes in the fixes for GHSA-6qxw-vwfr-mxqv (6.2.0),
  GHSA-23q4-82vg-4x2v (6.3.0) and GHSA-v7q6-mggc-hf2m (6.7.0). Not every one of them is
  known to be reachable through this server.

To check an install, run `pip show nodus-lang` in the server's environment. Restart any
client that starts the server itself, since a running copy keeps the old version.

## [0.2.3] — 2026-12-15

A patch: goals and workflows no longer report a failed or unfinished run as a finished one,
and a run waiting for an event is not resumed without it (#25). Nothing changes for the
built-in goals and workflows.

### Fixed

- **#25: a goal or workflow that failed with an error value is no longer reported as
  `ok: true`.** nodus-lang returns some failures, such as a dependency cycle or a run that
  ends with a step unfinished, as an error value instead of raising. `nodus_run_goal`,
  `nodus_run_workflow` and `nodus_resume_workflow` read it as an empty success:
  `{"ok": true, "steps": {}}`. They now answer `ok: false` with nodus-lang's message.
- **#25: a run that has not finished says so.** A run paused on `workflow_wait(...)` looked
  the same as a finished one. Its response now carries `status: "waiting"` and a `wait`
  object (step, event type, correlation key, deadline). A scheduled retry is reported the
  same way, as `retry_scheduled` with `retry`. `ok` stays `true`, since nothing failed, and
  a finished run's response is unchanged.
- **#25: `nodus_resume_workflow` refuses a run that is waiting for an event.** The server
  cannot deliver one, and a resume without it completed the run as if the event had arrived
  empty, so a workflow waiting for an approval went ahead without it. The refusal carries
  `status` and `wait` (without the step, which is not stored), and the run stays as it
  was. A wait whose deadline has passed is still settled by nodus-lang, so one declared
  `on_timeout: "resume"` continues.

None of the built-in goals and workflows did any of these; it affected ones you add.

## [0.2.2] — 2026-12-07

A patch: a failed goal or workflow step returns the message it threw (#18), the package
ships `py.typed`, and the packaging metadata is current. Nothing else changes for a
client.

### Fixed

- **#18: a failed goal or workflow step returns the message it threw.** `nodus_run_goal`,
  `nodus_run_workflow` and `nodus_resume_workflow` named only the failed steps, as in
  `goal step(s) failed: measure`, and dropped the thrown message nodus-lang returns, so a
  client could not tell a bad argument from any other failure. The error now ends with
  it: `goal step(s) failed: measure: missing required param: text`. All three build
  their failure response in one place.

### Added

- **`py.typed`.** The package's annotations now reach users' type checkers. mypy is
  clean against mcp 1.x and 2.x, and CI checks both. Tool definitions are built through
  `Tool.model_validate`, since the keyword is `inputSchema` on 1.x and `input_schema` on
  2.x; what `tools/list` returns is unchanged.

### Changed

- **Packaging metadata.** The license is declared as the SPDX expression `MIT`, with
  `LICENSE` listed in `license-files`, so the wheel's metadata carries
  `License-Expression: MIT`. The classifiers name Python 3.10 to 3.13, a `Changelog`
  link appears on PyPI, and a `dev` extra installs what the test suite needs. Building
  needs setuptools 80 or later.
- **`SECURITY.md` and `CONTRIBUTING.md`.** The supported versions, what the server
  promises and what is by design, how to report a vulnerability, and how changes land.

## [0.2.1] — 2026-11-16

### Fixed

- **Allow on the consent page did nothing in Chrome.** The page's
  `Content-Security-Policy` had `form-action 'self'`, and Chrome applies
  `form-action` to the redirect that follows a form submit, so the 302 to the
  app's callback (e.g. `https://claude.ai/api/mcp/auth_callback`) was blocked
  silently. The grant was made, the app never got its code, and a second click
  found the request used up. The consent page now allows `'self'` plus the
  origin of the redirect it is approving, and nothing else.

## [0.2.0] — 2026-11-15

### Added

- **Sign-in for `--http`** (`--public-url`), so the server can sit behind a
  public URL that claude.ai and ChatGPT reach. With it, the server is its own
  OAuth 2.1 authorization server, built on the `mcp` SDK's auth handlers:
  dynamic client registration (open, capped at 50 clients, rate-limited),
  authorization code with PKCE (`S256` only), a consent page, and token,
  refresh and revocation endpoints, plus both metadata documents. `/mcp`, and
  everything under it, then needs a bearer token. A `401` points clients at
  the protected-resource metadata.
  - The owner signs in with a passphrase, set with
    `nodus-mcp-server set-passphrase` and stored as a scrypt hash. Setting a new
    one ends every grant.
  - Tokens are opaque and stored as SHA-256 hashes. Access tokens last an hour.
    Refresh tokens last 30 days and rotate on every use, and replaying a rotated
    one revokes the grant. Codes are single-use and last 60 seconds, and reusing
    one revokes its grant.
  - Scopes are per tool (`memory.read`, `memory.write`, `workflow.run`, `exec`).
    `tools/list` shows only what the token may call. `tools/call` refuses
    anything else with an error naming the missing scope. Only `memory.read` is
    ticked by default.
  - **`nodus_exec` is not offered over the public URL** unless the server runs
    with `--allow-remote-exec`. Turning the flag off takes `exec` away from
    tokens already issued.
  - `nodus-mcp-server grants list | revoke <id>` shows and ends grants.
  - With `--public-url`, the MCP transport checks `Host` and `Origin`, and
    allows the public host plus loopback.

### Changed

- `--http` help text says "streamable HTTP at /mcp", not "HTTP/SSE".
- `--http` without `--public-url` no longer tells you to point ChatGPT at the
  localhost URL. It says the endpoint has no sign-in and that remote clients
  need `--public-url`.

### Unchanged

- stdio, and `--http` without `--public-url`, behave exactly as in 0.1.16.

## [0.1.16] — 2026-11-07

### Changed

- **Raised the `mcp` floor to `>=1.22.0`** (was `>=1.8`). mcp below 1.22 imports
  `eval_type_backport` from `pydantic._internal._typing_extra`, which current
  pydantic (2.14) no longer exposes, so `import mcp` failed at collection — the
  declared floor did not actually install. 1.22.0 is the lowest release that
  imports with current pydantic and still carries `StreamableHTTPSessionManager`
  (the reason for the 1.8 floor). The suite passes against it (45 tests).

  Surfaced by CI: once nodus-lang 5.15.1 fixed the Python 3.10 import (its #893),
  the previously-masked 3.10 floor cell revealed this. The CI floor cell now pins
  `mcp==1.22.0`.

- **Raised the `nodus-lang` floor to `>=5.15.1`** (was `>=5.15.0`). 5.15.0 has a
  bare `import tomllib` that breaks every Python 3.10 install (nodus-lang #893);
  5.15.1 is the first release that imports on 3.10, so the floor must be 5.15.1
  for this package's own `requires-python = ">=3.10"` to hold.

### Added

- **A CI workflow** (#9): a matrix of OS {ubuntu, windows} × Python {3.10, 3.13}
  × mcp {1.x, 2.x} plus the declared floor, and a package job that builds the
  wheel and completes a real `initialize` handshake against the installed server.

## [0.1.15] — 2026-11-06

### Security

- **This server has no authentication, and the README now says so.** Anyone who can
  reach `--http` can use every tool: read, change and delete memory, and run code in
  the `nodus_exec` sandbox. The ChatGPT setup told readers to expose it through ngrok
  without saying that. If you have a tunnel running, stop it when you are not using it.
- **`nodus_exec` could read and change the server's environment variables** when
  installed with nodus-lang below 5.0.0, which `nodus-lang>=4.0.5` allowed and which
  an older install keeps through an upgrade. `allow_env` was never set, so it took
  that version's default of on. It is now denied explicitly and the floor is raised.
  Files, network and subprocess were already denied.
- **`nodus_resume_workflow` took any string as a `graph_id`**, and nodus-lang builds
  a file path from it, so `../../x` loaded a `.json` file outside the state directory.
  The contents were not returned, but the reply showed whether the file existed. An
  id must now be letters, digits, `_` or `-`.

### Fixed

- **`nodus_resume_workflow` failed on the built-in workflow** with `Undefined variable:
  topic`, from every checkpoint. Params were injected as globals, and a resume reloads
  the workflow with none. `research` now declares `topic` as a workflow parameter,
  which nodus-lang stores with the run and restores on resume.
- **`serverInfo.version` reported the mcp SDK's version**, not this package's.
- **The wheel no longer installs a top-level `tests` package** into `site-packages`.

### Changed

- **Workflow params must now be declared.** `nodus_run_workflow` binds them to the
  workflow's parameters, so a missing or unknown param is an error, and a custom
  workflow must be written `workflow name(param) { ... }`. Goals are unchanged.
  Runs saved by 0.1.14 or earlier cannot be resumed; they never could.
- **Requires `nodus-lang>=5.15.0`**, which keeps a run's bounds across a resume.
- The version now has one source, `nodus_mcp_server.__version__`.

## [0.1.14] — 2026-09-18

### Fixed

- **Works with the mcp SDK 2.x** (#3). The server registered its two handlers
  through the 1.x decorator API (`@app.list_tools()` / `@app.call_tool()`),
  which mcp 2.0 removed, so with mcp ≥ 2.0 installed `import
  nodus_mcp_server.server` failed — both transports. 0.1.13 pinned `mcp<2` as
  the stopgap; the pin is lifted to `mcp>=1.8`.

  One implementation with a branch per SDK major, chosen once at import
  (`_SDK_V2`): on 2.x the handlers go through `add_request_handler`, take
  `(ctx, params)` and return result models; 1.x is unchanged. The same port as
  nodus-mcp 0.1.4 (nodus-mcp#11), so the two servers do not drift. Both
  branches are driven by `tests/test_http_transport.py`'s real `initialize` →
  `tools/list` through the ASGI app: 27/27 under mcp 1.27 and under 2.2.

## [0.1.13] — 2026-09-17

### Fixed

- **`--http` mode answered every request with a 500.** 0.1.11 replaced the
  SSE transport with `StreamableHTTPSessionManager` to fix a `TypeError` on
  every request, and never entered the manager's `run()` — its task group is
  created there, and without it every POST to `/mcp` raised
  `RuntimeError: Task group is not initialized. Make sure to use run()`. The
  process started, printed its URL, and served nothing; ChatGPT-over-ngrok,
  the mode's whole purpose, could not complete `initialize`. The manager now
  runs for the app's lifespan (`build_http_app()`), which is what uvicorn and
  Starlette's `TestClient` both start and stop.

  `tests/test_http_transport.py` completes a real `initialize` → `tools/list`
  through the app, and pins the unrun shape as a 500 so the reading is not
  lore. Nothing drove the HTTP app before; both transport fixes shipped on the
  strength of the process starting. stdio mode (Claude Desktop) was never
  affected.

### Changed

- **`mcp` is pinned `>=1.8,<2`** (was `>=1.0.0`). Found by installing the
  0.1.13 wheel into a clean venv before uploading it: pip resolved `mcp`
  2.2.0, which removed the low-level `@app.list_tools()` / `@app.call_tool()`
  decorator API, and `import nodus_mcp_server.server` failed — in **both**
  modes. Every fresh install since mcp 2.0 shipped has been broken at import;
  an install that resolved 1.x earlier keeps working, which is why nobody saw
  it. 1.8 is where `StreamableHTTPSessionManager` first appeared. The 2.x
  port is issue #3.

## [0.1.12] — 2026-08-17

### Changed

- **Floated the `nodus-lang` dependency to `>=4.0.5`** (was `>=4.0.5,<5.0.0`).
  The upper bound made this package uninstallable alongside nodus-lang 5.0.0
  (`ResolutionImpossible`), while nothing in the code was incompatible — the
  full suite (25 tests) passes against 5.0.0 unchanged.

  The cap was prophylactic rather than earned; no 5.x break was ever recorded
  here. A hard upper bound on a first-party dependency turns every nodus-lang
  major into a two-repo release train with consumers frozen in between. This
  package's own suite is the check that catches a real break; a cap earns its
  place once a break is known.

### Note on nodus-lang 5.0.0 behaviour

nodus-lang 5.0.0 makes embedded runtimes deny subprocess, network and env access
by default. This server constructs two runtimes in `server.py`: `_exec_runtime`
(the arbitrary-code path) already passed `allow_network=False,
allow_subprocess=False` explicitly and is unchanged; `_runtime` used the defaults
and now denies as well. That is a real behaviour change in the safe direction,
and the suite passes, so nothing depended on the old permissiveness. For a server
exposed to Claude Desktop and ChatGPT, model-generated workflows running without
subprocess access is the intended posture.
