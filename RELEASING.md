# Releasing

A single `vX.Y.Z` tag publishes to two places:

| Target | Auth | Reversible? |
|---|---|---|
| [PyPI](https://pypi.org/project/sphinx-live-refresh/) | Trusted Publishing (OIDC), no stored token | **No** — a version number is burned forever |
| [anaconda.org/NB_TUDelft](https://anaconda.org/NB_TUDelft) | `ANACONDA_API_KEY` secret | Yes — uploads can be replaced |

The mechanics live in
[PlohnenSoftware/PyPI-Anaconda-Publish](https://github.com/PlohnenSoftware/PyPI-Anaconda-Publish),
so `.github/workflows/publish.yml` here is only job scaffolding — the triggers,
the `pypi` environment, and the OIDC permission. One build produces the wheel,
the sdist, and the conda package; `pyproject.toml` is the single source of truth
— the conda recipe is generated from it, so the two can never drift.

The package is pure Python, so one wheel and one `noarch` conda package cover
every architecture and every Python ≥3.10. There is no build matrix.

---

## Cutting a release

There is no release script — just bump the version, commit, and push a tag.
The version lives in **three** places and they must agree:

- `pyproject.toml`'s `[project] version` — what actually gets published.
- `src/sphinx_live_refresh/__init__.py`'s `__version__` — what the action
  cross-checks it against (its `version_module` input points here).
- `uv.lock` — records the project's own version.

```bash
$EDITOR pyproject.toml                         # version = "0.1.1"
$EDITOR src/sphinx_live_refresh/__init__.py    # __version__ = "0.1.1"
uv lock                                        # refreshes the project version
git commit -am "Release 0.1.1"
git tag v0.1.1
git push origin main v0.1.1
```

Everything else — tests across every supported Python, wheel and sdist,
`twine check --strict`, and the conda package — runs in CI. Open a pull
request first: on every PR the workflow runs in **dry-run mode**, building
and checking all of the above and uploading nothing. That is the rehearsal,
and it needs nothing installed locally; tag once CI is green.

Watch it at
<https://github.com/NB-TUDelft/sphinx-live-refresh/actions>.

### The tag does not set the version

A tag only *triggers* the release; the published version comes from
`pyproject.toml`. Tagging `v0.3.0` while the file still says `0.2.0` would
re-publish `0.2.0`, which PyPI rejects as a duplicate — and since a PyPI
version is burned the moment it is uploaded, finding out after a full build
is no use.

The workflow's `tag` and `version_module` inputs make that fail fast: the
action checks the tag, `pyproject.toml`'s version, and `__init__.py`'s
`__version__` against each other **before** anything is built. A mismatch —
a tag that does not match the files, or the two files drifting apart — is an
immediate, legible error instead of a duplicate-version rejection later.

---

## One-time setup

### 1. PyPI trusted publisher

Not on PyPI yet, so register a **pending** publisher at
<https://pypi.org/manage/account/publishing/>:

| Field | Value |
|---|---|
| PyPI Project Name | `sphinx-live-refresh` |
| Owner | `NB-TUDelft` |
| Repository name | `sphinx-live-refresh` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

Register **this** repo and **this** workflow filename, not the action repo: a
composite action runs as steps inside this job, so the OIDC claims point here.

The account that creates the pending publisher **becomes the owner** of the
project on first publish. Use whichever account should own it long term.

### 2. One GitHub environment: `pypi`

Settings → Environments → `pypi`. Restrict deployment branches to the tag
pattern `v*`. With no PyPI secret to gate on, the OIDC claims are the only gate,
and the environment name is one of them.

That single environment covers TestPyPI too. Register a publisher on
test.pypi.org with the same environment name; the workflow only swaps the index
URL, never the environment.

### 3. `ANACONDA_API_KEY` secret

Create a token with **Allow write access to the API site** at
<https://anaconda.org/settings/access>, as a user with upload rights to the
`NB_TUDelft` organisation. Add it as a repository secret named
`ANACONDA_API_KEY`.

> The name is `ANACONDA_API_KEY`, not `..._TOKEN` — that is the variable
> rattler-build reads.

---

## Re-running a partial release

Actions → Publish → Run workflow, on the tag.

- **conda upload failed, PyPI succeeded** — a re-run fails on the PyPI step,
  since that version already exists. Upload the conda package by hand, or bump
  to the next patch.
- **Rehearse on TestPyPI** — tick *Use TestPyPI instead of PyPI*.

A PyPI version that was already uploaded can never be re-uploaded. Bump and tag
again.

---

## Changing dependencies

Edit `[project].dependencies`; the conda recipe follows automatically. The
generator translates PEP 508 to conda syntax and **fails loudly** rather than
silently dropping anything:

- a name that differs on conda-forge → `[tool.conda-recipe].name-map`
- an environment marker or extras, which conda cannot express →
  `[tool.conda-recipe].requirement-overrides`, keyed by normalised PyPI name

Check a new dependency exists on conda-forge first:

```bash
curl -s https://api.anaconda.org/package/conda-forge/<name> | head -c 200
```

## Publishing by hand

Only if Actions is unavailable. Prefer the tag flow — it needs no credentials
locally.

```bash
uv build
UV_PUBLISH_TOKEN=pypi-… uv publish
```
