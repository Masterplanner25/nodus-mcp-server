# nodus-mcp-server — Claude instructions

## What this is, and where it sits

An MCP server that exposes the [Nodus](https://github.com/Masterplanner25/Nodus)
runtime to AI assistants (Claude Desktop over stdio, ChatGPT Desktop over HTTP).
It is a **companion package in the Nodus ecosystem**, not a standalone project:

- It depends on **`nodus-lang`** (PyPI) and embeds a `NodusRuntime`. The language
  lives at `C:\dev\Coding Language` (repo `Masterplanner25/Nodus`); its `CLAUDE.md`
  is the authority for anything about the runtime, the embedding API, capabilities,
  and `.nd` syntax.
- It is a **registered dependent**: the language repo runs this package's suite as
  part of its release Gate 10a (`tools/nodus_lang_dependents.json`), and lists it in
  `docs/ecosystem/COMPANION_REPOS.md`. A nodus-lang release that breaks this server
  is caught there — which is how #893 (nodus-lang's broken Python 3.10 floor) was
  found: this repo's CI went red on its 3.10 cells.
- Published to **PyPI** as `nodus-mcp-server`. Sibling MCP package: `nodus-mcp`
  (a different server; keep the two SDK-major ports in step — see below).

## Running and testing

```powershell
cd C:\dev\nodus-mcp-server
python -m pytest -q
```

The suite needs `nodus-lang` and `mcp` installed in the environment. It writes a
`.nodus/` cache and a `data/` SQLite store under the repo — both are gitignored.
There is no `PYTHONPATH` trick here: unlike the language repo, this package is
imported as installed (or editable). To test against **dev** nodus-lang, install
the language from its source (`pip install -e "C:\dev\Coding Language"`); otherwise
you get whatever `nodus-lang` is on PyPI.

## Version — one source

`nodus_mcp_server/__init__.py` holds `__version__`, and `pyproject.toml` reads it
dynamically (`[tool.setuptools.dynamic]`). **Bump the one place.** `serverInfo.version`
and `tests/test_http_transport.py` both assert against `__version__`, so a handshake
proves the running server reports the package version, not the SDK's.

## Release

1. Bump `__version__`; add a `CHANGELOG.md` entry **in the same change** (Keep a
   Changelog format; the file starts at 0.1.12).
2. `python -m build` → `python -m twine check dist/*`.
3. Install the built wheel into a **clean venv from a neutral CWD** and complete a
   real `initialize` handshake (the CI `package` job does exactly this — mirror it).
4. `python -m twine upload dist/*` (account-scoped token in `~/.pypirc`; never write
   a token into a repo file).
5. Tag and create the GitHub release **only after** the PyPI upload succeeds.
6. **The release is not live on the owner's machine until the installed server is
   upgraded**, and that is a separate step, done only when the owner asks (below).

### Upgrading the installed server (the owner's machine)

The server the owner's clients use runs from a **pipx** install, not this checkout:

- **HTTP** (claude.ai, ChatGPT): the scheduled task `nodus-mcp-server HTTP` runs
  `~/.nodus-mcp-server/run_http.py` with the pipx venv's `pythonw.exe`, on
  `127.0.0.1:8765` with sign-in on. An ngrok tunnel in front of it is started at sign-in by
  `~/.nodus-mcp-server/startup.ps1`.
- **stdio** (Claude Desktop, Claude Code): copies started by each client. They keep the old
  version in memory until that client restarts or reconnects.

Never restart, reinstall or stop it except to carry out an upgrade the owner asked for.
The sequence (done for 0.2.2 on 2026-12-07):

1. **Baseline**, from PowerShell: the installed versions
   (`~\pipx\venvs\nodus-mcp-server\Scripts\python.exe -c "import importlib.metadata as m; ..."`),
   the task `Running`, local `POST http://127.0.0.1:8765/mcp` → **401**, and the public
   `/.well-known/oauth-protected-resource/mcp` → **200**.
2. `Stop-ScheduledTask "nodus-mcp-server HTTP"`, then confirm no `run_http.py` process is left
   (on Windows a venv launcher and the base interpreter both show; both must be gone).
3. **From `$HOME`**, upgrade the venv **in place**:
   `...\pipx\venvs\nodus-mcp-server\Scripts\python.exe -m pip install --upgrade --no-deps "nodus-mcp-server==X.Y.Z"`.
   Not `pipx install --force`: that rebuilds the venv, and Windows Application Control can
   block a fresh venv's native DLLs (pydantic-core). `--no-deps` keeps nodus-lang and mcp
   as they are; name them in the same command, pinned, if a release needs it (a raised
   floor does, and `pip check` fails until it is met). Then
   `pip check`, and import `nodus_mcp_server.server`, `nodus_mcp_server.oauth` and
   `pydantic_core` with that python to prove nothing is blocked.
4. `Start-ScheduledTask "nodus-mcp-server HTTP"`. Local `/mcp` → 401, public well-known →
   200, and `~/.nodus-mcp-server/http.log` ends with `HTTP listening` and `sign-in on`.

If a nodus-lang major changes the workflow store, the migration must run between steps 2
and 4; the 2026-11-28 6.0.0 upgrade is the worked example (session handoff).

**Release notes / any file another tool reads: write with the editor tools, not a
PowerShell heredoc or `Out-File` that adds a UTF-8 BOM** — a BOM in a `gh release`
notes file has bitten the ecosystem before.

## CI (`.github/workflows/ci.yml`)

- `test`: matrix of **os** {ubuntu, windows} × **python** {3.10, 3.13} × **mcp**
  {1.x, 2.x}, plus an `mcp==1.22.0` floor cell. Installs `.` (so `nodus-lang` resolves
  from PyPI), then `pytest -q`.
- `package`: runs `ruff check .` (ruff pinned in the workflow, rules stated in
  `pyproject.toml`) and mypy once under mcp 1.x and once under 2.x (it lives in this
  job so the required check names do not change). The package ships `py.typed`, so
  mypy must stay clean. Tools are built with `_tool()` (`Tool.model_validate`, since the
  keyword differs per major), and handlers register through `_server: Any`, since each
  major lacks the other's methods. It then builds the wheel, asserts `py.typed` ships,
  asserts it does **not** ship a top-level `tests`
  package and **does** ship `nodus_mcp_server/workflows/research.nd`, then installs
  the wheel clean and runs a real handshake.

Pushing to a PR branch re-runs the matrix. A nodus-lang release on PyPI changes what
the matrix resolves, so re-running CI is how you confirm this server against a new
language version.

## Gotchas (each cost time at least once)

- **Two runtimes in `server.py`.** `_exec_runtime` (the `nodus_exec` arbitrary-code
  path) denies **env, network, subprocess** explicitly — `allow_env=False` is
  load-bearing (below nodus-lang 5.0.0 the default was *on*, #7). `_runtime` (goals/
  workflows) relies on 5.0.0 deny-by-default. Do not loosen either.
- **`graph_id` is validated before it becomes a path.** `nodus_resume_workflow` feeds
  `graph_id` to nodus-lang, which builds a file path from it; an unvalidated `../x`
  escaped the state directory. `runner.py`'s `_GRAPH_ID_RE` (letters/digits/`_`/`-`,
  ≤128) gates it. This is a security boundary — keep it, and keep the test.
