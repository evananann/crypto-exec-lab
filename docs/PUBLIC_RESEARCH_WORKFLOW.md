# Public economic-question workflow

The public [research lab](https://evananann.github.io/crypto-exec-lab/) now provides
the eight supported retained questions without requiring a Python installation,
private server or account credentials. Select an explicit economic question,
then inspect its conclusion, evidence window, controls, measurements, limitations
and next action. The current two-page decision memo is the front-door summary.

This is a static, saved-evidence demonstration. Source packages and derived
arithmetic are verified during the site build. Opening an answer checks its
SHA-256 against the bytes pinned in that build's catalog; it does not recompute
the research, run a new experiment or check live account status. Hashes do not
independently authenticate sources or protect against an attacker replacing the
whole site. New assets, dates, fee assumptions and arbitrary hypotheses receive
no guessed result.

## Reproduce and serve

Use the locked Python 3.12 environment, from the repository root:

```bash
uv sync --frozen
uv run --frozen python -m research.public_lab build --output /tmp/crypto-research-site
uv run --frozen python -m research.public_lab verify --output /tmp/crypto-research-site
node tests/public_lab_browser.cjs /tmp/crypto-research-site
python -m http.server 8080 --bind 127.0.0.1 --directory /tmp/crypto-research-site
```

Open `http://127.0.0.1:8080/`. Stop the local server with Ctrl+C. HTTPS or localhost
is needed for the browser's Web Crypto check; opening `index.html` as a filesystem
URL is not supported. Node is used for the browser-script fixture, not for serving
the site or performing research. The synthetic diagnostic's recorded dependency
version is required for full parent verification; an incompatible environment
blocks the build.

Build requires a new output directory. It verifies both the current decision and
the complete research library, renders each answer from the existing answer-book
schema, and publishes only after staging succeeds. A missing source blocks the
whole build. A broken, corrupt or missing answer blocks the selected view in the
browser, with no fallback to another scope. Changing selection clears the old
result immediately; delayed old responses cannot replace a newer answer.

The browser renders text as text, restricts source links to this GitHub
repository, downloads only the selected public answer and makes no account or
order requests. No private stores, uploads, native account logs or credentials
are copied. Unknown or duplicate question IDs and extra URL assumptions are
rejected. A link such as `?question=development_models` selects one declared
scope; `?question=development_models&fee=0` evaluates nothing.

## Historical compatibility and deployment

The original complete portfolio is preserved byte-for-byte under `v1/`, including
its inventory. Existing non-home page URLs and assets remain at the site root.
The current memo lives under `current/`; one-answer JSON, printable HTML and
Markdown live under `questions/`. `site.json` records build scope, implementation
hashes and parent inventories; `site-checksums.json` covers the complete recursive
site. Verification regenerates the complete site and compares every byte, so
reindexing modified answers or adding undeclared files does not make them valid.

The existing GitHub Pages workflow now builds and verifies this site using locked
dependencies. Pull requests build a preview artifact; deployment remains guarded
to `main` through the existing `github-pages` environment. The site runs as static
GitHub Pages content and needs no always-on research host. It is not a collector,
experiment scheduler or trading service.

The economic decision remains **DO_NOT_DEPLOY / WITHHOLD_ADVANCEMENT**. Public
accessibility does not close the qualified-capture, target-execution, inference
or fresh-evaluation gates in the [current memo](CURRENT_RESEARCH_DECISION.md).
