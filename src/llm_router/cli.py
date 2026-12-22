"""Command line: serve, explain a routing choice, and run the offline evaluation."""

from __future__ import annotations

import argparse
from pathlib import Path

from llm_router.config import load_catalog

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
    request = ChatRequest(messages=[{"role": "user", "content": args.prompt}])
    trace = engine._start(request)
    models = engine.eligible(request, trace.prompt_tokens)
    policy = engine.catalog.routing.default_policy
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


def main() -> None:
    parser = argparse.ArgumentParser(prog="llm-router", description=__doc__)
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("serve", help="run the service")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.set_defaults(run=serve)
    p = commands.add_parser("explain", help="show which model a prompt would go to")
    p.add_argument("prompt")
    p.set_defaults(run=explain)
    p = commands.add_parser("prepare-data", help="build the evaluation table")
    p.add_argument("release", type=Path, help="unpacked bench-release folder")
    p.set_defaults(run=prepare)
    p = commands.add_parser("evaluate", help="compare policies on recorded answers (free)")
    p.set_defaults(run=evaluate)
    args = parser.parse_args()
    args.run(args)
