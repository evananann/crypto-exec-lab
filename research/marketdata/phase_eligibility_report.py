"""Offline, source-bound diagnosis of unchanged guarded activation eligibility."""

import argparse
from hashlib import sha256
import io
import json
from pathlib import Path

from research.marketdata import phase_eligibility as d
from research.marketdata import phase_concentration_report as artifacts

PUBLICATION = d.PUBLICATION
check, strict_equal = d.check, d.strict_equal
encoded, jsonl = artifacts.encoded, artifacts.jsonl
BINDINGS = Path(__file__).with_name("examples") / "phase-eligibility-bindings.json"
BINDINGS_SHA256 = "2a4faff6468841d5124cafe3c693224aa79060eb8aaa7308e5095d3f1de680ef"
MARKER = "VERIFIED_PHASE_ELIGIBILITY: retrospective causal-prefix geometry; all 18 sessions / 21600 buckets / 64800 original decisions; no new samples, policy change or promotion."
GENERATED = {"result.json", "sessions.jsonl", "receipts.jsonl", "README.md", "plot-data.json"}
ARTIFACTS = {"slot-audit.jsonl.gz", "figures/receipt-transitions.svg"}


def bindings():
    body = BINDINGS.read_bytes()
    check(sha256(body).hexdigest() == BINDINGS_SHA256)
    return json.loads(body)


def outputs():
    bound = bindings()
    check(bound["input_result_sha256"] == d.INPUT_SHA256)
    result, sessions, receipts, slots = d.explain()
    root = Path(__file__).resolve().parents[2]
    result.update(
        source_bindings_sha256=BINDINGS_SHA256,
        methods={
            str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in (
                Path(__file__),
                Path(d.__file__),
                Path(d.original.__file__),
                Path(d.original.p.__file__),
                BINDINGS,
            )
        },
    )
    result["decision"] = (
        "Keep guarded recalibration experimental. Missing activation in batch 0 is explained by prefix hit geometry, not missing data. No lower gate, replacement sample or production selection is justified by this retrospective diagnosis."
    )
    data = dict(
        input_result_sha256=d.INPUT_SHA256,
        sessions=[
            dict(
                session=s["session"],
                category=s["geometry"].get("category", "UNAVAILABLE"),
                transitions=s["geometry"].get("transitions", {}),
            )
            for s in sessions
        ],
    )
    lines = [
        "# Why guarded recalibration mostly abstained",
        "",
        result["decision"],
        "",
        "## Scope and causal separation",
        "",
        "This is a retrospective explanation of the already-published FIFO cutover trial, not a new validation sample, forecast, policy test or threshold search. Full source replay of the pinned prior endpoint runs first. All eighteen sessions, all 21,600 original buckets and all 64,800 decisions remain, including gaps and unfavorable outcomes. Earlier conclusions are not rewritten or pooled.",
        "",
        "The geometry function receives only the original schedule and the proposal's native-admitted causal calibration prefix. It cannot inspect later receipts, READY counts, deadline misses, realized activation or policy P&L. Recorded guarded controls and outcomes are attached afterwards as descriptive references; they are not inputs to the explanation or a new eligibility rule.",
        "",
        "## Exact mechanism",
        "",
        "For receipt R and scheduled phase q, a hit requires `0 < (q - R) mod 50ms <= 20ms`. A simultaneous receipt is excluded; the 20ms boundary is included. Let G be gained hits and L lost hits, N selected receipts, H remaining original post buckets from nominal activation, and r = min(1, 50ms × (N−1) / prefix span). The exact diagnostic forecast is `H × r × (G−L) / N`.",
        "",
        "Integer hit masks and rational factors are recomputed independently and compared with the unchanged published float forecast, including every one of its 600 post-bucket weights. This rational decomposition explains the original output; it never replaces it. Since r and H are positive for every available prefix, sign and zero are determined entirely by net hit changes. The rate cap can change magnitude, not create these zero forecasts.",
        "",
        "## All-session finding",
        "",
        f"Available prefixes: **{result['available_prefixes']}/18**; categories: **{result['categories']}**. Zero forecasts with a saturated frozen hit mask: **{result['zero_saturated']}**; zero forecasts with only partial frozen hits: **{result['zero_partial']}**. Rate-cap engagement: **{result['rate_cap_engaged_sessions']} sessions**. Nonzero phase shifts: **{result['nonzero_phase_shifts']}/18**.",
        "",
        "In all fourteen zero cases, the entire receipt hit mask is unchanged despite a nonzero phase shift. Five already hit every selected receipt at both phases; nine retain the same partial hit set. These are binary-alignment plateaus, not missing quotes, identical phase offsets, zero update rates, zero activation horizons or cancellation between gained/lost receipts.",
        "",
        "Negative sessions 3 and 11 lose two and one hits respectively, with no gains. Positive session 6 gains thirteen and loses three (net +10); session 12 gains fourteen and loses none (net +14). The medoid-plus-10ms proposal is not an optimizer of the existing phase's hit count; therefore it can leave the count unchanged or reduce it. No alternative phase, headroom, fee tier, threshold or forecast is searched here.",
        "",
        "| Session | Category | N | Frozen hits | Proposed hits | Gained | Lost | Active post buckets | Capped rate | Original forecast | Guarded applied |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for s in sessions:
        g = s["geometry"]
        if g["status"] != "AVAILABLE":
            lines.append(
                f"| {s['session']} | UNAVAILABLE | — | — | — | — | — | — | — | — | False |"
            )
            continue
        rate = g["rate"][0] / g["rate"][1]
        applied = any(e["applied"] for e in s["recorded_guarded_controls"])
        lines.append(
            f"| {s['session']} | {g['category']} | {g['selected_receipts']} | {g['hit_counts']['frozen']} | {g['hit_counts']['recalibrated']} | {g['transitions']['GAINED']} | {g['transitions']['LOST']} | {g['active_post_buckets']} | {rate:.6f} | {g['original_forecast']:.6f} | {applied} |"
        )
    lines += [
        "",
        "![Every session, including all zero forecasts](figures/receipt-transitions.svg)",
        "",
        "## What this does and does not establish",
        "",
        "The missing excitation is structural under the frozen receipt-only proxy: the baseline was already inside the same binary freshness window for most selected receipts. It does not establish that phase movement has zero effect on actual feature completion or worker scheduling. Receipt opportunity deliberately ignores computation, queueing, deadline and future phase drift. An unchanged prefix hit mask can coexist with different later READY counts.",
        "",
        "The original policy screen remains INCONCLUSIVE. Batch 0 has no positive forecasts and no guarded activations. Batch 1 passes the observed conjunction; batch 2 misses its deadline requirement. Outcome differences in sessions where both arms use the same phase remain runtime variation, not evidence of a changed policy action. Pooled gains never override the every-batch screen.",
        "",
        "The repaired FIFO boundary remains validated by the prior source replay: all 10,912 common computations match and no noncommon frames occur. This diagnosis adds no new independent observation, statistical significance, financial alpha, qualified host/clock claim or deployment clearance. No financial holdout or account action is used.",
        "",
        "## Research decision and next gate",
        "",
        "Keep the guard and its positive-forecast gate frozen. Do not lower the gate to manufacture activation or collect until an active batch appears. Before any new eligibility experiment, specify its economic/engineering decision, distinct target, fixed attempt budget, availability rule and all-slot comparison prospectively. Choose collection windows without using the observed forecast or READY outcome; report any unexcited batch as inconclusive. The current data explain the limitation but cannot validate a proposed replacement proxy.",
        "",
        "```bash",
        "uv run --frozen python -m research.marketdata.phase_eligibility_report verify --out reports/phase_eligibility_v1",
        "```",
        "",
    ]
    return {
        "result.json": encoded(result),
        "sessions.jsonl": jsonl(sessions),
        "receipts.jsonl": jsonl(receipts),
        "README.md": "\n".join(lines).encode(),
        "plot-data.json": encoded(data),
    }, slots


def render(data):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    with plt.rc_context({"svg.hashsalt": "phase-eligibility-v1", "font.family": "DejaVu Sans"}):
        fig, ax = plt.subplots(figsize=(11, 4))
        x = [s["session"] for s in data["sessions"]]
        ax.bar(
            [i - 0.18 for i in x],
            [s["transitions"].get("GAINED", 0) for s in data["sessions"]],
            width=0.36,
            label="Gained prefix hits",
        )
        ax.bar(
            [i + 0.18 for i in x],
            [-s["transitions"].get("LOST", 0) for s in data["sessions"]],
            width=0.36,
            label="Lost prefix hits",
        )
        ax.axhline(0, color="black", linewidth=0.7)
        ax.set_xticks(x)
        ax.set_xlabel("All 18 original sessions (zeros retained)")
        ax.set_ylabel("Receipt hit changes")
        ax.legend()
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(
            buf,
            format="svg",
            metadata=dict(
                Date=None,
                Creator="crypto-exec-lab",
                Description="plot_data_sha256=" + sha256(encoded(data)).hexdigest(),
            ),
        )
        plt.close(fig)
    return b"\n".join(line.rstrip() for line in buf.getvalue().splitlines()) + b"\n"


def write(out):
    out = Path(out)
    out.mkdir(exist_ok=True)
    expected, slots = outputs()
    for name, body in expected.items():
        (out / name).write_bytes(body)
    (out / "figures").mkdir(exist_ok=True)
    (out / "figures/receipt-transitions.svg").write_bytes(
        render(json.loads(expected["plot-data.json"]))
    )
    (out / "slot-audit.jsonl.gz").write_bytes(artifacts.compressed(jsonl(slots)))
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(out.rglob("*"))
        if p.is_file() and p.name != "checksums.json"
    }
    (out / "checksums.json").write_bytes(encoded(checks))


