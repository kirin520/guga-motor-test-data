"""Group validated Guga right-wheel A/B trials without opening a CAN or serial port."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics


SCHEMA = "guga.motor_node.mt_correction_ab.comparison.v1"
VALIDATION_SCHEMA = "guga.motor_node.mt_correction_ab.summary.v1"
ANGLE_COUNTS = 32_768
DIRECTIONS = ((1, "正向"), (-1, "反向"))
CONDITIONS = (("A", "ON"), ("B", "OFF"))
PLATFORMS = (("startup", "0→10"), ("up", "10→20"), ("down", "20→10"))
METRICS = (
    "extremeMagnitudeRpm", "gmrEquivalentExtremeMagnitudeRpm",
    "mtPositionDifferenceExtremeMagnitudeRpm", "beyondTargetRpm", "timeTo90PctMs",
    "settleOneRpmFor500Ms", "trackingIAERpmSecond", "steadyMeanMagnitudeRpm",
    "steadyBiasMagnitudeRpm", "steadyStdRpm", "referenceOffsetMinRpm", "referenceOffsetMaxRpm",
    "mtCorrectionMinRpm", "mtCorrectionMaxRpm", "maxAppliedPwmPermille",
    "steadyAppliedPwmRmsPermille", "piSaturatedSampleFraction",
)
STARTUP_METRICS = (
    "sustainedFromStagedTargetMs", "sustainedFromExactFirstPwmMs",
    "sustainedFromFirstPwmSample100msMs",
    "exactFirstPwmFromStagedTargetMs", "firstPwmSample100msFromStagedTargetMs",
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_states(path):
    with path.open(encoding="utf-8-sig") as stream:
        return [row for line in stream if line.strip()
                if (row := json.loads(line)).get("type") == "state"]


def stats(values):
    valid = [value for value in values if value is not None and math.isfinite(value)]
    if not valid:
        return {"n": 0, "median": None, "min": None, "max": None}
    return {"n": len(valid), "median": statistics.median(valid), "min": min(valid), "max": max(valid)}


def index(results):
    indexed = {}
    for item in results:
        key = item["id"]
        if key in indexed:
            raise ValueError(f"Repeated trial {key} in input")
        indexed[key] = item
    return indexed


def offset_us(stamp, origin):
    return (stamp - origin + (1 << 31)) % (1 << 32) - (1 << 31)


def wrap_counts(delta, counts):
    return (delta + counts // 2) % counts - counts // 2


def start_alignment(attempt, record):
    parameters = read_json(attempt / "before.json")["parameters"]
    log = attempt / "start-alignment.json"
    data = read_json(log) if log.is_file() else {}
    initial = record.get("initialMtCount")
    sign, zero = parameters.get("0x0804"), parameters.get("0x0705")
    if sign not in (-1, 1) or zero is None or not 0 <= zero < ANGLE_COUNTS:
        expected_raw = None
    else:
        expected_raw = (zero + sign * initial) % ANGLE_COUNTS if initial is not None else None
    raw = data.get("initialMtRawCount", expected_raw)
    target = data.get("targetMtRawCount")
    if raw is not None and (not 0 <= raw < ANGLE_COUNTS or expected_raw is not None and raw != expected_raw):
        raise ValueError(f"{record['id']} initial raw MT count disagrees with the calibration snapshot")
    if target is not None and not 0 <= target < ANGLE_COUNTS:
        raise ValueError(f"{record['id']} target raw MT count is out of range")
    if data.get("outputSign", sign) != sign or data.get("softwareMtZeroRawCount", zero) != zero:
        raise ValueError(f"{record['id']} alignment cites a different MT sign or software zero")
    counts_per_rev = parameters.get("0x0201")
    gmr_phase = data.get("gmrPreDrivePhaseCount")
    if gmr_phase is not None and (not counts_per_rev or not 0 <= gmr_phase < counts_per_rev):
        raise ValueError(f"{record['id']} incremental GMR phase is out of range")
    return {"recordedPair": data.get("pair"), "targetMtRawCount": target, "initialMtCount": initial,
            "initialMtRawCount": raw, "initialMtRawAngleDeg": raw * 360 / ANGLE_COUNTS if raw is not None else None,
            "startResidualDeg": (wrap_counts(raw - target, ANGLE_COUNTS) * 360 / ANGLE_COUNTS
                                 if raw is not None and target is not None else None),
            "outputSign": sign, "softwareMtZeroRawCount": zero,
            "gmrPreDrivePhaseCount": gmr_phase, "gmrCountsPerRev": counts_per_rev}


def startup_measurements(record, result, trace, states):
    times = [entry["acceptUs"] for entry in record["timing"] if entry["kind"] == 1 and entry["sequence"] == 1]
    if len(times) != 1:
        raise ValueError(f"{record['id']} lacks a unique staged target timestamp")
    origin = times[0]
    direction = record["direction"]
    first_sample = next((row for row in states if direction * row["appliedPwmPermille"] > 0), None)
    sampled_ms = None if first_sample is None else offset_us(first_sample["controlUs"], origin) / 1_000
    exact_ms = None
    if record["trace_event"] == "start":
        for i, row in enumerate(trace["samples"]):
            if direction * row["applied_permille"] <= 0:
                continue
            update_ms = offset_us(row["pwm_update_us"], origin) / 1_000
            if i > 0 and trace["samples"][i - 1]["applied_permille"] == 0 and update_ms >= 0:
                exact_ms = update_ms
            break
    sustained = result["sustainedMotionMs"]
    return {
        "sustainedFromStagedTargetMs": sustained,
        "exactFirstPwmFromStagedTargetMs": exact_ms,
        "sustainedFromExactFirstPwmMs": sustained - exact_ms if sustained is not None and exact_ms is not None else None,
        "firstPwmSample100msFromStagedTargetMs": sampled_ms,
        "sustainedFromFirstPwmSample100msMs": sustained - sampled_ms if sustained is not None and sampled_ms is not None else None,
    }


def trial_platforms(result):
    platforms = {}
    for position, ((label, _), item) in enumerate(zip(PLATFORMS, result["platforms"], strict=True)):
        target = item["targetRpm"]
        if abs(target) != (10, 20, 10)[position]:
            raise ValueError(f"{result['id']} has an unexpected target on {label}")
        mean = abs(item["steadyMeanRpm"])
        metrics = {name: item.get(name) for name in METRICS}
        metrics.update(steadyMeanMagnitudeRpm=mean, steadyBiasMagnitudeRpm=mean - abs(target))
        for output, input_key in (("referenceOffset", "referenceOffsetRpmRange"),
                                  ("mtCorrection", "mtCorrectionRpmRange")):
            metrics[f"{output}MinRpm"], metrics[f"{output}MaxRpm"] = item[input_key]
        platforms[label] = {"targetRpm": target, "durationUs": item["durationUs"], **metrics}
    return platforms


def points(validated, planned, attempts, phase):
    results = []
    for trial in planned:
        trial_id = trial["id"]
        if (phase != "all" and trial["phase"] != phase) or trial_id not in validated:
            continue
        result = validated[trial_id]
        cases = [item for item in attempts.get(trial_id, []) if item[3]["status"] == "complete"]
        if len(cases) != 1:
            raise ValueError(f"{trial_id} must have exactly one complete on-disk attempt")
        role, root, attempt, record = cases[0]
        trace = read_json(attempt / "trace.json")
        states = read_states(attempt / "control-state.jsonl")
        for key in ("condition", "direction", "phase"):
            if record[key] != trial[key] or result[key] != trial[key]:
                raise ValueError(f"{trial_id} disagrees with the plan on {key}")
        if (record["wheelSamples"], len(states), len(trace["samples"])) != (
                result["wheelSamples"], result["stateSamples"], result["traceSamples"]):
            raise ValueError(f"{trial_id} raw capture counts differ from validation")
        results.append({
            "id": trial_id, "attemptSource": role, "attemptPath": attempt.relative_to(root).as_posix(),
            "condition": trial["condition"],
            "direction": trial["direction"], "phase": trial["phase"], "traceEvent": trial["trace_event"],
            "alignment": start_alignment(attempt, record),
            "node": record.get("node"), "firmware": record.get("firmware"), "firmwareCommit": record.get("commit"),
            "busVoltageV": record.get("busVoltageV"), "motorTemperatureC": record.get("motorTemperatureC"),
            "wheelSamples": result["wheelSamples"], "stateSamples": result["stateSamples"],
            "traceSamples": result["traceSamples"], "controlPeriodUs": result["controlPeriodUs"],
            "startup": startup_measurements(record, result, trace, states), "platforms": trial_platforms(result),
        })
    return results


def grouped(selected):
    groups = []
    for direction, name in DIRECTIONS:
        for condition, state in CONDITIONS:
            samples = [row for row in selected if row["direction"] == direction and row["condition"] == condition]
            groups.append({
                "direction": direction, "directionLabel": name, "condition": condition, "mtCorrection": state,
                "n": len(samples), "trialIds": [row["id"] for row in samples],
                "startup": {key: stats(row["startup"][key] for row in samples) for key in STARTUP_METRICS},
                "platforms": {label: {key: stats(row["platforms"][label][key] for row in samples) for key in METRICS}
                              for label, _ in PLATFORMS},
            })
    return groups


def median_effect(before, after, percent=False):
    a, b = before["median"], after["median"]
    delta = b - a if a is not None and b is not None else None
    result = {"nA": before["n"], "nB": after["n"], "onMedian": a, "offMedian": b, "offMinusOn": delta}
    if percent:
        result["reductionPct"] = 100 * (a - b) / a if delta is not None and a > 0 else None
    return result


def effects(groups):
    table = []
    reduction = {"beyondTargetRpm", "trackingIAERpmSecond", "timeTo90PctMs", "settleOneRpmFor500Ms"}
    for a, b in zip(groups[::2], groups[1::2], strict=True):
        table.append({
            "direction": a["direction"],
            "startup": {key: median_effect(a["startup"][key], b["startup"][key]) for key in STARTUP_METRICS},
            "platforms": {label: {
                key: median_effect(a["platforms"][label][key], b["platforms"][label][key], key in reduction)
                for key in METRICS} for label, _ in PLATFORMS},
        })
    return table


def angle_blocks(planned, selected, phase):
    accepted = index(selected)
    blocks = []
    for direction, _ in DIRECTIONS:
        same_direction = [row for row in planned if row["direction"] == direction]
        for offset in range(0, len(same_direction), 2):
            pair = same_direction[offset:offset + 2]
            if phase != "all" and not any(row["phase"] == phase for row in pair):
                continue
            if len(pair) != 2 or {row["condition"] for row in pair} != {"A", "B"}:
                raise ValueError("Cannot form an A/B block from consecutive same-direction planned entries")
            a, b = (accepted.get(row["id"]) for row in sorted(pair, key=lambda row: row["condition"]))
            after_a = a["alignment"] if a else {}
            after_b = b["alignment"] if b else {}
            signed = None
            time_delta = None
            gmr_delta = None
            count_a, count_b = after_a.get("initialMtRawCount"), after_b.get("initialMtRawCount")
            if count_a is not None and count_b is not None:
                signed = wrap_counts(count_b - count_a, ANGLE_COUNTS) * 360 / ANGLE_COUNTS
            if a is not None and b is not None:
                gmr_a, gmr_b = after_a.get("gmrPreDrivePhaseCount"), after_b.get("gmrPreDrivePhaseCount")
                gmr_counts = after_a.get("gmrCountsPerRev")
                if (gmr_a is not None and gmr_b is not None and gmr_counts == after_b.get("gmrCountsPerRev")
                        and after_a.get("softwareMtZeroRawCount") == after_b.get("softwareMtZeroRawCount")):
                    gmr_delta = wrap_counts(gmr_b - gmr_a, gmr_counts)
                duration_a = a["startup"]["sustainedFromStagedTargetMs"]
                duration_b = b["startup"]["sustainedFromStagedTargetMs"]
                if duration_a is not None and duration_b is not None:
                    time_delta = duration_b - duration_a
            blocks.append({
                "direction": direction, "block": offset // 2 + 1,
                "plannedOrder": [row["id"] for row in pair], "plannedModes": [row["condition"] for row in pair],
                "traceEvents": [row["trace_event"] for row in pair],
                "trialA": a["id"] if a else None, "trialB": b["id"] if b else None,
                "recordedPairA": after_a.get("recordedPair"), "recordedPairB": after_b.get("recordedPair"),
                "targetRawCountA": after_a.get("targetMtRawCount"), "targetRawCountB": after_b.get("targetMtRawCount"),
                "startResidualDegA": after_a.get("startResidualDeg"), "startResidualDegB": after_b.get("startResidualDeg"),
                "angleAdeg": after_a.get("initialMtRawAngleDeg"), "angleBdeg": after_b.get("initialMtRawAngleDeg"),
                "offMinusOnAngleDegWrapped": signed, "absoluteAngleSeparationDeg": abs(signed) if signed is not None else None,
                "gmrPreDrivePhaseCountA": after_a.get("gmrPreDrivePhaseCount"),
                "gmrPreDrivePhaseCountB": after_b.get("gmrPreDrivePhaseCount"),
                "offMinusOnIncrementalGmrPhaseCountsWrapped": gmr_delta,
                "offMinusOnStartupStagedTargetMs": time_delta,
            })
    return blocks


def formatted(value):
    return "—" if value is None else f"{round(value, 3) or 0:.3f}"


def statistical_cell(row):
    if not row["n"]:
        return "—"
    if row["n"] == 1:
        return f"{formatted(row['median'])} (1)"
    return f"{formatted(row['median'])} [{formatted(row['min'])}, {formatted(row['max'])}] ({row['n']})"


def markdown(data):
    lines = [
        "# MT 慢修正 ON/OFF 试次汇总", "",
        f"本表纳入 {len(data['trials'])} 条通过校验的试次，分析阶段为 {data['phase']}。"
        "结果按方向和配置分别统计。括号内为实际样本数，方括号内为最小值和最大值。", "",
        "初始 MT 角度统一使用编码器的单圈原始坐标。配对使用同方向的相邻计划组次，"
        "角差折返至 ±180°。GMR 相位为驱动前的增量计数余数，绝对转子相位需要另外测量。", "",
        "首次 PWM 的精确时刻来自起动短记录，仅在观察到由零到非零时采用。"
        "100 ms 连续记录给出首次观察到非零 PWM 的时刻，可能晚于实际接通。"
        "两种算法分别统计。起动段参考偏移的最小值可能包含驱动前的零参考。", "",
        "| 方向 | 配置 | n | 目标到持续起转 ms | 首次 PWM 到持续起转 ms | 首次观察到 PWM 到持续起转 ms |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for group in data["groups"]:
        start = group["startup"]
        cells = [group["directionLabel"], group["mtCorrection"], str(group["n"])]
        cells += [statistical_cell(start[key]) for key in STARTUP_METRICS[:3]]
        lines.append("| " + " | ".join(cells) + " |")
    for label, title in PLATFORMS:
        lines += ["", f"## {title} rpm", "",
                  "| 方向 | 配置 | MT 峰值或谷值 rpm | T90 ms | 整定 ms | IAE rpm·s | 参考偏移范围 rpm |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
        for group in data["groups"]:
            row = group["platforms"][label]
            keys = ("extremeMagnitudeRpm", "timeTo90PctMs", "settleOneRpmFor500Ms", "trackingIAERpmSecond")
            values = [statistical_cell(row[key]) for key in keys]
            span = f"[{formatted(row['referenceOffsetMinRpm']['min'])}, {formatted(row['referenceOffsetMaxRpm']['max'])}]"
            cells = [group["directionLabel"], group["mtCorrection"], *values, span]
            lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## 同方向组次的起动位置差", "",
              "| 方向 | 计划顺序 | A 原始角度 ° | B 原始角度 ° | 最短角差 ° | GMR 增量相位差计数 | B−A 目标到持续起转 ms |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for block in data["onOffBlocks"]:
        cells = [dict(DIRECTIONS)[block["direction"]], "、".join(block["plannedOrder"])]
        cells += [formatted(block[key]) for key in ("angleAdeg", "angleBdeg", "absoluteAngleSeparationDeg",
                                                   "offMinusOnIncrementalGmrPhaseCountsWrapped",
                                                   "offMinusOnStartupStagedTargetMs")]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "各试次的轮速校核、稳态偏差、PWM、参考偏移及原始记录目录见 [comparison.json](comparison.json)。", ""]
    return "\n".join(lines)


def file_reference(path):
    return {"filename": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def load_validation(path, expected):
    value = read_json(path)
    if value.get("schema") != VALIDATION_SCHEMA:
        raise ValueError("Input must be an A/B validator summary")
    complete = index(value["complete"])
    outstanding = index(value["outstanding"])
    if set(complete) & set(outstanding) or not set(complete) | set(outstanding) <= set(expected):
        raise ValueError("Validation output contains unexpected or overlapping plan IDs")
    return complete, outstanding


def collect_attempts(roots, expected, split):
    attempts = {}
    for role, root in roots.items():
        files = list(root.glob("trial-*/trial.json")) + list(root.glob("incomplete-attempts/trial-*/trial.json"))
        for metadata in sorted(files):
            record = read_json(metadata)
            trial_id = record["id"]
            if trial_id not in expected:
                raise ValueError(f"Unexpected trial {trial_id} in {role}")
            if split and (expected[trial_id]["phase"] == "pilot") != (role == "pilots"):
                continue
            attempts.setdefault(trial_id, []).append((role, root, metadata.parent, record))
    return attempts


def summarize(root, validation, phase, pilots=None, pilot_validation=None):
    plan_path = root / "plan.json"
    planned = read_json(plan_path)["trials"]
    expected = index(planned)
    confirmed, outstanding = load_validation(validation, expected)
    roots = {"trials": root}
    inputs = {"plan": file_reference(plan_path), "validation": file_reference(validation)}
    if pilot_validation is not None and pilots is None:
        raise ValueError("--pilot-validated requires --pilots")
    if pilots is not None:
        roots["pilots"] = pilots
        pilot_plan = pilots / "plan.json"
        if read_json(pilot_plan)["trials"] != planned:
            raise ValueError("The pilot archive and main archive have different trial plans")
        inputs["pilotPlan"] = file_reference(pilot_plan)
        default_pilot_validation = pilots / "after-pilot-trial-004.json"
        if pilot_validation is None and default_pilot_validation.is_file():
            pilot_validation = default_pilot_validation
        if pilot_validation is not None:
            inputs["pilotValidation"] = file_reference(pilot_validation)
            pilot_complete, pilot_outstanding = load_validation(pilot_validation, expected)
            for key, item in pilot_outstanding.items():
                if expected[key]["phase"] == "pilot" and key not in confirmed:
                    outstanding.setdefault(key, item)
            for key, item in pilot_complete.items():
                if expected[key]["phase"] != "pilot":
                    raise ValueError("A completed item in the pilot validation is not a planned pilot")
                if key in confirmed:
                    counts = ("condition", "direction", "wheelSamples", "stateSamples", "traceSamples")
                    if any(confirmed[key][field] != item[field] for field in counts):
                        raise ValueError(f"The two validation manifests disagree on {key}")
                confirmed[key] = item
                outstanding.pop(key, None)
    if set(confirmed) | set(outstanding) != set(expected):
        raise ValueError("Validation output does not cover the same plan")
    attempts = collect_attempts(roots, expected, pilots is not None)
    selected = points(confirmed, planned, attempts, phase)
    used = {(row["attemptSource"], row["attemptPath"]) for row in selected}
    excluded = [
        {"id": trial_id, "attemptSource": role, "attemptPath": folder.relative_to(source).as_posix(),
         "status": record["status"],
         "reason": ("outside selected phase" if trial_id in confirmed and record["status"] == "complete"
                    else "not a completed validated attempt"),
         "errorFields": sorted(key for key in record if key.endswith("Error"))}
        for trial_id, cases in attempts.items() for role, source, folder, record in cases
        if (role, folder.relative_to(source).as_posix()) not in used
    ]
    groups = grouped(selected)
    blocks = angle_blocks(planned, selected, phase)
    return {
        "schema": SCHEMA, "phase": phase, "inputs": inputs,
        "methods": {
            "pairing": "Consecutive A/B members of the same-direction plan, never matched by angle or outcome.",
            "angle": "Raw absolute MT encoder count from the alignment log, or software zero plus signed initial position "
                     "modulo 32768. A/B separation is the shortest wrapped difference in that common raw coordinate.",
            "gmrPhase": "Optional pre-drive incremental GMR count modulo motor counts per turn, subject to the stored counter origin. "
                        "The pair delta is available for equal GMR calibration and logged software MT zero; it is not absolute rotor angle.",
            "statistics": "Median/min/max across individual trials, not telemetry samples. Null metrics are excluded only from "
                          "that metric's n. Differences are descriptive and make no angle or voltage adjustment.",
            "startupPwm": "Exact timing requires a start trace showing zero followed by nonzero PWM. "
                          "First nonzero 100 ms state is a separate observed sample; its offset can make the measured delay shorter.",
            "steadyBias": "Final MT speed magnitude minus absolute target. RMS is applied PWM over the last second.",
            "settling": "First entry into a run of at least 0.5 seconds of speed within ±1 rpm of target.",
            "referenceOffset": "Internal speed reference minus requested speed magnitude. The startup minimum can include zero-reference rows.",
        },
        "trials": selected, "groups": groups, "effects": effects(groups), "onOffBlocks": blocks,
        "angleSeparationByDirectionDeg": {str(direction): stats(
            block["absoluteAngleSeparationDeg"] for block in blocks if block["direction"] == direction)
            for direction, _ in DIRECTIONS},
        "excludedAttempts": excluded, "outstanding": [{"id": trial_id,
            "attemptCount": len(attempts.get(trial_id, []))} for trial_id in outstanding],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=Path, required=True, help="Trial directory with plan.json and trial folders")
    parser.add_argument("--validated", type=Path, required=True, help="Existing output from the experiment validator")
    parser.add_argument("--pilots", type=Path, help="Separate published directory for pilot trial files")
    parser.add_argument("--pilot-validated", type=Path, help="Separate pilot validator summary, if needed")
    parser.add_argument("--output", type=Path, required=True, help="New directory for the comparison")
    parser.add_argument("--phase", choices=("all", "pilot", "comparison"), default="all")
    args = parser.parse_args()
    try:
        data = summarize(args.trials, args.validated, args.phase, args.pilots, args.pilot_validated)
        args.output.mkdir(parents=True)
        with (args.output / "comparison.json").open("x", encoding="utf-8", newline="\n") as out:
            json.dump(data, out, indent=2, ensure_ascii=False, allow_nan=False)
            out.write("\n")
        with (args.output / "comparison.md").open("x", encoding="utf-8", newline="\n") as out:
            out.write(markdown(data))
        print(f"{args.output}: {len(data['trials'])} validated trials, {len(data['excludedAttempts'])} other attempts")
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
