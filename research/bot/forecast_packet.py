"""Location-independent replay of completed supplied-forecast benchmark studies."""

import argparse
from base64 import b64decode, b64encode
import hashlib
from pathlib import Path
import tempfile

from research.bot import core, decisions, uncertainty, brief, design_restore

KIND = "PORTABLE_CSV_FORECAST_REPLAY_V1"
QUESTION = "Does the candidate improve a forecast?"
MAX_SOURCE_BYTES = 2000000
MAX_PACKET_BYTES = 4000000
MAX_REQUEST_BYTES = 5500000
LIMITS = [
    "The packet contains the exact source CSV and metadata, including any identifiers or private text they contain. It is not an anonymized dataset. Inspect and protect the download before sharing.",
    "Private workspace paths and free-form question context are omitted. A canonical forecast-comparison question replaces that context; structured parameters, controls, input bytes and numerical outputs are preserved.",
    "Replaying creates temporary local source bindings, not the original frozen protocol identity. The original study is unchanged. The replay identity hashes bundled bytes, settings and methods; it is not a physical-event identifier or proof of independent evidence.",
    "Matching calculations and byte hashes do not authenticate source origin, creation time, model training, unseen data or independent preregistration. A self-consistent packet can be constructed by another caller.",
    "Both local-only and zero controls, all declared opportunities, coverage failures and exploratory uncertainty remain. Same-evidence replay adds no observations and authorizes no research advancement or deployment.",
    "Only completed single CSV forecast benchmark studies are supported. Challenger families, market fitting, cost studies and incomplete/error results are not silently converted or reduced to a selected candidate.",
]
FLAGS = dict(
    same_evidence_replay=True,
    independent_replication=False,
    source_origin_authenticated=False,
    creation_time_authenticated=False,
    new_market_observations=0,
    account_actions_performed=0,
    research_advancement_authorized=False,
    deployment_authorized=False,
)
ERRORS = (
    core.StudyError,
    OSError,
    ValueError,
    KeyError,
    TypeError,
    ArithmeticError,
    RecursionError,
)


def require(ok):
    if not ok:
        raise ValueError("Invalid forecast replay packet")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def methods():
    paths = [
        Path(__file__),
        core.ROOT / "uv.lock",
        *(Path(m.__file__) for m in (core, decisions, uncertainty, brief, design_restore)),
    ]
    return {str(p.relative_to(core.ROOT)): core.sha(p) for p in paths}


def assemble(evaluation, policy, raw, decision, data, metadata):
    source_hashes = dict(csv=digest(data), metadata=digest(metadata))
    recipe = dict(
        parameters=evaluation["parameters"],
        inference=evaluation["inference"],
        policy=policy,
        source_sha256=source_hashes,
        methods=methods(),
    )
    return dict(
        schema_version=1,
        kind=KIND,
        question=QUESTION,
        **recipe,
        inputs=dict(
            csv_base64=b64encode(data).decode(), metadata_base64=b64encode(metadata).decode()
        ),
        replay_identity_sha256=digest(core.encoded(recipe)),
        expected=dict(evaluation=raw, benchmark_decision=decision),
        limitations=list(LIMITS),
        **FLAGS,
    )


def export(run):
    try:
        run = Path(run)
        require(run.is_dir() and not run.is_symlink())
        for name in ("protocol.json", "result.json", "checksums.json"):
            path = run / name
            require(
                path.is_file() and not path.is_symlink() and path.stat().st_size <= core.MAX_BYTES
            )
        p = core.strict_json((run / "protocol.json").read_bytes())
        require(isinstance(p, dict) and p.get("product") == decisions.PRODUCT)
        require(isinstance(p.get("policy"), dict) and p["policy"].get("family_size") == 2)
        e = p["evaluation"]
        require(e["source"] == "csv" and e["data_state"] == "ATTACHED")
        data_path = Path(e["source_bindings"]["data"]["path"])
        meta_path = Path(e["source_bindings"]["metadata"]["path"])
        require(all(path.is_file() and not path.is_symlink() for path in (data_path, meta_path)))
        require(
            0 < meta_path.stat().st_size <= 65536
            and 0 < data_path.stat().st_size
            and data_path.stat().st_size + meta_path.stat().st_size <= MAX_SOURCE_BYTES
        )
        original = decisions.verify(run)
        require("message" not in original and "benchmark_decision" in original)
        data = data_path.read_bytes()
        metadata = meta_path.read_bytes()
        require(
            0 < len(data)
            and 0 < len(metadata) <= 65536
            and len(data) + len(metadata) <= MAX_SOURCE_BYTES
        )
        before = methods()
        raw = core.evaluate(e)
        decision = decisions.assess(e, raw, p["policy"])
        for key, value in raw.items():
            actual = original["evaluation_conclusion"] if key == "conclusion" else original.get(key)
            require(design_restore.equivalent(actual, value))
        require(design_restore.equivalent(original["benchmark_decision"], decision))
        require(original["conclusion"] == decision["verdict"])
        decisions.validate(p)
        require(before == methods())
        packet = assemble(e, p["policy"], raw, decision, data, metadata)
        require(len(core.encoded(packet)) <= MAX_PACKET_BYTES)
        return packet
    except ERRORS:
        raise core.StudyError(
            "BLOCKED_FORECAST_PACKET",
            "A complete single CSV forecast benchmark, its original source bytes and recomputed outcomes are required. No packet is issued.",
        ) from None


