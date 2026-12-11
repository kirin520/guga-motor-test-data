"""Analyze completed right-wheel MT calibration trials offline (Python 3.10+, NumPy)."""

import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np


CPR = 32768
ORDERS = (1, 2, 7, 8, 9)
SINE = np.array([0, 200, 392, 569, 724, 851, 946, 1004, 1024, 1004, 946, 851,
                 724, 569, 392, 200, 0, -200, -392, -569, -724, -851, -946,
                 -1004, -1024, -1004, -946, -851, -724, -569, -392, -200, 0], dtype=np.int64)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_lines(path):
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def ticks(value, origin):
    return (np.asarray(value, dtype=np.int64) - int(origin) + 2**31) % 2**32 - 2**31


def divide(n, d):
    return np.sign(n) * (np.abs(n) // d)


def table_error_q16(native, coefficients):
    """Integer interpolation and signed division as used by angle_compensation.c."""
    def sine(phase):
        index, fraction = np.divmod(phase % CPR, 1024)
        return SINE[index] + divide((SINE[index + 1] - SINE[index]) * fraction, 1024)

    waves = (sine(native), sine(native + CPR // 4), sine(2 * native), sine(2 * native + CPR // 4))
    return divide(sum(c * w for c, w in zip(coefficients, waves)) * 2**21, 360000)


def times_ok(time):
    if len(time) < 2 or np.any(np.diff(time) <= 0):
        raise ValueError("Missing or non-monotonic node samples")


def speed_window(time, turns, window=50000):
    prev = np.interp(time - window, time, turns, left=np.nan)
    return (turns - prev) * 60000000 / window


def weighted_metrics(time, values, target):
    """Integrate the linear speed interpolant and its square over exactly ten seconds."""
    dt = np.diff(time)
    a, b = values[:-1], values[1:]
    mean = float(np.average((a + b) / 2, weights=dt))
    x, y = a - mean, b - mean
    sd = math.sqrt(max(0, np.average((x*x + x*y + y*y) / 3, weights=dt)))
    low, high = np.minimum(a, b), np.maximum(a, b)
    span = high - low
    inside_length = np.maximum(0, np.minimum(high, target + 1) - np.maximum(low, target - 1))
    inside = np.divide(inside_length, span, out=(abs(low - target) <= 1).astype(float), where=span > 0)
    outside = 100 * np.average(1 - inside, weights=dt)
    checks = {"mean": abs(mean - target) <= (0.1 if abs(target) == 60 else 0.2),
              "sd": sd <= (0.50 if abs(target) == 60 else 0.60), "band": bool(outside <= 5)}
    return {"meanRpm": mean, "errorRpm": mean - target, "sdRpm": sd,
            "outsidePercent": float(outside), "limitsMet": checks}


def settling(time, values, target, accept):
    """Use measured in-band samples, matching previously archived settling results."""
    start = None
    first = None
    longest = 0
    for t, v in zip(time, values):
        if abs(v - target) <= 1:
            if start is None:
                start = t
            longest = max(longest, t - start)
            if first is None and t - start >= 500000:
                first = float((start - accept) / 1000)
        else:
            start = None
    return {"first500StartMs": first, "longestMs": float(longest / 1000),
            "within2s": first is not None and first <= 2000}


def order_fit(time, native, values):
    """Jointly fit a local affine time trend and angular harmonics, weighted by time."""
    time = np.asarray(time, dtype=float)
    widths = np.diff(time) / 2
    weights = np.r_[widths, 0] + np.r_[0, widths]
    relative = (time - time.mean()) / np.ptp(time)
    basis = [np.ones_like(relative), relative]
    for order in ORDERS:
        phase = 2 * np.pi * order * (native % 1)
        basis.extend((np.cos(phase), np.sin(phase)))
    basis = np.stack(basis, axis=1)
    y = values - np.average(values, weights=weights)
    root = np.sqrt(weights / np.sum(weights))
    coeff, _, rank, _ = np.linalg.lstsq(basis * root[:, None], y * root, rcond=None)
    if rank != len(coeff):
        raise ValueError("Insufficient phase coverage for order fit")
    by_order = {}
    for order, a, b in zip(ORDERS, coeff[2::2], coeff[3::2]):
        by_order[str(order)] = {"real": float(a), "imag": -float(b), "amplitude": math.hypot(a, b),
                                "phaseDeg": math.degrees(math.atan2(-b, a))}
    residual = y - basis @ coeff
    omit8 = [i for i in range(len(coeff)) if i not in (2 + 2*ORDERS.index(8), 3 + 2*ORDERS.index(8))]
    reduced = basis[:, omit8]
    without8 = np.linalg.lstsq(reduced * root[:, None], y * root, rcond=None)[0]
    residual_power = float(np.average(residual**2, weights=weights))
    power_without8 = float(np.average((y - reduced @ without8)**2, weights=weights))
    return {"order": by_order, "residualRms": math.sqrt(residual_power),
            "order8AdditionalMeanSquare": max(0, power_without8 - residual_power)}


def spectrum(time, phase, value, with_turns=False):
    native_step = np.diff(phase)
    if not (np.all(native_step > 0) or np.all(native_step < 0)):
        raise ValueError("Non-monotonic native angular phase on the steady platform")
    global_fit = order_fit(time, phase, value)
    lo, hi = min(phase[0], phase[-1]), max(phase[0], phase[-1])
    turns = []
    for whole in range(math.ceil(lo), math.floor(hi)):
        # Use measured samples inside each complete native revolution. No duplicated endpoints.
        keep = (phase >= whole) & (phase < whole + 1)
        turns.append({"nativeTurn": whole, **order_fit(time[keep], phase[keep], value[keep])})
    if not turns:
        raise ValueError("No complete turns on a steady platform")
    for order, overall in global_fit["order"].items():
        complex_coeff = np.array([complex(row["order"][order]["real"], row["order"][order]["imag"])
                                  for row in turns])
        amplitudes = abs(complex_coeff)
        nonzero = amplitudes > 1e-12
        concentration = abs(np.mean(complex_coeff[nonzero] / amplitudes[nonzero])) if nonzero.any() else None
        overall.update({"turnCoherentAmplitude": float(abs(complex_coeff.mean())),
                        "turnPhaseConcentration": None if concentration is None else float(concentration),
                        "turnAmplitudeMin": float(min(amplitudes)), "turnAmplitudeMax": float(max(amplitudes))})
    global_fit["fullTurnCount"] = len(turns)
    if with_turns:
        global_fit["perTurn"] = [{"nativeTurn": row["nativeTurn"], "eighth": row["order"]["8"]}
                                 for row in turns]
    return global_fit


def packet_audit(folder, rows):
    packets = (bytes.fromhex(record["line"].split(",")[2]) for record in read_lines(folder / "uart.jsonl")
               if record.get("type") == "rx" and record["line"].startswith("CF,281,"))
    for i, row in enumerate(rows):
        packet = next(packets, None)
        if packet is None or packet != bytes.fromhex(row["data"]):
            raise ValueError(f"UART and feedback differ at sample {i}")
        fields = struct.unpack_from("<iiqI", packet)
        if fields != tuple(row[k] for k in ("outputMilliRpm", "motorMilliRpm", "positionCount", "sampleUs")):
            raise ValueError(f"Decoded CAN fields differ at sample {i}")
    if next(packets, None) is not None:
        raise ValueError("Unmatched UART packets")


def can_endpoints(time, native_turns, counts, error, sign, sent, selected, raw_eighth):
    """Count unique recorded CAN endpoints reproducing the firmware window and integer arithmetic."""
    current, previous = [], []
    for i in selected:
        lo = time.searchsorted(time[i] - 65000)
        hi = time.searchsorted(time[i] - 50000, side="right")
        predecessors = np.arange(lo, hi)
        elapsed = time[i] - time[predecessors]
        raw = divide((counts[i] - counts[predecessors]) * 1000000000, elapsed)
        corr = sign * divide((error[i] - error[predecessors]) * 1000000000, 65536 * elapsed)
        estimate = divide((raw - corr) * 60, CPR)
        matches = predecessors[estimate == sent[i]]
        if len(matches) == 1:
            current.append(i)
            previous.append(int(matches[0]))
    result = {"tested": len(selected), "unique": len(current)}
    if len(current) < 2:
        return result
    dt = time[current] - time[previous]
    z = complex(raw_eighth["real"], raw_eighth["imag"])
    wave = (z * np.exp(2j * np.pi * 8 * (native_turns % 1))).real
    predicted = (wave[current] - wave[previous]) / (6 * dt / 1e6)
    measured = sent[current] / 1000
    result.update({"windowMeanUs": float(np.mean(dt)), "windowMinUs": int(min(dt)), "windowMaxUs": int(max(dt)),
                   "observedSampleSdRpm": float(np.std(measured)),
                   "rawAngle8PredictedSampleSdRpm": float(np.std(predicted)),
                   "observedMinusPredictedSampleSdRpm": float(np.std(measured - predicted))})
    return result


def control_signals(folder, origin, parameters, old, new):
    items = list(read_lines(folder / "control-sync.jsonl"))
    rows = [r for r in items if r.get("type") == "state"]
    if not rows:
        raise ValueError("Empty synchronous encoder/control record")
    def field(name):
        return np.array([r[name] for r in rows], dtype=np.int64)
    time = ticks(field("sampleUs"), origin)
    times_ok(time)
    control = ticks(field("controlUs"), origin)
    times_ok(control)
    sign = parameters["0x0804"]
    ratio = parameters["0x0204"] / 100000
    # Take signed modular deltas before converting either axis to output turns.
    mt_low = field("mtCountLow")
    gmr_low = field("gmrCountLow")
    mt_delta = ticks(mt_low, mt_low[0])
    gmr_delta = ticks(gmr_low, gmr_low[0])
    native = mt_low[0] % CPR + mt_delta
    raw = mt_delta * sign / CPR
    gmr = gmr_delta * parameters["0x0803"] / (parameters["0x0201"] * ratio)
    positions = {"GMR": gmr, "RAW": raw}
    for name, coeff in (("OLD", old), ("NEW", new)):
        if coeff is not None:
            positions[name] = raw - sign * table_error_q16(native, coeff) / (65536 * CPR)
    speed = {name + "50": speed_window(time, value) for name, value in positions.items()}
    return (rows, time, control, native, positions, speed)


def analyze_control(folder, trial, origin, bounds, params, old, new, can_time, can_native):
    rows, time, control, native, pos, speeds = control_signals(folder, origin, params, old, new)
    ratio = params["0x0204"] / 100000
    target_sign = trial["direction"]
    def array(name):
        return np.array([r[name] for r in rows])
    speeds.update({"MT_REPORTED": array("mtMilliRpm") / 1000,
                   "GMR_FEEDBACK": array("gmrFeedbackMilliCps") * target_sign * 60 / (52000 * ratio)})
    phase = native / CPR
    valid = array("gmrValid").astype(bool) & array("mtValid").astype(bool) & (array("fault") == 0)
    overlap = (time >= can_time[0]) & (time <= can_time[-1])
    if not np.any(overlap):
        raise ValueError("No shared node timestamp range between CAN and synchronous data")
    can_counts = np.interp(time[overlap], can_time, can_native)
    difference = (native[overlap] - can_counts + CPR/2) % CPR - CPR/2
    result = {"rows": len(time), "invalidRows": int((~valid).sum()), "inputSha256": sha256(folder / "control-sync.jsonl"),
              "mtVsInterpolatedCanCountRms": float(np.sqrt(np.mean(difference**2))),
              "mtVsInterpolatedCanCountMaxAbs": float(np.max(abs(difference))),
              "platforms": {}}
    if "sampleSequence" in rows[0]:
        seq = array("sampleSequence").astype(np.int64)
        missed = int(np.count_nonzero(np.diff(seq) % 2**32 != 1))
        if missed:
            raise ValueError(f"{missed} breaks in the synchronous sample sequence")
        result["sequenceBreaks"] = missed
    if "mtErrorQ16" in rows[0]:
        actual = [params[f"0x070{i}"] for i in range(1, 5)]
        error = table_error_q16(native, actual) if params["0x0402"] else np.zeros_like(native)
        unwrapped = array("mtUnwrappedCount").astype(np.int64)
        if ((native - unwrapped) % CPR != 0).any() or not np.array_equal(array("mtErrorQ16"), error):
            raise ValueError("Decoded raw MT count or software angle correction disagrees")
        if not np.array_equal(array("mtCorrectedUnwrappedCountQ16"), unwrapped * 65536 - error):
            raise ValueError("Decoded corrected MT position disagrees with the software table")
        result["softwareCorrectedAngleCheckedRows"] = len(rows)
    for k, (start, end) in enumerate(zip(bounds, bounds[1:])):
        target = trial["platforms"][k]["targetRpm"]
        all_rows = (time >= start) & (time < end)
        tail = (time >= end - 10000000) & (time < end)
        t = time[tail]
        if (len(t) < 2 or t[0] > end - 10000000 + 35000 or t[-1] < end - 35000
                or max(np.diff(t)) > 35000 or time[0] > end - 10050000
                or not valid[(time >= end - 10050000) & (time < end)].all()):
            raise ValueError("Insufficient steady synchronous control coverage")
        grid = np.r_[end - 10000000, t[t > end - 10000000], end]
        full_start = (time[all_rows][0] - start <= 35000 and max(np.diff(time[all_rows])) <= 35000
                      and valid[all_rows].all())
        velocity = {}
        for name, series in speeds.items():
            s = np.interp(grid, time[time < end], series[time < end])
            # Every fixed-window estimate uses the same samples and time center for both axes.
            center = 25000 if name.endswith("50") else 0
            velocity[name] = {**weighted_metrics(grid, s, target),
                              "orders": spectrum(t, np.interp(t - center, time, phase), series[tail]),
                              "settling": settling(time[all_rows], series[all_rows], target, start)
                              if full_start and np.isfinite(series[all_rows]).all() else None}
        position = {name: spectrum(t, phase[tail], value[tail] * 360, with_turns=True)
                    for name, value in pos.items()}
        position["MT_RAW_MINUS_GMR"] = spectrum(t, phase[tail], (pos["RAW"] - pos["GMR"])[tail] * 360,
                                                with_turns=True)
        # Control outputs belong to controlUs. Refer them to measured MT phase at that time.
        ck = (control >= end - 10000000) & (control < end) & (control >= time[0]) & (control <= time[-1])
        ct = control[ck]
        cp = np.interp(ct, time, phase)
        controls = {}
        for name in ("appliedPwmPermille", "requestedPwmPermille", "piProportionalPermille",
                     "piIntegralPermille", "piFeedforwardPermille", "innerReferenceMilliCps",
                     "externalTargetMilliRpm"):
            value = array(name)[ck].astype(float)
            controls[name] = {"min": float(value.min()), "max": float(value.max()),
                              "orders": spectrum(ct, cp, value)}
        states = {name: dict(zip(*np.unique(array(name)[ck].astype(str), return_counts=True)))
                  for name in ("piUpdated", "piSaturated", "mtTrimEnabled", "speedMode", "bridgeMode", "fault")}
        result["platforms"][("initial", "upper", "return")[k]] = {
            "samples": len(t), "meanSampleHz": float(1e6 / np.mean(np.diff(t))),
            "maximumSampleGapUs": int(max(np.diff(t))), "minControlMinusSampleUs": int(min((control-time)[tail])),
            "maxControlMinusSampleUs": int(max((control-time)[tail])), "velocityRpm": velocity,
            "positionDeg": position, "controls": controls,
            "controlStateCounts": {key: {str(val): int(count) for val, count in populations.items()}
                                   for key, populations in states.items()}}
    return result


def collect_platform(time, native, positions, speeds, start, end, target):
    keep = (time >= start) & (time < end)
    tail = (time >= end - 10000000) & (time < end)
    t = time[tail]
    if (end - start < 10000000 or min(time) > start or max(time) < end
            or max(np.diff(time[keep])) > 35000 or t[0] - (end - 10000000) > 35000
            or end - t[-1] > 35000 or time[keep][0] - start > 35000):
        raise ValueError("Insufficient coverage of a platform")
    # Do not interpolate toward a future platform's first sample at the command boundary.
    steady_grid = np.r_[end - 10000000, t[t > end - 10000000], end]
    metrics, speed_spectra = {}, {}
    for name, series in speeds.items():
        grid_speed = np.interp(steady_grid, time[time < end], series[time < end])
        if not np.isfinite(grid_speed).all():
            raise ValueError(f"{name} lacks velocity endpoints")
        metrics[name] = {**weighted_metrics(steady_grid, grid_speed, target),
                         **settling(time[keep], series[keep], target, start)}
        # Report fixed-window phase at its time center, CAN at its transmitted sample timestamp.
        center = 25000 if name.endswith("50") else 0
        speed_spectra[name] = spectrum(t, np.interp(t - center, time, native), series[tail])
    pos_spectra = {name: spectrum(t, native[tail], series[tail] * 360, with_turns=True)
                   for name, series in positions.items()}
    raw = positions["RAW"]
    # Independent angular clock from one affine fit of native position vs actual time across the platform.
    line = np.polyval(np.polyfit(t - t[0], native[tail], 1), t - t[0])
    control = {"affineClockEighthDeg": order_fit(t, line, raw[tail] * 360)["order"]["8"],
               "alternateSampleEighthDeg": [order_fit(t[k::2], native[tail][k::2],
                                                     raw[tail][k::2] * 360)["order"]["8"] for k in (0, 1)]}
    for window in (30000, 50000, 70000):
        phase = np.interp(t - window / 2, time, native)
        measured = order_fit(t, phase, speed_window(time, raw, window)[tail])["order"]["8"]["amplitude"]
        freq = 8 * abs(target) / 60
        prediction = (pos_spectra["RAW"]["order"]["8"]["amplitude"] * 2 * math.pi * freq
                      * abs(np.sinc(freq * window / 1e6)) / 6)
        control[f"rawSpeed{window // 1000}ms"] = {"amplitudeRpm": measured, "anglePredictionRpm": prediction}
    gate = metrics["MT_CAN"]
    return {"targetRpm": target, "acceptRelativeUs": int(start), "endRelativeUs": int(end),
            "durationUs": int(end-start), "tailSamples": len(t), "maxTailGapUs": int(max(np.diff(t))),
            "meanTailSampleHz": float(1e6 / np.mean(np.diff(t))), "speedMetrics": metrics,
            "speedOrdersRpm": speed_spectra, "positionOrdersDeg": pos_spectra,
            "methodChecks": control, "passed": all(gate["limitsMet"].values()) and gate["within2s"]}


def analyze(folder, condition, old, new):
    trial = read_json(folder / "trial.json")
    before = read_json(folder / "before.json")
    after = read_json(folder / "after.json")
    params = before["parameters"]
    if trial.get("status") != "complete" or trial["node"] != 1 or trial["wheelCaptureDropped"]:
        raise ValueError(f"{folder}: incomplete or incorrect node capture")
    if params != after["parameters"]:
        raise ValueError(f"{folder}: parameters changed during the record")
    profile = [params[f"0x070{i}"] for i in range(1, 5)]
    if condition in ("OLD", "NEW") and (not params["0x0402"] or profile != (old if condition == "OLD" else new)):
        raise ValueError(f"{folder}: coefficients or switch do not match {condition}")
    if condition == "RAW" and params["0x0402"] != 0:
        raise ValueError(f"{folder}: reported RAW with software angle table enabled")
    records = list(read_lines(folder / "feedback.jsonl"))
    rows = [row for row in records if row["type"] == "feedback"]
    footer = records[-1]
    if (not rows or len(rows) != trial["wheelSamples"] or footer["type"] != "summary"
            or footer["firmwareDropped"] or footer["firmwareFrames"] != len(rows)
            or any(not r["positionValid"] or r["node"] != 1 for r in rows)
            or len({r["positionZeroRevision"] for r in rows}) != 1):
        raise ValueError(f"{folder}: feedback integrity failed")
    packet_audit(folder, rows)
    events = trial["timing"]
    if [e["sequence"] for e in events] != [1, 2, 3, 0]:
        raise ValueError("Expected three commands and a stop")
    origin = events[0]["acceptUs"]
    time = ticks([r["sampleUs"] for r in rows], origin)
    times_ok(time)
    boundaries = ticks([e["acceptUs"] for e in events], origin)
    if any(duration < minimum for duration, minimum in zip(np.diff(boundaries), (12000000, 13000000, 13000000))):
        raise ValueError("Recorded holds fall short of 12/13/13 seconds")
    targets = [p["targetRpm"] for p in trial["platforms"]]
    if targets != [trial["direction"] * x for x in (60, 100, 60)]:
        raise ValueError("Expected a signed 60/100/60 rpm sequence")
    counts = np.array([r["positionCount"] for r in rows], dtype=np.int64)
    sign, zero = params["0x0804"], params["0x0705"]
    ratio = params["0x0204"] / 100000
    if sign not in (-1, 1) or not 0 <= zero < CPR or ratio <= 0:
        raise ValueError("Invalid sign, native zero or gear ratio")
    native = zero + sign * counts
    pos = {"RAW": counts / CPR}
    for name, coef in (("OLD", old), ("NEW", new)):
        if coef is not None:
            pos[name] = (counts - sign * table_error_q16(native, coef) / 65536) / CPR
    speeds = {"MT_CAN": np.array([r["outputMilliRpm"] for r in rows]) / 1000,
              "GMR_CAN": np.array([r["motorMilliRpm"] for r in rows]) / (1000 * ratio)}
    speeds.update({name + "50": speed_window(time, series) for name, series in pos.items()})
    platforms = [collect_platform(time, native / CPR, pos, speeds, start, end, target)
                 for start, end, target in zip(boundaries, boundaries[1:], targets)]
    applied_error = table_error_q16(native, profile) if params["0x0402"] else np.zeros_like(counts)
    sent = np.array([r["outputMilliRpm"] for r in rows], dtype=np.int64)
    for platform, end in zip(platforms, boundaries[1:]):
        indices = np.flatnonzero((time >= end - 10000000) & (time < end))
        platform["canEndpoints"] = can_endpoints(time, native / CPR, counts, applied_error, sign, sent,
                                                  indices, platform["positionOrdersDeg"]["RAW"]["order"]["8"])
    sync = None
    if (folder / "control-sync.jsonl").is_file():
        sync = analyze_control(folder, trial, origin, boundaries, params, old, new, time, native)
    failures = []
    for name, platform in zip(("initial", "upper", "return"), platforms):
        mt = platform["speedMetrics"]["MT_CAN"]
        failed = [metric for metric, passed in mt["limitsMet"].items() if not passed]
        if not mt["within2s"]:
            failed.append("first500StartMs")
        if failed:
            failures.append({"platform": name, "targetRpm": platform["targetRpm"], "failed": failed})
    return {"trial": trial["id"], "batch": trial.get("batch"), "condition": condition, "arm": trial["arm"],
            "firmware": trial["firmware"], "firmwareSha256": trial["binarySha256"],
            "sourceCommit": trial["sourceCommit"], "direction": trial["direction"],
            "nodeReferenceUs": origin, "profileEnabled": bool(params["0x0402"]), "profileMilliDeg": profile,
            "nativeZeroCount": zero, "wheelSign": sign, "gearRatio": ratio,
            "busVoltageV": trial.get("busVoltageV"), "temperatureC": trial.get("temperatureC"),
            "canPacketsVerifiedAgainstUart": len(rows), "controlsBeforeDrive": trial.get("configurationBeforeDrive"),
            "inputSha256": {name: sha256(folder / name) for name in
                            ("trial.json", "before.json", "after.json", "feedback.jsonl", "uart.jsonl")},
            "platforms": dict(zip(("initial", "upper", "return"), platforms)),
            "synchronousControl": sync, "failures": failures,
            "passed": all(p["passed"] for p in platforms)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial", nargs=2, action="append", metavar=("OLD|RAW|NEW", "CAPTURE"), required=True)
    parser.add_argument("--old", type=int, nargs=4, required=True, metavar=("SIN1", "COS1", "SIN2", "COS2"))
    parser.add_argument("--new", type=int, nargs=4, metavar=("SIN1", "COS1", "SIN2", "COS2"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if any(abs(c) > 2000 for c in args.old + (args.new or [])):
        parser.error("Software angle coefficients must be within the supported ±2000 millidegrees")
    resolved = [Path(folder).resolve() for _, folder in args.trial]
    if len(resolved) != len(set(resolved)):
        parser.error("The same capture was specified more than once")
    trials = []
    for condition, folder_name in args.trial:
        folder = Path(folder_name).resolve()
        if args.output.resolve().is_relative_to(folder):
            parser.error("Write analysis outside each source capture")
        if condition not in ("OLD", "RAW", "NEW") or (condition == "NEW" and args.new is None):
            parser.error("Use OLD, RAW or NEW and provide coefficients for the tested software table")
        trials.append(analyze(folder, condition, args.old, args.new))
    comparison = []
    for trial in trials:
        sync = trial["synchronousControl"]
        for segment, p in trial["platforms"].items():
            metrics = p["speedMetrics"]
            can = metrics["MT_CAN"]
            row = {"trial": trial["trial"], "firmware": trial["firmware"], "condition": trial["condition"],
                   "arm": trial["arm"], "platform": segment, "targetRpm": p["targetRpm"], "passed": p["passed"],
                   "meanMtCanRpm": can["meanRpm"], "sdMtCanRpm": can["sdRpm"],
                   "outsideMtCanPercent": can["outsidePercent"], "first500StartMs": can["first500StartMs"],
                   "fixed50": {k: {"sdRpm": v["sdRpm"], "outsidePercent": v["outsidePercent"]}
                               for k, v in metrics.items() if k.endswith("50")},
                   "rawAngle8Deg": p["positionOrdersDeg"]["RAW"]["order"]["8"]["amplitude"]}
            if sync:
                same = sync["platforms"][segment]
                row["synchronous"] = {"mtMinusGmrAngle8Deg": same["positionDeg"]["MT_RAW_MINUS_GMR"]["order"]["8"]["amplitude"],
                                      "mtRawSpeed8Rpm": same["velocityRpm"]["RAW50"]["orders"]["order"]["8"]["amplitude"],
                                      "gmrSpeed8Rpm": same["velocityRpm"]["GMR50"]["orders"]["order"]["8"]["amplitude"],
                                      "actualPwm8Permille": same["controls"]["appliedPwmPermille"]["orders"]["order"]["8"]["amplitude"]}
            comparison.append(row)
    output = {"schema": "guga.mt_calibration.performance.v1", "numpy": np.__version__,
              "oldMilliDeg": args.old, "newMilliDeg": args.new, "comparison": comparison, "trials": trials}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                           encoding="utf-8", newline="\n")
    print(f"{len(trials)} trials, {sum(len(t['platforms']) for t in trials)} platforms: {args.output}")


if __name__ == "__main__":
    main()
