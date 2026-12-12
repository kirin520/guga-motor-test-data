"""Recompute right-wheel CAN results offline with the archived MT analysis (NumPy)."""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import numpy as np

HERE = Path(__file__).resolve().parent
RECORDS = HERE.parents[2] / "NO-LOAD-01"
sys.path.insert(0, str(RECORDS / "mt-calibration-next"))
import analyze_mt_trials as mt


def first_ms(time, mask, duration_us=0):
    start = None
    for t, qualifies in zip(time, mask):
        if not qualifies:
            start = None
        else:
            if start is None:
                start = t
            if t - start >= duration_us:
                return float(start / 1000)
    return None


def startup(time, output, motor, target, end, trial, host):
    # The first target is staged before START. No PWM timestamp is inferred.
    keep = (time >= 0) & (time < end)
    t, rpm = time[keep], output[keep]
    forward = rpm * np.sign(target)
    early = t < 2_000_000
    i = np.argmax(abs(rpm[early]))
    j = np.argmax(abs(motor[keep][early]))
    tail = t > end - 2_000_000
    grid = np.r_[end - 2_000_000, t[tail], end]
    stats = mt.weighted_metrics(grid, np.interp(grid, t, rpm), target)
    stats.pop("limitsMet")  # The high-speed limits do not apply at 10 rpm.
    start = first_ms(t, forward >= 0.8, 90_000)
    result = {
        "targetRpm": target, "origin": "node staged target acceptUs",
        "holdMs": float(end / 1000), "sustained90msAt0p8RpmStartMs": start,
        "first90PctMs": first_ms(t, forward >= abs(target) * .9),
        "firstTargetMs": first_ms(t, forward >= abs(target)),
        "peak2sSignedRpm": float(rpm[i]), "peak2sMs": float(t[i] / 1000),
        "gmrPeak2sEquivalentSignedRpm": float(motor[keep][j]),
        "gmrPeak2sMs": float(t[j] / 1000),
        "minimumDirectionalRpmAfterSustainedStart": (
            float(min(forward[t >= start * 1000])) if start is not None else None),
        "tail2s": stats, **mt.settling(t, rpm, target, 0),
    }
    if trial.get("startSendHostMs") is not None:
        sent = trial["startSendHostMs"]
        result["hostTargetSendToStartSendMs"] = sent - trial["targets"][0]["sendHostMs"]
        result["hostStartSendToAckMs"] = trial["startAckHostMs"] - sent
        if start is not None:
            result["hostStartSendToSustainedFirstReceiptMs"] = float(
                host[keep][np.argmin(abs(t - start * 1000))] - sent)
    return result


def platform(time, native, raw, speeds, start, end, target, previous):
    p = mt.collect_platform(time, native, {"RAW": raw}, speeds, start, end, target)
    pos = p["positionOrdersDeg"]["RAW"]
    check = p["methodChecks"]
    mean_hz = p["meanTailSampleHz"]
    metrics = p["speedMetrics"]["MT_CAN"]
    order_hz = abs(metrics["meanRpm"]) * 8 / 60
    # These are sampling checks. They do not establish an analog anti-alias filter.
    if mean_hz <= 2 * order_hz or p["maxTailGapUs"] * order_hz >= 500_000:
        raise ValueError("Inadequate sampling for the eighth order")
    result = {
        "targetRpm": target, "durationUs": p["durationUs"],
        "samples": p["tailSamples"], "meanSampleHz": mean_hz,
        "maxSampleGapUs": p["maxTailGapUs"], "nominalNyquistHz": mean_hz / 2,
        "order8Hz": order_hz, "samplesPerCycle": mean_hz / order_hz,
        **metrics, "position8Deg": pos["order"]["8"]["amplitude"],
        "turnPhaseConcentration8": pos["order"]["8"]["turnPhaseConcentration"],
        "fullTurns": pos["fullTurnCount"],
        "affineClock8Deg": check["affineClockEighthDeg"]["amplitude"],
        "evenOdd8Deg": [row["amplitude"] for row in check["alternateSampleEighthDeg"]],
        "speed8Rpm": {name: series["order"]["8"]["amplitude"]
                      for name, series in p["speedOrdersRpm"].items()},
    }
    if previous:
        keep = (time >= start) & (time < end)
        t = time[keep] - start
        rpm = speeds["MT_CAN"][keep] * np.sign(target)
        up = abs(target) > abs(previous)
        threshold = .1 * abs(previous) + .9 * abs(target)
        result["t90Ms"] = first_ms(t, rpm >= threshold if up else rpm <= threshold)
        result["overshootRpm" if up else "undershootRpm"] = float(
            max(rpm) - abs(target) if up else abs(target) - min(rpm))
    return result


