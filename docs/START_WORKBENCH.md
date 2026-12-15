# Start the local research workbench reliably

Use the checkout's standalone `workbench.py` launcher. It locates its own
repository, prefers that checkout's `.venv` interpreter, and starts the existing
loopback workbench with an absolute private-store path. It does not depend on
the terminal's current directory to find `research`.

## First setup

Install Python 3.11+ and [uv](https://docs.astral.sh/uv/getting-started/installation/),
then clone the repository and install its locked environment:

```bash
git clone https://github.com/evananann/crypto-exec-lab.git
cd crypto-exec-lab
uv sync --frozen
python workbench.py --check
python workbench.py
```

Open the printed URL, normally `http://127.0.0.1:3000`. Keep the terminal open
while using the app; Ctrl+C stops it. This is a foreground local process, not an
installed service or a continuously running collection host.

The launcher never installs packages automatically. If the project `.venv` is
absent, it checks the Python used to invoke it. If that environment is missing
required modules or has an unsupported Python version, it prints the exact
`uv sync --frozen --directory ...` setup command and does not start a server.

## Start from another directory

Use the full path to the launcher, replacing `/path/to` with the actual location
of your clone:

```bash
python /path/to/crypto-exec-lab/workbench.py --check
python /path/to/crypto-exec-lab/workbench.py
```

The selected project interpreter is preserved even when its venv entry is a
symlink. The child receives the checkout as its working directory and explicit
import path. A copied `workbench.py` without the full checkout is rejected.

The older `python -m research.bot ...` commands still require the checkout as
the working directory and its dependencies. `research` is a source-checkout
workflow, not a standalone installed module. The frozen packaging configuration
and research engines are unchanged.

## Private data location

The default store is `private-model-store` beside the checkout, matching the
private-case launch instructions. It stays the same when you invoke the launcher
from different terminal directories. It is outside the repository and compatible
with the [private model-case workflow](PRIVATE_MODEL_CASES.md).

To reopen an existing private store or choose a different location:

```bash
python /path/to/crypto-exec-lab/workbench.py --store /path/to/existing-private-store
```

An explicitly supplied relative `--store` is resolved relative to **your calling
directory**, before the child changes directory. The launcher prints the absolute
selected location. It never moves, replaces or deletes an existing store, and
rejects a store inside the repository. If your cases are elsewhere, pass their
original store explicitly rather than assuming they were migrated.

## Check readiness or use another port

`--check` reports the selected interpreter, Python version, dependency-module
presence, checkout import identity, private-store location and planned URL. It
starts no server, creates no store and performs no account actions. It does not
install dependencies, verify locked versions, test native-library compatibility,
reserve a port or qualify a host. `uv sync --frozen` remains the installation step.

```bash
python workbench.py --check --store /path/to/private-store
python workbench.py --port 3050
```

The host remains loopback-only. Reserved and out-of-range ports are rejected.
If a chosen port is already in use, stop your existing process or deliberately
choose another port. The launcher does not kill another process or silently
change the selected port.

After startup, the first panel answers supported retained questions. For a new
supported case, expand **Fit models and evaluate a private research case**.
Synthetic examples demonstrate the method only; supplied cases remain descriptive
and unauthenticated. Starting the app does not collect market data, contact an
exchange, enroll a study, submit orders or authorize deployment.
