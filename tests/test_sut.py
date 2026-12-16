"""The system-under-test export must produce files the Trust Layer checks read."""
from __future__ import annotations

import csv
from pathlib import Path

import sut


def test_export_shapes(tmp_path):
    summary = sut.export(runs=5, out=tmp_path)
    assert summary["cases"] == 8
    assert summary["rows"] == 8 * 5

    runs = list(csv.DictReader(open(tmp_path / "runs.csv", encoding="utf-8")))
    assert {"task", "group", "run", "passed"} <= set(runs[0])
    assert {r["passed"] for r in runs} <= {"0", "1"}
    assert len({r["task"] for r in runs}) == 8
    assert sorted({int(r["run"]) for r in runs}) == [1, 2, 3, 4, 5]

    effects = list(csv.DictReader(open(tmp_path / "effects.csv", encoding="utf-8")))
    assert {"task", "text_pass", "effect_pass"} <= set(effects[0])
    assert len(effects) == 8

    labels = list(csv.DictReader(open(tmp_path / "labels.csv", encoding="utf-8")))
    assert {"human", "judge"} <= set(labels[0])
    assert len(labels) == 8


def test_stub_baseline_is_green(tmp_path):
    # With the deterministic stubs the chain passes every run, so pass^k is 1.0.
    sut.export(runs=3, out=tmp_path)
    runs = list(csv.DictReader(open(tmp_path / "runs.csv", encoding="utf-8")))
    assert all(r["passed"] == "1" for r in runs)
