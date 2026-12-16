"""Run this agent as a system under test and export its results in Trust Layer format.

The agent is the thing being measured. This runs the labelled set many times through
the real graph and writes three files the Trust Layer checks read:

  eval-out/runs.csv      task, group, run, passed   one row per run, for pass^k
  eval-out/effects.csv   task, text_pass, effect_pass   said it against did it
  eval-out/labels.csv    human, judge   the expected outcome against the agent's outcome

Then, in CI, the Trust Layer action gates a release on pass^k. With the deterministic
stubs this is a steady green baseline. Set LLM_MODEL and the provider key and it becomes
the real reliability curve of a live model, run after run.

  python3 sut.py --runs 20
  python3 sut.py --runs 20 --out eval-out --k 3 --bar 0.70   # also prints the verdict
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from triage.classifier import make_classifier
from triage.connectors import Registry
from triage.eval import STEPS, evaluate, load_labelled
from triage.graph import build_graph
from triage.llm import make_llm


def build_app():
    """Build the agent exactly as run.py does, honoring LLM_MODEL and the connectors config."""
    llm, chat_model, _ = make_llm()
    classifier, _ = make_classifier(chat_model)
    return build_graph(classifier, llm, Registry.from_config())


def chain_passed(case) -> bool:
    """The whole chain is right only when every step is right: routing and tool and args and outcome."""
    return all(getattr(case, step) for step in STEPS)


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def export(runs: int, out: Path) -> dict:
    cases = load_labelled()
    app = build_app()

    # runs.csv: every case, run through the graph `runs` times, pass or fail each time.
    run_rows, snapshot = [], None
    for i in range(1, runs + 1):
        result = evaluate(app, cases)
        snapshot = snapshot or result        # keep the first pass for the single-shot checks
        for case, label in zip(result.cases, cases):
            run_rows.append([case.id, label.get("intent") or "escalation", i, 1 if chain_passed(case) else 0])
    write_csv(out / "runs.csv", ["task", "group", "run", "passed"], run_rows)

    # effects.csv: the agent always returns a final answer (text_pass), but the outcome in the
    # world is right only when the chain is right and it did not confidently resolve the wrong thing.
    effect_rows = [[c.id, 1, 1 if chain_passed(c) and not c.confident_wrong else 0] for c in snapshot.cases]
    write_csv(out / "effects.csv", ["task", "text_pass", "effect_pass"], effect_rows)

    # labels.csv: the human's expected outcome against the agent's outcome, for agreement and kappa.
    label_rows = [[case["status"], c.status] for c, case in zip(snapshot.cases, cases)]
    write_csv(out / "labels.csv", ["human", "judge"], label_rows)

    passed_any = sum(r[3] for r in run_rows)
    return {"cases": len(cases), "runs": runs, "rows": len(run_rows), "passed_rows": passed_any}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run this agent as a Trust Layer system under test.")
    p.add_argument("--runs", type=int, default=20, help="times to run every case (default 20)")
    p.add_argument("--out", default="eval-out", help="folder for the CSV files (default eval-out)")
    p.add_argument("--k", type=int, default=3, help="print pass^k as a reminder (the gate is the Trust Layer action)")
    p.add_argument("--bar", type=float, default=0.70, help="the pass^k bar, for the printed verdict")
    args = p.parse_args(argv)
    if args.runs < 1:
        p.error("--runs must be 1 or more")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    summary = export(args.runs, out)
    print(f"{summary['cases']} cases x {summary['runs']} runs -> {summary['rows']} rows in {out}/")
    print(f"  runs.csv, effects.csv, labels.csv written")
    print(f"Gate these with the Trust Layer checks, for example:")
    print(f"  python3 check.py passk {out}/runs.csv --k {args.k} --bar {args.bar} --gate")
    return 0


if __name__ == "__main__":
    sys.exit(main())
