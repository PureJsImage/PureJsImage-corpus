"""Exercise the CLI against original files and independently replay exported jobs."""
import argparse
import json
from pathlib import Path
import subprocess

from registered_inputs import BCF, CONTROL, REAL, acquisition
from registered_measurements import same, verify


def run(cli, *args, failure=None):
    result = subprocess.run(["node", cli, *args], capture_output=True, text=True, timeout=150)
    if failure:
        same(result.returncode, 1, "refusal status")
        same(result.stdout, "", "refusal stdout")
        error = json.loads(result.stderr)["error"]
        same(error["code"], "UNSUPPORTED_OPERATION", "error code")
        if failure not in error["message"]:
            raise ValueError(error["message"])
        return error
    if result.returncode != 0 or result.stderr:
        raise ValueError(f"{args[0]} failed: {result.stderr[:256]}")
    return json.loads(result.stdout)


def store(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False))
    return path


def cli_check(cli, case, out):
    out.mkdir()
    name, files = case.name, case.files
    args = ["--registered", "--reader", "bcf" if name in BCF else "edax", "--input", files["detector"]]
    for key, flag in (("image", "--image"), ("spectrum", "--spc"), ("parameters", "--ipr")):
        if key in files:
            args.extend([flag, files[key]])
    if name == "69-G":
        args.extend(["--ipr-sha256", case.resources["parameters"][0], "--limits",
                     store(out/"limits.json", dict(maxIdentityBytes=1500000000))])
    inspection = run(cli, "inspect", *args)
    same(inspection["status"], case.refusal or "MISSING_ALIGNMENT", "inspection status")
    req = case.request
    if case.refusal == "MISSING_SPATIAL_COUNTS":
        same(inspection["pairs"], [], "incomplete map pairs")
        same(inspection["operations"]["storedSpectrum"], True, "aggregate availability")
        req["alignment"]["pairId"] = "0"*64
    elif name == "C":
        same(len(inspection["pairs"]), 1, "unrelated same-size pair")
    else:
        same(len(inspection["pairs"]), 2 if name == "P45" else 1, "available pairs")
        pair, = [p for p in inspection["pairs"] if p["imageDataset"] == req["imageDataset"]
                 and p["detectorDataset"] == req["detectorDataset"]]
        # Pass through only the opaque binding token, never its coordinates or data.
        req["alignment"]["pairId"] = pair["pairId"]
    if name == "uncalibrated":
        bad = dict(req, recipe=dict(req["recipe"], windows=acquisition("A").request["recipe"]["windows"]))
        run(cli, "plan", *args, "--request", store(out/"physical.json", bad), failure="energy calibration")
    plan = run(cli, "plan", *args, "--request", store(out/"request.json", req), failure=case.refusal)
    if case.refusal:
        return dict(input=name, refused=case.refusal)
    folder = out/"bundle"
    result = run(cli, "run", *args, "--plan", store(out/"plan.json", plan),
                 "--output", folder, "--embed-subset")
    answer = verify(folder, case)
    same({k: v for k, v in result.items() if k not in ("costs", "observed")}, answer["summary"],
         "CLI stdout")
    for mode in ("subset", "original"):
        proof = run(cli, "verify", "--bundle", folder, "--mode", mode, *(args if mode == "original" else []))
        same(proof["verified"], True, mode+" verification")
        same(proof["checks"]["originalContentMatched"], mode == "original", "identity verification")
    return answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, help="Existing browser or CLI directory")
    parser.add_argument("--case", choices=(*CONTROL, *REAL), help="Experiment name")
    parser.add_argument("--cli", type=Path, help="Built measurement CLI")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    if args.bundle:
        if not args.case or args.full or args.cli or args.output:
            parser.error("Supply --bundle and --case only")
        print(json.dumps(verify(args.bundle, acquisition(args.case))))
        return
    if not args.cli or not args.output:
        parser.error("Supply --cli and --output")
    args.output.mkdir()
    names = [args.case] if args.case else (*CONTROL, *REAL) if args.full else CONTROL
    results = []
    for name in names:
        item = cli_check(args.cli, acquisition(name), args.output/name)
        results.append(item)
        print(name, item.get("refused") or item["summary"]["total"], flush=True)
    store(args.output/"comparison.json", results)
    print(f"Verified {len(results)} registered experiments")


if __name__ == "__main__":
    main()
