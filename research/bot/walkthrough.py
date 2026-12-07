"""Finite offline walkthrough: two synthetic workflows and a verified public decision."""

import argparse
from html import escape
from pathlib import Path
import tempfile

from research.bot import brief, core, decisions, study_library as library

TASKS = {library.IDS[0]: "forecast-example", library.IDS[1]: "cost-example"}
FINAL = {"summary.json", "report.md", "index.html", "checksums.json"}
PLANNING = {"manifest.json"} | {k + "-protocol.json" for k in TASKS}
ROOT_NAMES = PLANNING | FINAL | set(TASKS.values()) | {"public-brief"}
ERRORS = (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError)


def require(ok):
    if not ok:
        raise ValueError("Walkthrough source, plan or artifact integrity did not verify.")


def methods():
    paths = (
        Path(__file__),
        Path(brief.__file__),
        Path(brief.execution.__file__),
        Path(brief.fee_frontier.__file__),
        Path(brief.workbench.__file__),
    )
    return dict(library.methods(), **{str(p.relative_to(core.ROOT)): core.sha(p) for p in paths})


def plan():
    protocols = library.example_protocols()
    for p in protocols.values():
        inner = p.get("evaluation", p)
        require(inner["metadata"]["evidence_kind"] == "synthetic")
    anchors = (brief.workbench.CAMPAIGN, brief.execution.PUBLICATION, brief.fee_frontier.SOURCE)
    return dict(
        schema_version=1,
        workflow="offline_research_walkthrough_v1",
        library=library.catalog(),
        protocols=protocols,
        methods=methods(),
        public_inventory_sha256={
            str(p.relative_to(core.ROOT)): core.sha(p / "checksums.json") for p in anchors
        },
        task_order=list(TASKS) + ["public-brief"],
        scope="Fixed offline demonstration. Both executable study examples use synthetic data. The public decision brief is a separate source-verified publication. No pooled inference, raw-market replay, new observations, host qualification or deployment.",
    )


def read(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4_000_000)
    data = path.read_bytes()
    require(len(data) <= 4_000_000)
    return data


def tree(folder):
    folder = Path(folder)
    require(folder.is_dir() and not folder.is_symlink())
    result, total = {}, 0
    for p in folder.rglob("*"):
        require(not p.is_symlink() and (p.is_dir() or p.is_file()))
        require(len(result) < 100)
        if p.is_file():
            size = p.stat().st_size
            total += size
            require(size <= 4_000_000 and total <= 32_000_000)
        result[str(p.relative_to(folder))] = core.sha(p) if p.is_file() else None
    return result


def verify_plan(out):
    out = Path(out)
    tree(out)
    require({p.name for p in out.iterdir()} <= ROOT_NAMES)
    expected = plan()
    require(core.strict_json(read(out / "manifest.json")) == expected)
    for id, p in expected["protocols"].items():
        require(read(out / (id + "-protocol.json")) == core.encoded(p))
    return expected


def verify_example(protocol, folder):
    """Replay synthetic fixtures privately; compare the entire generated artifact tree."""
    actual = tree(folder)
    result = decisions.verify(folder)
    require(not result["conclusion"].startswith(("BLOCKED", "NEEDS", "UNSUPPORTED")))
    with tempfile.TemporaryDirectory(prefix="cel-walkthrough-verify-") as tmp:
        target = Path(tmp) / "expected"
        expected = decisions.run(protocol, target)
        require(actual == tree(target) and result == expected)
    return result


def summarize(out, manifest):
    rows = []
    for id, name in TASKS.items():
        r = verify_example(out / (id + "-protocol.json"), out / name)
        require("SYNTHETIC" in r["scope"] and r["deployment_authorized"] is False)
        rows.append(
            dict(
                template_id=id,
                evidence_kind="synthetic",
                conclusion=r["conclusion"],
                scope=r["scope"],
                report=name + "/report.html",
                new_observations=0,
            )
        )
    brief.verify(out / "public-brief")
    public = core.strict_json(read(out / "public-brief/evidence.json"))
    require(manifest == verify_plan(out))
    return dict(
        schema_version=1,
        status="VERIFIED_OFFLINE_WALKTHROUGH",
        workflow_demonstrations=rows,
        published_evidence=dict(
            evidence_kind="source_verified_publication",
            as_of=public["as_of"],
            decision=public["decision"],
            research_action=public["research_action"],
            campaign_conclusion=public["campaign"]["conclusion"],
            completed_sessions=public["campaign"]["completed_sessions"],
            expected_sessions=public["campaign"]["expected_sessions"],
            evidence_gates=public["evidence_gates"],
            report="public-brief/index.html",
        ),
        template_library=manifest["library"],
        methods=manifest["methods"],
        new_observations=0,
        orders_submitted=0,
        host_qualified=False,
        formal_conclusion_authorized=False,
        deployment_authorized=False,
        scope=manifest["scope"],
    )