def verify(out):
    out = Path(out)
    check(out.is_dir() and not out.is_symlink())
    check(
        {p.name for p in out.iterdir()}
        == GENERATED | {"figures", "slot-audit.jsonl.gz", "checksums.json"}
    )
    paths = list(out.rglob("*"))
    check(len(paths) < 20 and all(not p.is_symlink() for p in paths))
    check(sum(p.stat().st_size for p in paths if p.is_file()) <= 100000000)
    checks = {
        str(p.relative_to(out)): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file() and p.name != "checksums.json"
    }
    strict_equal(json.loads((out / "checksums.json").read_bytes()), checks)
    expected, slots = outputs()
    check(all((out / n).read_bytes() == b for n, b in expected.items()))
    strict_equal(artifacts.read_compressed(out / "slot-audit.jsonl.gz", 21600), slots)
    bound = bindings()
    check(set(bound["artifacts_sha256"]) == ARTIFACTS)
    check({p.name for p in (out / "figures").iterdir()} == {"receipt-transitions.svg"})
    for name in ARTIFACTS:
        check(checks[name] == bound["artifacts_sha256"][name])
    check(
        ("plot_data_sha256=" + sha256(expected["plot-data.json"]).hexdigest()).encode()
        in (out / "figures/receipt-transitions.svg").read_bytes()
    )
    return json.loads(expected["result.json"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["write", "verify"])
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    try:
        write(args.out) if args.mode == "write" else verify(args.out)
        print(MARKER)
        return 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        ArithmeticError,
        StopIteration,
        EOFError,
    ):
        print(
            "BLOCKED_PHASE_ELIGIBILITY: source, prefix geometry or complete budget did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