- **`server.py` branches on the mcp SDK major** (`_SDK_V2`, chosen once at import).
  Both 1.x and 2.x must keep working; `tests/test_http_transport.py` drives a real
  `initialize` → `tools/list` through the ASGI app on both. The same port exists in
  `nodus-mcp` — fix a transport bug in both so they do not drift.
- **`.nd` files only *define* a goal/workflow; the server runs them.** Host globals
  go to the `ModuleLoader`, never the `VM` constructor. A workflow must **declare its
  params** (`workflow name(param) { ... }`) so they survive a resume; goals take
  params as injected globals and see `nil` for a missing one.
- **Keep `include = ["nodus_mcp_server*"]` in pyproject.** Without it the wheel ships
  a top-level `tests` package into `site-packages` (#8). The `package` CI job fails if
  it regresses.
- **The `mcp` floor is `>=1.22.0`, and it is pydantic-driven, not feature-driven.**
  mcp below 1.22 imports `eval_type_backport` from `pydantic._internal._typing_extra`,
  which pydantic 2.14 removed, so `import mcp` fails on a current install. 1.22.0 is
  the lowest release that imports with current pydantic and still has
  `StreamableHTTPSessionManager`. The CI floor cell pins `mcp==1.22.0`; if a future
  pydantic breaks 1.22, re-bisect and raise the floor again (0.1.16 found this by
  re-running CI once nodus-lang 5.15.1 unmasked it).

  **How to bisect it.** For each candidate `V`, in a throwaway venv with a current
  pydantic:
  - `pip install "mcp==V"`, then `import nodus_mcp_server.server`. That module imports
    `mcp.server`, `mcp.server.stdio`, `StreamableHTTPSessionManager` and `mcp.types`
    at the top, so the probe exercises the real imports, not `import mcp` alone.
  - Read the installed version with `importlib.metadata.version("mcp")`, not
    `mcp.__version__`. The failure happens inside `import mcp`, so a probe that reads
    the version from the module dies before its own `try` can report which `V` broke.

  The lowest `V` that imports cleanly *and* still has `StreamableHTTPSessionManager` is
  the floor. Update `pyproject.toml` and the CI floor cell together.
- **The `nodus-lang` floor is `>=6.7.0`, and it is a security floor.** Below 6.3.0,
  `nodus_exec` code escapes its sandbox through `tool_call("nodus_execute", ...)`
  (GHSA-q4rf-c4xg-8hf5); 6.7.0 is the first release with no known advisory. The sandbox
  is nodus-lang's, so a nodus-lang advisory is this package's too: raise the floor and
  upgrade the installed server. Do **not** add an upper cap on nodus-lang (ecosystem policy — the suite
  catches a real break; a cap earns its place once a break is known).

- **OAuth (`oauth.py`, 0.2.0) is opt-in and must stay that way.** Without
  `--public-url`, `build_http_app()` must serve exactly what 0.1.16 did:
  `test_without_a_public_url_http_is_unchanged` pins it. The tool scope check
  reads `oauth.SCOPE_KEY` from the HTTP request's ASGI scope. That key is set
  only by `BearerGate` after a token is verified. It is reached through
  `app.request_context.request` on mcp 1.x and `ctx.request` on 2.x. `None`
  means "no OAuth" (stdio, loopback HTTP), never "token missing", because the
  gate 401s first. A new tool needs an entry in `oauth.TOOL_SCOPES`, or it can
  never be called over OAuth. mcp 1.x's `/revoke` requires a `client_secret`
  field even from a public client (an empty string works). That is an SDK quirk,
  not ours.

## PR workflow

`main` is branch-protected: no direct pushes, changes go through a branch + PR + CI.
Branch, push, `gh pr create`, wait for CI, then `gh pr merge --squash`.