def analyze(folder):
    trial = mt.read_json(folder / "trial.json")
    before = mt.read_json(folder / "before.json")
    params = before["parameters"]
    if params != mt.read_json(folder / "after.json")["parameters"]:
        raise ValueError(f"{folder}: parameters changed during motion")
    records = list(mt.read_lines(folder / "feedback.jsonl"))
    rows = [r for r in records if r.get("type") == "feedback"]
    footer = records[-1]
    if (trial["status"] != "complete" or trial["node"] != 1 or not rows
            or footer["type"] != "summary" or footer["firmwareDropped"]
            or footer["firmwareFrames"] != len(rows) or trial.get("wheelCaptureDropped", 0)
            or trial.get("wheelSamples", len(rows)) != len(rows)
            or any(r["node"] != 1 or not r["positionValid"] for r in rows)
            or len({r["positionZeroRevision"] for r in rows}) != 1):
        raise ValueError(f"{folder}: incomplete record or invalid feedback")
    mt.packet_audit(folder, rows)
    events = trial["timing"]
    targets = [r["revPerMin"] for r in trial["targets"]]
    if ([e["sequence"] for e in events] != [r["sequence"] for r in trial["targets"]] + [0]
            or [e["kind"] for e in events] != [1] * len(targets) + [2]):
        raise ValueError(f"{folder}: unexpected target or stop events")
    origin = events[0]["acceptUs"]
    bounds = mt.ticks([e["acceptUs"] for e in events], origin)
    time = mt.ticks([r["sampleUs"] for r in rows], origin)
    mt.times_ok(time)
    mt.times_ok(bounds)
    if time[0] > 0 or time[-1] < bounds[-1] or max(np.diff(time)) > 35_000:
        raise ValueError(f"{folder}: insufficient CAN coverage")
    ratio = params["0x0204"] / 100000
    sign, zero = params["0x0804"], params["0x0705"]
    if sign not in (-1, 1) or not 0 <= zero < mt.CPR or ratio <= 0:
        raise ValueError(f"{folder}: invalid encoder settings")
    counts = np.array([r["positionCount"] for r in rows], dtype=np.int64)
    raw = counts / mt.CPR
    native = (zero + sign * counts) / mt.CPR
    output = np.array([r["outputMilliRpm"] for r in rows]) / 1000
    motor = np.array([r["motorMilliRpm"] for r in rows]) / (1000 * ratio)
    host = np.array([r["hostUtcMs"] for r in rows])
    result = {
        "trial": folder.name, "firmware": trial.get("firmware"), "feedbackFrames": len(rows),
        "maxGapUs": int(max(np.diff(time))), "referenceUs": origin, "gearRatio": ratio,
        "zeroCount": zero, "wheelSign": sign, "angleTable": params.get("0x0402"),
        "inputSha256": {name: mt.sha256(folder / name) for name in
                        ("trial.json", "before.json", "after.json", "feedback.jsonl", "uart.jsonl")},
        "startup": startup(time, output, motor, targets[0], bounds[1], trial, host),
    }
    magnitudes = [int(np.sign(targets[0])) * x for x in targets]
    if magnitudes == [60, 100, 60]:
        if params.get("0x0402", 0) or np.any(np.diff(bounds) < [12_000_000, 13_000_000, 13_000_000]):
            raise ValueError(f"{folder}: conditions differ from the archived RAW comparison")
        speeds = {"MT_CAN": output, "GMR_CAN": motor, "RAW50": mt.speed_window(time, raw)}
        result["platforms"] = {
            name: platform(time, native, raw, speeds, bounds[i], bounds[i+1], targets[i],
                           targets[i-1] if i else 0)
            for i, name in enumerate(("initial", "upper", "return"))
        }
    elif magnitudes not in ([10], [10, 20, 10]) or bounds[1] < 5_000_000:
        raise ValueError(f"{folder}: unexpected profile or incomplete startup hold")
    return result


def agrees(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return np.isclose(a, b, rtol=1e-9, atol=1e-10)
    return a == b


def archive():
    root = RECORDS / "mt-chip-calibration/after"
    results = []
    for reference in mt.read_json(root / "summary.json")["trials"]:
        record = analyze(root / reference["trial"])
        for name, calc in record["platforms"].items():
            prior = reference["platforms"][name]
            expected = {**prior["speedMetrics"]["MT_CAN"],
                        "position8Deg": prior["positionOrdersDeg"]["RAW"]["order"]["8"]["amplitude"]}
            for key, value in expected.items():
                if not agrees(value, calc[key]):
                    raise ValueError(f"{record['trial']}/{name}: {key} differs from archive")
            for key, value in calc["speed8Rpm"].items():
                if not agrees(value, prior["speedOrdersRpm"][key]["order"]["8"]["amplitude"]):
                    raise ValueError(f"{record['trial']}/{name}: {key} differs from archive")
        results.append(record)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", action="store_true", help="Recompute and check 2.0.22 RAW records")
    parser.add_argument("folders", nargs="*", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.archive and not args.folders:
        parser.error("Select --archive or supply capture folders")
    report = {}
    if args.archive:
        report["matched222"] = archive()
    if args.folders:
        report["captures"] = [analyze(folder) for folder in args.folders]
    data = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
    if args.output:
        args.output.write_text(data + "\n", encoding="utf-8")
    else:
        print(data)