def render(r):
    p = r["published_evidence"]
    text = (
        "# Research walkthrough\n\n**Software demonstration complete; public decision: "
        + p["decision"].replace("_", " ")
        + "**\n\n"
        + r["scope"]
        + "\n\n"
    )
    text += "## 1. Two supported questions: synthetic workflow demonstrations\n\n"
    cards = []
    for row in r["workflow_demonstrations"]:
        spec = next(t for t in r["template_library"]["templates"] if t["id"] == row["template_id"])
        text += (
            "### "
            + spec["title"]
            + "\n\nSYNTHETIC: "
            + row["conclusion"]
            + "\n\nUnits: "
            + spec["primary_units"]
            + ". Controls: "
            + ", ".join(spec["controls"])
            + ".\n\n"
            + spec["conclusion_scope"]
            + "\n\n[Open workflow report]("
            + row["report"]
            + ")\n\n"
        )
        cards.append(
            '<section><p class="tag">Synthetic workflow demonstration</p><h2>'
            + escape(spec["title"])
            + "</h2><p>"
            + escape(row["conclusion"])
            + "</p><p>"
            + escape(spec["primary_units"])
            + "</p><p>"
            + escape(spec["conclusion_scope"])
            + '</p><a href="'
            + row["report"]
            + '">Open workflow report</a></section>'
        )
    text += (
        "## 2. Separate public evidence and research decision\n\nDated snapshot: "
        + p["as_of"]
        + ". Campaign: "
        + p["campaign_conclusion"]
        + f" ({p['completed_sessions']}/{p['expected_sessions']} completed).\n\nResearch action: "
        + p["research_action"]
        + ". The demonstrations above cannot change this decision.\n\n[Open source-verified public decision brief](public-brief/index.html)\n\n"
    )
    text += (
        "## 3. Remaining gates\n\n"
        + "\n".join(
            "- " + g["id"] + ": " + g["state"] + ". " + g["detail"] for g in p["evidence_gates"]
        )
        + "\n\nNo live scheduler, collection host or trading process is installed. No returns, Sharpe ratio or economic conclusion is pooled across these separate sources.\n"
    )
    html = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Research walkthrough</title><style>body{font:16px/1.6 system-ui;color:#18372f;max-width:960px;margin:2rem auto;padding:0 20px}h1{font:36px Georgia}section{padding:20px;border:1px solid #c9d9cd;margin:20px 0;border-radius:8px}p,li,a,h1,h2{overflow-wrap:anywhere}.tag{font-size:13px;font-weight:bold;color:#775921}a{color:#205f49}@media print{section{break-inside:avoid}}</style><main><h1>Research walkthrough</h1><p><strong>Public decision: '
        + escape(p["decision"].replace("_", " "))
        + "</strong></p><p>"
        + escape(r["scope"])
        + "</p>"
        + "".join(cards)
        + '<section><p class="tag">Separate public evidence</p><h2>'
        + escape(p["campaign_conclusion"])
        + "</h2><p>"
        + escape(p["as_of"])
        + f" · {p['completed_sessions']}/{p['expected_sessions']} completed sessions.</p><p>Research action: "
        + escape(p["research_action"])
        + '. Synthetic examples cannot change this decision.</p><a href="public-brief/index.html">Open source-verified public decision brief</a></section><h2>Remaining evidence gates</h2><ul>'
        + "".join(
            "<li>" + escape(g["id"] + ": " + g["state"] + ". " + g["detail"]) + "</li>"
            for g in p["evidence_gates"]
        )
        + "</ul><p>No live scheduler, collection host or trading process is installed. No pooled returns or Sharpe ratio.</p></main></html>"
    )
    return text, html


def verify(out):
    out = Path(out)
    actual = tree(out)
    require({p.name for p in out.iterdir()} == ROOT_NAMES)
    hashes = core.strict_json(read(out / "checksums.json"))
    require(hashes == {k: v for k, v in actual.items() if v is not None and k != "checksums.json"})
    manifest = verify_plan(out)
    r = summarize(out, manifest)
    require(core.strict_json(read(out / "summary.json")) == r)
    md, html = render(r)
    require(read(out / "report.md").decode() == md and read(out / "index.html").decode() == html)
    require(actual == tree(out))
    return r


def run(out, resume=False):
    out = Path(out)
    resolved = out.resolve()
    if resolved.is_relative_to(core.ROOT):
        require(
            resolved != core.ROOT / "data/raw" and resolved.is_relative_to(core.ROOT / "data/raw")
        )
    if resume:
        manifest = verify_plan(out)
        if any((out / name).exists() for name in FINAL):
            return verify(out)
    else:
        manifest = plan()
        out.mkdir(parents=True, exist_ok=False, mode=0o700)
        for id, p in manifest["protocols"].items():
            core.save(out / (id + "-protocol.json"), p)
        # The complete plan is persisted before any evaluator or source brief runs.
        core.save(out / "manifest.json", manifest)
    for id, name in TASKS.items():
        target = out / name
        if target.exists():
            verify_example(out / (id + "-protocol.json"), target)
        else:
            r = decisions.run(out / (id + "-protocol.json"), target)
            require(not r["conclusion"].startswith(("BLOCKED", "NEEDS", "UNSUPPORTED")))
    target = out / "public-brief"
    brief.verify(target) if target.exists() else brief.write(target)
    r = summarize(out, manifest)
    core.save(out / "summary.json", r)
    md, html = render(r)
    (out / "report.md").write_text(md)
    (out / "index.html").write_text(html)
    core.save(out / "checksums.json", {k: v for k, v in tree(out).items() if v is not None})
    return verify(out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for action in ("run", "verify"):
        cli = sub.add_parser(action)
        cli.add_argument("--out", type=Path, required=True)
        if action == "run":
            cli.add_argument("--resume", action="store_true")
    a = p.parse_args()
    try:
        r = verify(a.out) if a.action == "verify" else run(a.out, a.resume)
        print(
            r["status"]
            + ": "
            + r["published_evidence"]["decision"]
            + "; no new observations or deployment."
        )
        return 0
    except ERRORS:
        print(
            "BLOCKED_WALKTHROUGH: preserve incomplete artifacts; matching source, code and a fresh or verified resumable output are required."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
