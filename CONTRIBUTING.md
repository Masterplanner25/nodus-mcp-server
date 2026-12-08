# Contributing to nodus-mcp-server

## Setup

```bash
git clone https://github.com/Masterplanner25/nodus-mcp-server.git
cd nodus-mcp-server
pip install -e ".[dev]"
```

`dev` brings pytest and httpx. `nodus-lang` and the `mcp` SDK are runtime dependencies,
so they come with the package. To test against a nodus-lang checkout instead of the
release on PyPI, install it from source afterwards: `pip install -e path/to/nodus-lang`.

## Running tests

```bash
pytest -q
```

The suite keeps its workflow run state in a temporary directory (`tests/conftest.py`),
so it never writes into a running server's store. It does write a `.nodus/` cache and a
`data/` directory under the checkout; both are gitignored.

`server.py` takes a different branch for each mcp SDK major (`_SDK_V2`). A change to it,
or to `oauth.py`, is tested only once it has run under both: install `"mcp>=1,<2"` and
`"mcp>=2,<3"` in turn. CI does both.

## Lint

```bash
pip install ruff==0.17.6 mypy
ruff check .            # rule set stated in pyproject.toml
mypy nodus_mcp_server --ignore-missing-imports
```

The package ships `py.typed`, so its annotations reach users' type checkers. Run mypy
with mcp 1.x installed and again with mcp 2.x: each major lacks APIs the other has, and
CI checks both. Registration goes through `server._server`, typed `Any` for that reason.

## Submitting changes

`main` is protected: every change, the maintainer's included, goes through a pull
request, and nothing merges until every CI check passes on a branch up to date with
`main`.

1. Create a branch from `main` (or from a fork).
2. Add tests for any new behaviour. A new tool also needs an entry in
   `oauth.TOOL_SCOPES`, or it can never be called over OAuth.
3. Add an entry under `[Unreleased]` in `CHANGELOG.md` in the same pull request, for any
   change a user could notice. Reference the issue number.
4. Bump the version only in a release, and only in `nodus_mcp_server/__init__.py`:
   `pyproject.toml` reads it from there.
5. Open a pull request saying what changes and why. CI (`.github/workflows/ci.yml`) runs
   the suite on Ubuntu and Windows, Python 3.10 and 3.13, under mcp 1.x and 2.x and at
   the `mcp==1.22.0` floor. A separate `package` job runs ruff, builds the wheel with
   `twine check`, and completes a real `initialize` handshake against the installed
   server.

## Security

Report vulnerabilities privately; see [SECURITY.md](SECURITY.md).
