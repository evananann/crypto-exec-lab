"""Research bot: prepare, execute or serve two bounded research study families."""

import argparse
from pathlib import Path

from research.bot import core, decisions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "ask"):
        cli = sub.add_parser(action)
        cli.add_argument("--question", required=True)
        cli.add_argument("--family", choices=core.FAMILIES)
        cli.add_argument("--source", choices=("published", "csv"), default="published")
        cli.add_argument("--metric", choices=("mae", "mse"))
        cli.add_argument("--horizon-ms", type=int, required=True)
        cli.add_argument("--delay-ms", type=int, default=50)
        cli.add_argument("--fee-bps-per-fill", type=float)
        cli.add_argument("--quantity-base", type=float, default=0.001)
        cli.add_argument("--max-quote-age-ms", type=int, default=2000)
        cli.add_argument("--hurdle-bps", type=float, default=0.0)
        cli.add_argument("--data", type=Path)
        cli.add_argument("--metadata", type=Path)
        cli.add_argument(
            "--block-ms",
            type=int,
            help="Optional exploratory forecast interval; freeze a clock block at least as long as the label horizon",
        )
        cli.add_argument("--replications", type=int, default=2000)
        cli.add_argument("--seed", type=int, default=42)
        cli.add_argument(
            "--minimum-effect",
            type=float,
            default=0.0,
            help="Required loss reduction, in selected primary metric units",
        )
        cli.add_argument("--out", type=Path, required=True)
    cli = sub.add_parser("run")
    cli.add_argument("--protocol", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli = sub.add_parser("serve")
    cli.add_argument("--host", choices=("127.0.0.1", "localhost"), default="127.0.0.1")
    cli.add_argument("--port", type=int, default=3000)
    cli.add_argument("--store", type=Path, default=Path("data/raw/research-bot"))
    cli.add_argument(
        "--recordings-dir",
        type=Path,
        help="Explicit local inbox containing recording folders with spool/, metadata/, recipe.json",
    )
    for action in ("market-prepare", "market-study"):
        cli = sub.add_parser(action)
        cli.add_argument("--config", type=Path, required=True)
        cli.add_argument("--out", type=Path, required=True)
    cli = sub.add_parser("market-run")
    cli.add_argument("--protocol", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli = sub.add_parser("market-example")
    cli.add_argument(
        "--samples-dir", type=Path, default=Path(__file__).with_name("examples") / "retained-native"
    )
    cli.add_argument("--out", type=Path, required=True)
    cli = sub.add_parser("market-verify")
    cli.add_argument("--path", type=Path, required=True)
    cli = sub.add_parser("evidence")
    cli.add_argument("--check-account", action="store_true")
    cli.add_argument("--region", choices=("eea", "global"), default="eea")
    cli = sub.add_parser("recording-audit")
    cli.add_argument("--spool", type=Path, required=True)
    cli.add_argument("--metadata", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli = sub.add_parser("recording-plan")
    cli.add_argument("--audit", type=Path, required=True)
    cli.add_argument("--recipe", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli = sub.add_parser("recording-verify")
    cli.add_argument("--path", type=Path, required=True)
    cli = sub.add_parser("recording-reproduce")
    cli.add_argument("--archive", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "serve":
        from research.bot.server import serve

        serve(args.host, args.port, args.store, args.recordings_dir)
        return 0
    if args.action == "recording-reproduce":
        from research.bot.recording_note import reproduce

        try:
            print(reproduce(args.archive, args.out)["status"])
            return 0
        except (core.StudyError, OSError, ValueError, KeyError, TypeError):
            print(
                "BLOCKED_INTEGRITY: Archived pilot did not reproduce; preserve the original files."
            )
            return 2
    if args.action.startswith("recording-"):
        from research.bot import recordings

        try:
            if args.action == "recording-audit":
                result = recordings.write(args.spool, args.metadata, args.out)
                print(result["status"])
                for issue in result["issues"]:
                    print(issue["code"] + ": " + issue["action"])
                return 0 if result["status"] == "READY_FOR_EXPLORATORY_PLANNING" else 2
            if args.action == "recording-verify":
                print("Verified recording audit:", recordings.verify(args.path)["status"])
                return 0
            recordings.plan(args.audit, args.recipe, args.out)
            print(
                "Explicit recipe converted to writer-clock plan:", args.out / "market-config.json"
            )
            return 0
        except (core.StudyError, OSError, ValueError, KeyError, TypeError, ArithmeticError):
            print(
                "BLOCKED_RECORDING: Audit or recipe did not verify. Preserve original inputs and use a fresh output directory."
            )
            return 2
    if args.action == "evidence":
        from research.bot.evidence import catalog, account_status

        try:
            result = catalog()
            if args.check_account:
                result["current_demo_connection"] = account_status(args.region)
            print(core.encoded(result).decode(), end="")
            return 0
        except (core.StudyError, OSError, ValueError, KeyError):
            print("BLOCKED_INTEGRITY: Existing evidence could not be verified.")
            return 2
    if args.action == "market-verify":
        from research.bot.decisions import verify

        try:
            result = verify(args.path)
            print("Market report inventory and input bindings verified:", result["conclusion"])
            return 0
        except (core.StudyError, OSError, ValueError, KeyError, TypeError):
            print("BLOCKED_INTEGRITY: Saved market workflow did not verify.")
            return 2
    if args.action.startswith("market-"):
        if args.out.exists():
            parser.error("choose a fresh output directory; prior runs are preserved")
        try:
            if args.action == "market-run":
                result = decisions.run(args.protocol, args.out)
            else:
                config = (
                    dict(
                        schema_version=1, mode="retained_native", samples_dir=str(args.samples_dir)
                    )
                    if args.action == "market-example"
                    else core.strict_json(args.config.read_bytes())
                )
                protocol = decisions.prepare_market(config)
                args.out.mkdir(parents=True, exist_ok=False)
                core.save(args.out / "protocol.json", protocol)
                if args.action == "market-prepare":
                    print("Market protocol frozen:", args.out / "protocol.json")
                    return 0
                result = decisions.run(args.out / "protocol.json", args.out / "run")
            print(result["conclusion"])
            print(result["answer"])
            print("Output:", args.out)
            return 2 if result["conclusion"].startswith("BLOCKED") else 0
        except (core.StudyError, OSError, ValueError, KeyError, TypeError) as error:
            print(error.code if isinstance(error, core.StudyError) else "BLOCKED_RECORDING")
            print(
                "Market workflow stopped; check the documented source schema and retained outputs."
            )
            return 2
    if args.out.exists():
        parser.error("choose a fresh output directory; prior runs are preserved")
    try:
        if args.action == "run":
            result = decisions.run(args.protocol, args.out)
        else:
            family = core.identify(args.question, args.family)
            values = {"horizon_ms": args.horizon_ms}
            if family == core.FAMILIES[0]:
                values["metric"] = args.metric
            else:
                values.update(
                    delay_ms=args.delay_ms,
                    fee_bps_per_fill=args.fee_bps_per_fill,
                    quantity_base=args.quantity_base,
                    max_quote_age_ms=args.max_quote_age_ms,
                    hurdle_bps=args.hurdle_bps,
                )
            if args.block_ms is None and (
                args.replications != 2000 or args.seed != 42 or args.minimum_effect != 0
            ):
                raise core.StudyError(
                    "NEEDS_SPECIFICATION", "Interval settings require --block-ms."
                )
            inference = (
                None
                if args.block_ms is None
                else dict(
                    block_ms=args.block_ms,
                    replications=args.replications,
                    seed=args.seed,
                    minimum_effect=args.minimum_effect,
                )
            )
            p = decisions.prepare(
                args.question, args.family, args.source, values, args.data, args.metadata, inference
            )
            args.out.mkdir(parents=True, exist_ok=False)
            core.save(args.out / "protocol.json", p)
            if args.action == "prepare":
                print("Protocol frozen:", args.out / "protocol.json")
                print("Data state:", p["data_state"])
                return 0
            result = decisions.run(args.out / "protocol.json", args.out / "run")
    except core.StudyError as error:
        if args.out.exists():
            print(error.code + ": " + str(error))
            return 2
        result = core.reject(args.out, args.question if hasattr(args, "question") else "", error)
    print(result["conclusion"])
    print(result.get("answer", result.get("message", "")))
    print("Output:", args.out)
    return 2 if result["conclusion"].startswith(("BLOCKED", "NEEDS", "UNSUPPORTED")) else 0


if __name__ == "__main__":
    raise SystemExit(main())