def replay(packet_bytes):
    try:
        require(type(packet_bytes) is bytes and 0 < len(packet_bytes) <= MAX_PACKET_BYTES)
        packet = core.strict_json(packet_bytes)
        require(isinstance(packet, dict) and packet.get("kind") == KIND)
        require(design_restore.equivalent(packet.get("methods"), methods()))
        inputs = packet["inputs"]
        require(isinstance(inputs, dict) and set(inputs) == {"csv_base64", "metadata_base64"})
        require(
            all(
                isinstance(v, str) and 0 < len(v) <= 4 * ((MAX_SOURCE_BYTES + 2) // 3)
                for v in inputs.values()
            )
        )
        data = b64decode(inputs["csv_base64"], validate=True)
        metadata = b64decode(inputs["metadata_base64"], validate=True)
        require(
            0 < len(data)
            and 0 < len(metadata) <= 65536
            and len(data) + len(metadata) <= MAX_SOURCE_BYTES
        )
        before = methods()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "input.csv"
            meta_path = root / "metadata.json"
            csv_path.write_bytes(data)
            meta_path.write_bytes(metadata)
            p = decisions.prepare(
                QUESTION,
                core.FAMILIES[0],
                "csv",
                packet["parameters"],
                csv_path,
                meta_path,
                packet["inference"],
            )
            raw = core.evaluate(p["evaluation"])
            decision = decisions.assess(p["evaluation"], raw, p["policy"])
            fresh = assemble(p["evaluation"], p["policy"], raw, decision, data, metadata)
            decisions.validate(p)
        require(before == methods() and design_restore.equivalent(packet, fresh))
        return dict(
            schema_version=1,
            status="VERIFIED_SAME_EVIDENCE_FORECAST_REPLAY",
            packet_sha256=digest(packet_bytes),
            replay_identity_sha256=fresh["replay_identity_sha256"],
            conclusion=decision["verdict"],
            evidence_kind=raw["evidence_kind"],
            evaluation=raw,
            benchmark_decision=decision,
            methods=methods(),
            original_protocol_modified=False,
            source_paths_relocated=True,
            formal_conclusion_authorized=False,
            limitations=list(LIMITS),
            **FLAGS,
        )
    except ERRORS:
        raise core.StudyError(
            "BLOCKED_FORECAST_REPLAY",
            "The bounded packet, matching methods, source bytes or expected forecast outcomes did not reproduce. Preserve the original packet and checkout; no replay result is issued.",
        ) from None


def render(result):
    text = (
        "# Portable forecast replay\n\n**"
        + result["conclusion"]
        + "** — verified replay of the same bundled evidence.\n\n"
    )
    text += (
        "Replay identity: `"
        + result["replay_identity_sha256"]
        + "`. This is a byte/settings/method identity, not proof of independent observations.\n\n"
    )
    raw = result["evaluation"]
    text += f"Evidence class: {result['evidence_kind']}. Eligible opportunities: {raw['eligible_opportunities']} / {raw['total_opportunities']}. Primary metric: {raw['primary_metric']}.\n\n"
    text += "| Forecast | MAE bps | MSE bps squared |\n|---|---:|---:|\n"
    for name, metrics in raw["metrics"].items():
        text += f"| {name} | {metrics['mae_bps']:.6f} | {metrics['mse_bps_squared']:.6f} |\n"
    text += (
        "\nBoth-control decision: **"
        + result["benchmark_decision"]["verdict"]
        + "**. Intervals remain exploratory and conditional; no promotion or deployment is authorized.\n\n"
    )
    decision = result["benchmark_decision"]
    interval = decision["simultaneous_uncertainty"]
    text += (
        "Interval status: "
        + interval["status"]
        + ". Required loss reduction: "
        + str(decision["minimum_effect"])
        + " in primary-loss units.\n\n"
    )
    text += "| Control | Mean loss reduction | Observed hurdle cleared? | Simultaneous lower | Simultaneous upper |\n|---|---:|---|---:|---:|\n"

    def number(value):
        return "Unavailable" if value is None else format(value, ".8g")

    for name, comparison in decision["benchmarks"].items():
        bounds = interval["intervals"].get(name, {})
        text += f"| {name} | {number(comparison['loss_reduction'])} | {comparison['observed_clear']} | {number(bounds.get('lower'))} | {number(bounds.get('upper'))} |\n"
    text += "\n"
    text += "## Limits\n\n" + "\n".join("- " + v for v in LIMITS) + "\n"
    html = (
        brief.html_document(text)
        .replace(
            "<title>Research decision brief</title>", "<title>Portable forecast replay</title>"
        )
        .replace("</style>", "code{overflow-wrap:anywhere}</style>")
    )
    return text, html


def permitted(path, evidence):
    resolved = Path(path).resolve()
    if resolved.is_relative_to(core.ROOT):
        parts = resolved.relative_to(core.ROOT).parts
        require(evidence == "synthetic" and len(parts) > 2 and parts[:2] == ("data", "raw"))


def write_packet(run, out):
    packet = export(run)
    out = Path(out)
    permitted(out, packet["expected"]["evaluation"]["evidence_kind"])
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with out.open("xb") as f:
        f.write(core.encoded(packet))
    out.chmod(0o600)
    return packet


def write_replay(raw, out):
    result = replay(raw)
    out = Path(out)
    permitted(out, result["evidence_kind"])
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    (out / "packet.json").write_bytes(raw)
    core.save(out / "result.json", result)
    md, html = render(result)
    (out / "README.md").write_text(md)
    (out / "report.html").write_text(html)
    core.save(out / "checksums.json", {p.name: core.sha(p) for p in out.iterdir()})
    return result


def verify(out):
    try:
        out = Path(out)
        require(out.is_dir() and not out.is_symlink())
        names = {"packet.json", "result.json", "README.md", "report.html"}
        require({p.name for p in out.iterdir()} == names | {"checksums.json"})
        require(
            all(
                p.is_file() and not p.is_symlink() and p.stat().st_size <= MAX_PACKET_BYTES
                for p in out.iterdir()
            )
        )
        require(
            core.strict_json((out / "checksums.json").read_bytes())
            == {n: core.sha(out / n) for n in names}
        )
        result = replay((out / "packet.json").read_bytes())
        require(
            design_restore.equivalent(core.strict_json((out / "result.json").read_bytes()), result)
        )
        md, html = render(result)
        require((out / "README.md").read_text() == md and (out / "report.html").read_text() == html)
        return result
    except ERRORS:
        raise core.StudyError(
            "BLOCKED_FORECAST_REPLAY",
            "The portable replay files, source bytes or recomputed outcomes did not verify. No saved result is accepted.",
        ) from None


def from_upload(value):
    try:
        require(isinstance(value, dict) and set(value) == {"upload_base64"})
        encoded = value["upload_base64"]
        require(isinstance(encoded, str) and 0 < len(encoded) <= 4 * ((MAX_PACKET_BYTES + 2) // 3))
        return replay(b64decode(encoded, validate=True))
    except ERRORS:
        raise core.StudyError(
            "BLOCKED_FORECAST_REPLAY",
            "Upload one bounded forecast packet with matching methods and source bytes. No result is issued.",
        ) from None


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="mode", required=True)
    p = commands.add_parser("export")
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("replay")
    p.add_argument("--packet", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = commands.add_parser("verify")
    p.add_argument("--out", type=Path, required=True)
    a = cli.parse_args(argv)
    try:
        if a.mode == "export":
            write_packet(a.run, a.out)
            print(
                "PORTABLE_FORECAST_PACKET_WRITTEN: includes source CSV and metadata; inspect before sharing."
            )
        else:
            if a.mode == "replay":
                require(
                    a.packet.is_file()
                    and not a.packet.is_symlink()
                    and a.packet.stat().st_size <= MAX_PACKET_BYTES
                )
                r = write_replay(a.packet.read_bytes(), a.out)
            else:
                r = verify(a.out)
            print(
                r["status"]
                + ": "
                + r["conclusion"]
                + "; same evidence, no independent replication or deployment."
            )
        return 0
    except ERRORS:
        print(
            "BLOCKED_FORECAST_PACKET: matching methods, valid sources and recomputed outcomes are required. Preserve existing files."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
