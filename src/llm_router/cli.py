"""Command line: serve, explain a routing choice, manage policies and run evaluations."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from llm_router.config import catalog_path, load_catalog, parse_catalog

if TYPE_CHECKING:
    from llm_router.store import Store

DATA = Path("data/llmrouterbench.npz")
TRAINED_ON = "LLMRouterBench recorded answers, six 2025 models"


def serve(args: argparse.Namespace) -> None:
    import uvicorn

    from llm_router.app import app_from_environment

    uvicorn.run(app_from_environment(), host=args.host, port=args.port)


def explain(args: argparse.Namespace) -> None:
    from llm_router.engine import Engine
    from llm_router.providers import SimulatedProvider
    from llm_router.schemas import ChatRequest
    from llm_router.store import Store

    engine = Engine(load_catalog(), SimulatedProvider(), Store("sqlite://"))
    options = {"task": args.task, "plan": args.plan}
    request = ChatRequest.model_validate(
        {"messages": [{"role": "user", "content": args.prompt}], "router": options}
    )
    trace = engine._start(request)
    models = engine.eligible(request, trace.prompt_tokens)
    policy = engine.policy_for(request)
    name, reason = engine.pick(policy, request, trace.task, trace.prompt_tokens, models)
    print(f"task:   {trace.task}\nmodel:  {name}\nreason: {reason}")
    for other, model in sorted(
        models.items(), key=lambda kv: engine.estimate(kv[1], request, trace.prompt_tokens)
    ):
        cost = engine.estimate(model, request, trace.prompt_tokens)
        print(f"  {'>' if other == name else ' '} {other:<20} about ${cost:.6f}")


def prepare(args: argparse.Namespace) -> None:
    from llm_router.evaluation.llmrouterbench import prepare as build

    table, dropped = build(args.release)
    table.save(DATA)
    print(f"{len(table)} prompts saved to {DATA}")
    for name, reasons in dropped.items():
        for reason, count in reasons.items():
            print(f"  left out {count} from {name}: {reason}")


def evaluate(args: argparse.Namespace) -> None:
    from llm_router.evaluation import compare
    from llm_router.evaluation.llmrouterbench import AnswerTable

    report, predictor = compare.evaluate(AnswerTable.load(DATA), TRAINED_ON)
    compare.write(report, Path("results"))
    predictor.save(Path("artifacts/benchmark-predictor.npz"))
    print(compare.to_markdown(report))


def _interview(args: argparse.Namespace) -> tuple:
    from llm_router.evaluation import interview

    catalog = load_catalog()
    names = args.models.split(",") if args.models else list(catalog.models)
    if unknown := {*names, args.judge} - set(catalog.models):
        raise SystemExit(f"not in the catalogue: {', '.join(sorted(unknown))}")
    items = interview.pick_items(interview.load_items(args.prompts), args.per_task)
    return interview, catalog, names, items, interview.Records(args.records)


def interview_run(args: argparse.Namespace) -> None:
    import asyncio

    from llm_router.providers import LiteLLMProvider, configured_providers

    interview, catalog, names, items, records = _interview(args)
    have = configured_providers()
    if not args.models:
        names = [n for n in names if catalog.models[n].provider in have]
    guess = interview.estimate(items, names, args.judge, catalog)
    print(f"{len(items)} prompts on {len(names)} models: roughly ${guess:.2f} from scratch")
    print(f"this run stops near ${args.max_cost:.2f}")
    if args.dry_run:
        return
    if lacking := {catalog.models[n].provider for n in (*names, args.judge)} - have:
        raise SystemExit(f"set an API key for: {', '.join(sorted(lacking))}")

    def progress(done: int, total: int, spent: float) -> None:
        print(f"\r{done}/{total} done, ${spent:.2f} spent", end="", flush=True)

    outcome = asyncio.run(
        interview.run(
            items,
            names,
            args.judge,
            catalog,
            LiteLLMProvider(),
            records,
            args.max_cost,
            progress=progress,
        )
    )
    print()
    for failure in outcome["failures"][:10]:
        print(f"failed: {failure}")
    unfinished = outcome["skipped"] + len(outcome["failures"])
    if unfinished:
        print(f"{unfinished} are unfinished; run again with a higher --max-cost to continue")
    args.models = ",".join(names)
    interview_report(args)


def interview_report(args: argparse.Namespace) -> None:
    interview, catalog, names, items, records = _interview(args)
    if not args.models:  # Only the models that some earlier run covered.
        names = [n for n in names if any(key[3] == n for key in records.answers)]
    result = interview.report(items, names, args.judge, catalog, records)
    text = interview.to_markdown(result)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "interview-evaluation.md").write_text(text)
    args.records.with_name("interview-spot-checks.md").write_text(
        interview.spot_checks(items, names, args.judge, records)
    )
    print(text)


def _store() -> Store:
    from llm_router.store import Store

    return Store(os.environ.get("DATABASE_URL", "sqlite:///router.db"))


def policy_check(args: argparse.Namespace) -> None:
    try:
        catalog = parse_catalog(args.file.read_text())
    except ValueError as error:
        raise SystemExit(f"{args.file} is not usable:\n{error}") from None
    print(f"{args.file} is valid: {catalog.version}")


def policy_history(_: argparse.Namespace) -> None:
    active = load_catalog().version
    for version, used in _store().catalog_history():
        when = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(used))
        print(f"{'>' if version == active else ' '} {version:<40} last loaded {when}")


def _saved(version: str) -> str:
    source = _store().catalog_source(version)
    if source is None:
        raise SystemExit(f"no saved policy {version}; see `llm-router policy history`")
    return source


def policy_show(args: argparse.Namespace) -> None:
    sys.stdout.write(_saved(args.version))


def policy_rollback(args: argparse.Namespace) -> None:
    source, path = _saved(args.version), catalog_path()
    current = path.read_text()
    try:  # Keep the file being replaced, even if no service has loaded it yet.
        _store().save_catalog(parse_catalog(current).version, current)
    except ValueError:
        broken = path.with_suffix(".broken.yaml")
        broken.write_text(current)
        print(f"the current file is invalid, so it is kept as {broken}")
    temporary = path.with_suffix(".tmp")
    temporary.write_text(source)
    temporary.replace(path)
    print(f"{path} is back to {args.version}; running services pick it up on their next check")


def main() -> None:
    parser = argparse.ArgumentParser(prog="llm-router", description=__doc__)
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("serve", help="run the service")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.set_defaults(run=serve)
    p = commands.add_parser("explain", help="show which model a prompt would go to")
    p.add_argument("prompt")
    p.add_argument("--task")
    p.add_argument("--plan")
    p.set_defaults(run=explain)
    p = commands.add_parser("prepare-data", help="build the evaluation table")
    p.add_argument("release", type=Path, help="unpacked bench-release folder")
    p.set_defaults(run=prepare)
    p = commands.add_parser("evaluate", help="compare policies on recorded answers (free)")
    p.set_defaults(run=evaluate)
    policy = commands.add_parser("policy", help="check, list and restore policies")
    actions = policy.add_subparsers(required=True)
    p = actions.add_parser("check", help="validate a catalogue file before using it")
    p.add_argument("file", type=Path)
    p.set_defaults(run=policy_check)
    p = actions.add_parser("history", help="list the policies the service has used")
    p.set_defaults(run=policy_history)
    p = actions.add_parser("show", help="print a saved policy")
    p.add_argument("version")
    p.set_defaults(run=policy_show)
    p = actions.add_parser("rollback", help="put a saved policy back in the catalogue file")
    p.add_argument("version")
    p.set_defaults(run=policy_rollback)
    interview = commands.add_parser("interview", help="score models on interview prompts")
    actions = interview.add_subparsers(required=True)
    for name, action, about in (
        ("run", interview_run, "call every model, then report (costs money)"),
        ("report", interview_report, "report on saved answers again, for free"),
    ):
        p = actions.add_parser(name, help=about)
        p.add_argument("--models", help="comma-separated; default all with an API key")
        p.add_argument("--judge", default="claude-sonnet-5-6")
        p.add_argument("--per-task", type=int, help="use only this many prompts of each task")
        p.add_argument("--prompts", type=Path, default=Path("evals/interview"))
        p.add_argument("--records", type=Path, default=Path("artifacts/interview.jsonl"))
        p.add_argument("--out", type=Path, default=Path("results"))
        p.set_defaults(run=action)
        if name == "run":
            p.add_argument("--max-cost", type=float, default=5.0, help="dollars; default 5")
            p.add_argument("--dry-run", action="store_true", help="only estimate the cost")
    args = parser.parse_args()
    args.run(args)
