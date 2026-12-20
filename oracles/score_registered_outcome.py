"""Grade a paired measurement exercise using pinned inputs and the two captured streams."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from registered_inputs import acquisition
from registered_measurements import coefficients, native_region, native_windows, slices
from score_measurement_outcome import (IncorrectRefusal, IncorrectValues, InputChanged,
                                       InvalidFormat, OutcomeError, document)
from score_measurement_task import check, check_sources, inventory

TASKS = {"pair-a": "A", "pair-b": "B", "pair-swap": "swap", "pair-c": "C",
         "pair-bins": "uncalibrated", "pair-energy": "uncalibrated", "pair-partial": None}
REFUSALS = {"pair-c": "MISSING_ALIGNMENT", "pair-energy": "MISSING_ENERGY_CALIBRATION",
            "pair-partial": "MISSING_SPATIAL_COUNTS"}


def reference(case):
    req = case.request
    evidence = req["alignment"]
    matrix = coefficients(evidence)
    checkpoint = None
    if evidence["kind"] == "landmarks":
        test, = (p for p in evidence["pairs"] if p["role"] == "checkpoint")
        source, dest = test["from"], test["to"]
        predicted = matrix[:2] @ [source["x"], source["y"], 1]
        checkpoint = math.dist(predicted, [dest["x"], dest["y"]])
    recipe = req["recipe"]
    _, indices, _, samples = native_region(case, recipe["roi"], matrix)
    h, w, _ = case.detector.shape
    mask = np.zeros(h*w, dtype=int)
    mask[indices] = 1
    positions = np.stack([indices % w + .5, indices // w + .5, np.ones(len(indices))])
    centers = np.linalg.solve(matrix, positions)[:2].T
    spectrum = samples.sum(axis=0)
    _, totals = native_windows(case, recipe["windows"], spectrum)

    rows, cols = case.image.shape
    origins, owners = [], []
    for y, top, height in slices(rows, 6, 2, 1):
        for x, left, width in slices(cols, 6, 2, 1):
            if x+left <= 3 < x+left+width and y+top <= 3 < y+top+height:
                owners.append(len(origins))
            origins.append([x, y])
    owner, = owners
    first = np.pad(case.image, 1, mode="edge")[:6, :6]
    valid = np.pad(np.ones_like(case.image, dtype=int), 1)[:6, :6]
    return dict(forward=matrix[:2].ravel().tolist(), checkpoint=checkpoint,
                indices=indices.tolist(), mask=mask.tolist(), imageCenters=centers.tolist(),
                samples=samples.tolist(), spectrum=spectrum.tolist(), totals=[v["counts"] for v in totals],
                origins=origins, first=first.ravel().tolist(), valid=valid.ravel().tolist(),
                seamOwner=owner, labels=(case.image >= 128).astype(int).ravel().tolist())


def compare(actual, expected, field):
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise IncorrectValues(f"Wrong shape for {field}")
        for i, item in enumerate(expected):
            compare(actual[i], item, f"{field}[{i}]")
    elif isinstance(expected, float):
        if type(actual) not in (int, float) or not math.isclose(actual, expected, abs_tol=1e-9, rel_tol=0):
            raise IncorrectValues(f"Incorrect coordinate or sample at {field}")
    elif type(actual) is not type(expected) or actual != expected:
        raise IncorrectValues(f"Incorrect {field}")


def answer_evidence(answer, expected):
    files = inventory(answer)
    out, err = answer/"stdout.json", answer/"stderr.json"
    check(set(files) == {out, err} == set(answer.iterdir()), "Capture exactly stdout.json and stderr.json")
    check(bool(files[out]) != bool(files[err]), "One stream must have zero bytes")
    if files[err]:
        if not isinstance(expected, str) or document(err) != {"code": expected}:
            raise IncorrectRefusal("Incorrect refusal or extra diagnostic fields")
        return dict(answerBytes=files[err], outcome="declined", reason=expected)
    if isinstance(expected, str):
        raise IncorrectRefusal("A numeric answer is unsupported for this pair")
    values = document(out)
    check(set(values) == set(expected), "Unexpected or missing result fields")
    for field, value in expected.items():
        compare(values[field], value, field)
    return dict(answerBytes=files[out], outcome="measured", selected=len(values["indices"]),
                patches=len(values["origins"]))


def score(task, work):
    root = work / "input"
    try:
        check(not work.is_symlink(), "Expected a local trial")
        files = inventory(root)
        check(set(files) == set(root.iterdir()), "Unexpected folder")
        if task == "pair-partial":
            check_sources("eds-a", root)
        else:
            paths = {"field.ipr", "image.gsf", "map.spd"}
            if TASKS[task] != "uncalibrated":
                paths.add("map.spc")
            check(set(files) == {root/path for path in paths}, "Task inputs changed")
            case = acquisition(TASKS[task], root)
    except (OSError, ValueError) as exc:
        raise InputChanged("Task input set or content changed") from exc
    expected = REFUSALS[task] if task in REFUSALS else reference(case)
    try:
        result = answer_evidence(work/"answer", expected)
    except OutcomeError:
        raise
    except (OSError, ValueError, ArithmeticError, RecursionError) as exc:
        reason = str(exc) if type(exc) is ValueError else "Invalid or missing answer files"
        raise InvalidFormat(reason[:160]) from exc
    return dict(inputBytes=sum(files.values()), **result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    try:
        details = score(args.task, args.work)
    except OutcomeError as exc:
        print(json.dumps(dict(passed=False, failure=type(exc).__name__, reason=str(exc))))
    else:
        print(json.dumps(dict(passed=True, evidence=details), sort_keys=True))
