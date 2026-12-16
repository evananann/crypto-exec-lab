"""Publish the verified retained-question workflow as an allowlisted static site."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from research import portfolio_site
from research.bot import core, current_decision, research_library as library
from research.decision_study.okx_demo import DemoError

ASSETS = Path(__file__).with_name("presentation")
NAMES = ("public_lab.html", "public_lab.css", "public_lab.js")


def require(ok):
    if not ok:
        raise ValueError("Public research workflow did not verify.")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def verified_inputs():
    before = {
        str((folder / "checksums.json").relative_to(core.ROOT)): core.sha(folder / "checksums.json")
        for folder in (current_decision.PUBLICATION, library.PUBLICATION)
    }
    decision = current_decision.verify(current_decision.PUBLICATION)
    book = library.verify(library.PUBLICATION)
    require(before == {name: core.sha(core.ROOT / name) for name in before})
    require(book["selection"] is None)
    require([a["question_id"] for a in book["answers"]] == list(library.IDS))
    require(
        all(
            a["decision"] == "DO_NOT_DEPLOY" and not a["new_study_created"] for a in book["answers"]
        )
    )
    return decision, book, before


def files(folder):
    require(folder.is_dir() and not folder.is_symlink())
    result = {}
    for path in sorted(folder.rglob("*")):
        require(not path.is_symlink())
        if path.is_dir():
            continue
        require(path.is_file() and path.stat().st_size <= core.MAX_BYTES)
        result[path.relative_to(folder).as_posix()] = path.read_bytes()
    return result


def populate(output):
    decision, book, receipts = verified_inputs()
    portfolio_site.build(output)
    legacy_files = list(output.iterdir())
    require(all(p.is_file() and not p.is_symlink() for p in legacy_files))
    (output / "v1").mkdir()
    for path in legacy_files:
        shutil.copyfile(path, output / "v1" / path.name)
    (output / "questions").mkdir()
    questions = []
    for answer in book["answers"]:
        identifier = answer["question_id"]
        require(identifier in library.IDS)
        bundle = {**deepcopy(book), "selection": identifier, "answers": [deepcopy(answer)]}
        raw = core.encoded(bundle)
        name = "questions/" + identifier + ".json"
        (output / name).write_bytes(raw)
        md, page = library.render(bundle)
        (output / "questions" / (identifier + ".md")).write_text(md)
        (output / "questions" / (identifier + ".html")).write_text(page)
        questions.append(
            dict(
                id=identifier,
                question=answer["canonical_question"],
                scope=answer["interpreted_scope"],
                path=name,
                sha256=digest(raw),
            )
        )
    (output / "current").mkdir()
    snapshot = {
        name: (current_decision.PUBLICATION / name).read_bytes()
        for name in current_decision.FILES | {"checksums.json"}
    }
    require(
        core.strict_json(snapshot["checksums.json"])
        == {name: digest(snapshot[name]) for name in current_decision.FILES}
    )
    for name, raw in snapshot.items():
        (output / "current" / name).write_bytes(raw)
    metadata = dict(
        schema_version=1,
        kind="STATIC_RETAINED_RESEARCH_WORKFLOW_V1",
        as_of=decision["as_of"],
        decision=decision["decision"],
        research_action=decision["research_action"],
        questions=questions,
        sources=receipts,
        implementation={
            str(p.relative_to(core.ROOT)): core.sha(p)
            for p in (Path(__file__), Path(portfolio_site.__file__), *(ASSETS / n for n in NAMES))
        },
        verification="Parent packages and derived arithmetic verified at build; browser checks pinned answer bytes. This is saved research, not new computation, source authentication or a live account check.",
        new_observations=0,
        new_study_created=False,
        deployment_authorized=False,
    )
    data = (
        json.dumps(metadata, sort_keys=True, allow_nan=False)
        .replace("<", "\\u003c")
        .replace("&", "\\u0026")
    )
    template = (ASSETS / "public_lab.html").read_text()
    require(template.count("__CATALOG__") == 1)
    (output / "index.html").write_text(template.replace("__CATALOG__", data))
    shutil.copyfile(ASSETS / "public_lab.css", output / "public-lab.css")
    shutil.copyfile(ASSETS / "public_lab.js", output / "public-lab.js")
    core.save(output / "site.json", metadata)
    require(receipts == {name: core.sha(core.ROOT / name) for name in receipts})
    require(
        all(core.sha(core.ROOT / name) == sha for name, sha in metadata["implementation"].items())
    )
    inventory = {
        name: digest(raw) for name, raw in files(output).items() if name != "site-checksums.json"
    }
    (output / "site-checksums.json").write_bytes(core.encoded(inventory))


def build(output):
    output = Path(output)
    require(not output.exists() and not output.is_symlink())
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".public-lab-") as temp:
        staging = Path(temp) / "site"
        populate(staging)
        # Reserve a new destination before replacing our own empty reservation.
        output.mkdir(exist_ok=False)
        try:
            staging.replace(output)
        except OSError:
            output.rmdir()
            raise


def verify(output):
    output = Path(output)
    actual = files(output)
    require("site-checksums.json" in actual)
    require(
        core.strict_json(actual["site-checksums.json"])
        == {name: digest(raw) for name, raw in actual.items() if name != "site-checksums.json"}
    )
    with tempfile.TemporaryDirectory() as temp:
        expected = Path(temp) / "site"
        populate(expected)
        require(actual == files(expected))
    return core.strict_json(actual["site.json"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "verify"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        (build if args.mode == "build" else verify)(args.output)
        print("VERIFIED_STATIC_RESEARCH_WORKFLOW: retained evidence only; DO_NOT_DEPLOY.")
        return 0
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, core.StudyError, DemoError):
        print(
            "BLOCKED_PUBLIC_RESEARCH_WORKFLOW: source evidence, method or site bytes did not verify."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
