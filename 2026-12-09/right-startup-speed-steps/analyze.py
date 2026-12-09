import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parent
snapshot = json.loads((ROOT / "right-before.json").read_text(encoding="utf-8-sig"))
parameters = snapshot["parameters"]
RATIO = parameters["0x0204"] / 100000
WRAP = 1 << 32


def difference_us(value, reference):
    return ((value - reference + WRAP // 2) % WRAP) - WRAP // 2


def round_values(values):
    return {key: round(value, 4) if isinstance(value, float) else value for key, value in values.items()}


def load_log(path):
    with path.open(encoding="utf-8") as stream:
        return [row for line in stream if (row := json.loads(line))["type"] == "feedback"]


def sustained(rows, predicate, ms):
    began = None
    previous = None
    for row in rows:
        t = row["ms"]
        if previous is not None and t - previous > 25:
            began = None
        previous = t
        if not predicate(row):
            began = None
        elif began is None:
            began = t
        elif t - began >= ms:
            return began
    return None


def sample_series(raw, direction, origin):
    output = []
    mark = 0
    for i, row in enumerate(raw):
        t = difference_us(row["sampleUs"], origin) / 1000
        while mark + 1 < i and difference_us(row["sampleUs"], raw[mark]["sampleUs"]) > 35000:
            mark += 1
        prior = raw[mark]
        span = difference_us(row["sampleUs"], prior["sampleUs"])
        slope = None
        if span >= 20000:
            count = row["positionCount"] - prior["positionCount"]
            slope = direction * count * 60_000_000 / (32768 * span)
        output.append({"ms": t, "mt": direction * row["outputMilliRpm"] / 1000,
                       "gmr": direction * row["motorMilliRpm"] / (1000 * RATIO),
                       "diff": slope, "count": direction * row["positionCount"]})
    return output


def steady(rows, target, end):
    tail = [row for row in rows if end - 1000 <= row["ms"] < end - 20]
    result = {"steadySamples": len(tail)}
    if len(tail) >= 75:
        for channel in ("mt", "gmr", "diff"):
            values = [r[channel] for r in tail if r[channel] is not None]
            if values:
                result[channel + "MeanRpm"] = statistics.mean(values)
                result[channel + "StdRpm"] = statistics.pstdev(values)
                result[channel + "BiasRpm"] = statistics.mean(values) - target
                result[channel + "MinRpm"] = min(values)
                result[channel + "MaxRpm"] = max(values)
    settle = None
    rows = [row for row in rows if 0 <= row["ms"] < end - 20]
    for row in reversed(rows):
        if abs(row["mt"] - target) > target * 0.10:
            break
        settle = row["ms"]
    result["settleRemain10PctMs"] = settle if settle is not None and end - settle >= 520 else None
    return result


def signed16(word):
    return (word & 0x7fff) - (word & 0x8000)


def trace_metrics(trace, t0, direction):
    if not trace:
        return {}
    selected = []
    for row in trace:
        selected.append({
            "ms": difference_us(row["controlUs"] % WRAP, t0) / 1000,
            "pwmMs": difference_us(row["pwmUpdateUs"] % WRAP, t0) / 1000 if row["pwmUpdateUs"] else None,
            "pwmPermille": signed16(row["requestedApplied"] >> 16) * direction,
            "requestPermille": signed16(row["requestedApplied"]) * direction,
            "auxActive": (row["controller"] & 0xff) == 5,
            "bridgeMode": (row["flags"] >> 8) & 0xf,
            "fault": (row["flags"] >> 24) & 0xff,
            "refWheelRpm": row["referenceMilliCps"] * 60 / (52 * 1000 * RATIO),
            "integralPermille": row["piIntegralQ16"] / 65536,
            "innerPiOutputPermille": signed16(row["piDob"]),
            "gmrWindowUs": row["gmrWindowsUs"] & 0xffff,
        })
    applied = next((row for row in selected if row["pwmPermille"] > 0), None)
    changes = [[a["bridgeMode"], b["bridgeMode"], round(b["ms"], 3)]
               for a, b in zip(selected, selected[1:]) if a["bridgeMode"] != b["bridgeMode"]]
    i_release = next((b["ms"] for a, b in zip(selected, selected[1:])
                      if a["integralPermille"] == 0 and b["integralPermille"] > 0), None)
    return round_values({
        "traceStartMs": selected[0]["ms"], "traceEndMs": selected[-1]["ms"],
        "traceAuxActiveRows": sum(row["auxActive"] for row in selected), "pwmModeChanges": changes,
        "traceFirstNonzeroPwmMs": applied["pwmMs"] if applied else None,
        "traceFirstNonzeroPwmPermille": applied["pwmPermille"] if applied else None,
        "firstNonzeroIntegralTransitionMs": i_release,
        "traceIntegralStartPermille": selected[0]["integralPermille"],
        "traceIntegralEndPermille": selected[-1]["integralPermille"],
        "traceMaxAbsPwmPermille": max(abs(row["pwmPermille"]) for row in selected),
        "tracePwmMinPermille": min(row["pwmPermille"] for row in selected),
        "tracePwmMaxPermille": max(row["pwmPermille"] for row in selected),
        "traceFirstRefWheelRpm": selected[0]["refWheelRpm"],
        "traceFinalRefWheelRpm": selected[-1]["refWheelRpm"],
        "traceGmrWindowMinUs": min(row["gmrWindowUs"] for row in selected),
        "traceGmrWindowMaxUs": max(row["gmrWindowUs"] for row in selected),
    })


def startup(raw, data, targets, stop, trace):
    start = targets[1]["acceptUs"]
    end = difference_us(stop["acceptUs"], start) / 1000
    rows = sample_series(raw, data["direction"], start)
    plateau = [row for row in rows if 0 <= row["ms"] < end]
    result = {"holdMs": end, "targetAcceptedUs": start}
    for channel in ("mt", "gmr", "diff"):
        valid = [r for r in plateau if r[channel] is not None]
        if not valid:
            continue
        peak = max(valid, key=lambda row: row[channel])
        result[channel + "PeakRpm"] = peak[channel]
        result[channel + "PeakMs"] = peak["ms"]
        result[channel + "MotionMs"] = sustained(valid, lambda r: r[channel] >= 0.8, 20)
        result[channel + "ContinuousMotionMs"] = sustained(valid, lambda r: r[channel] >= 0.8, 90)
    result["timeTo90PctTargetMs"] = sustained(plateau, lambda row: row["mt"] >= 9, 20)
    first_last = [row for row in rows if end <= row["ms"]]
    if first_last:
        final = first_last[-1]["count"]
        result["stopToLastObservedPositionStableMs"] = sustained(
            first_last, lambda row: abs(row["count"] - final) <= 3, 200
        )
        if result["stopToLastObservedPositionStableMs"] is not None:
            result["stopToLastObservedPositionStableMs"] -= end
    if result.get("mtContinuousMotionMs") is not None and result.get("gmrContinuousMotionMs") is not None:
        result["mtMinusGmrMotionMs"] = result["mtContinuousMotionMs"] - result["gmrContinuousMotionMs"]
    return round_values(result | steady(plateau, 10, end) | trace_metrics(trace, start, data["direction"]))


def speed_step(raw, direction, target, following, old, new, trace):
    start = target["acceptUs"]
    end = difference_us(following["acceptUs"], start) / 1000
    rows = sample_series(raw, direction, start)
    plateau = [r for r in rows if 0 <= r["ms"] < end]
    pre_step = [r["mt"] for r in rows if -550 <= r["ms"] < 0]
    response_sign = 1 if new > old else -1
    extreme = max(plateau, key=lambda r: response_sign * r["mt"])
    threshold = old + 0.9 * (new - old)
    t90 = sustained(plateau, lambda r: response_sign * (r["mt"] - threshold) >= 0, 20)
    result = {"from": old, "to": new, "holdMs": end, "targetAcceptedUs": start,
              "stepSofToPwmUs": target.get("sofToPwmUs"), "timingResult": target["result"],
              "preStepMtMeanRpm": statistics.mean(pre_step) if pre_step else None,
              "extremeMtRpm": extreme["mt"], "extremeMtMs": extreme["ms"],
              "beyondNewTargetRpm": max(0, response_sign * (extreme["mt"] - new)),
              "timeTo90PctStepMs": t90, "positiveMtFraction": sum(r["mt"] > 0 for r in plateau) / len(plateau)}
    for channel in ("gmr", "diff"):
        series = [r[channel] for r in plateau if r[channel] is not None]
        if series:
            result[channel + "ExtremeRpm"] = max(series) if response_sign == 1 else min(series)
    return round_values(result | steady(plateau, new, end) | trace_metrics(trace, start, direction))


def analyze(path, data):
    result = {key: data.get(key) for key in ("trial", "case", "direction", "traceTrigger",
                                             "interrupted", "readoutError", "nFrames", "uartDrops", "preStepStable",
                                             "preStepCriterion", "preStepPlateau")}
    records = data.get("timing", [])
    if not records:
        return result
    raw = load_log(path.parent / "feedback.jsonl")
    result["invalidFrames"] = sum(not row["positionValid"] or
                                  min(row["motorMilliRpm"], row["outputMilliRpm"]) == -(1 << 31) for row in raw)
    if result["invalidFrames"]:
        return result
    trace_path = path.parent / "trace.json"
    trace = json.loads(trace_path.read_text(encoding="utf-8")) if trace_path.exists() else []
    targets = {r["sequence"]: r for r in records if r["kind"] == 1}
    stop = next((r for r in records if r["kind"] == 2), None)
    if not targets or stop is None:
        return result
    result["stopSofToPwmUs"] = stop.get("sofToPwmUs")
    if 1 in targets:
        result["startup"] = startup(raw, data, targets, stop if 2 not in targets else targets[2],
                                    trace if data["case"] == "startup" else [])
    if all(key in targets for key in (2, 3)):
        result["steps"] = [
            speed_step(raw, data["direction"], targets[2], targets[3], 10, 20,
                       trace if data["traceTrigger"] == "up" else []),
            speed_step(raw, data["direction"], targets[3], stop, 20, 10,
                       trace if data["traceTrigger"] == "down" else []),
        ]
    return result


def summary():
    trials = [analyze(path, json.loads(path.read_text(encoding="utf-8")))
              for path in sorted(ROOT.glob("*/trial.json"))]
    info = {"node": 1, "firmware": "2.0.1-dev-pcb1.4", "commit": "ed4f8ba",
            "motorToWheelRatio": RATIO, "supplyVoltageV": None, "trials": trials}
    (ROOT / "results.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    for trial in trials:
        start = trial.get("startup", {})
        print(trial["trial"], "issue", trial["interrupted"] or trial["readoutError"],
              "MT peak", start.get("mtPeakRpm"), "MT motion", start.get("mtContinuousMotionMs"),
              "settle", start.get("settleRemain10PctMs"), "mean", start.get("mtMeanRpm"),
              "trace at", start.get("traceStartMs"), "PWM", start.get("traceFirstNonzeroPwmMs"),
              "steps", [(s["to"], s["stepSofToPwmUs"], s["extremeMtRpm"], s["timeTo90PctStepMs"])
                        for s in trial.get("steps", [])])


if __name__ == "__main__":
    summary()
