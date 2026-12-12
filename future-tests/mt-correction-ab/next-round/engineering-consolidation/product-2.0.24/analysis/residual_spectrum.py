"""Offline screening of angular components and MT speed residuals in the six high-speed plateaus."""
import json
from pathlib import Path

import numpy as np
from held_out import BASE, RESULTS, held_out, load, mt

FREQUENCIES = np.arange(50, 4801) / 100.0


def scan(time, values):
    """Use native sample timestamps and trapezoid weights for a one-sided frequency projection."""
    x = (time - time[0]) * 1e-6
    delta = np.diff(x)
    weights = (np.r_[delta, 0] + np.r_[0, delta]) / (2 * (x[-1] - x[0]))
    y = (values - np.average(values, weights=weights)) * weights
    spec = np.empty_like(FREQUENCIES)
    for start in range(0, len(spec), 128):
        freq = FREQUENCIES[start:start + 128]
        kernel = np.exp(-2j * np.pi * np.outer(freq, x))
        spec[start:start + len(freq)] = 2 * np.abs(np.sum(kernel * y, axis=1))
    return spec


def peaks(spec):
    candidates = np.flatnonzero((spec[1:-1] > spec[:-2]) & (spec[1:-1] >= spec[2:])) + 1
    selected = []
    for ix in candidates[np.argsort(spec[candidates])[::-1]]:
        f = FREQUENCIES[ix]
        if all(abs(row['hz'] - f) >= .25 for row in selected):
            selected.append({'hz': float(f), 'amplitudeRpm': float(spec[ix])})
        if len(selected) == 6:
            break
    return selected


def inspect(record, curves):
    _, t, bounds, wheel, _, phase = load(record)
    report = {}
    for i, (label, segment) in enumerate(record['platforms'].items()):
        target, end = segment['targetRpm'], bounds[i + 1]
        keep = (t >= end - 10_000_000) & (t < end)
        time = t[keep]
        angle = phase[keep]
        speed = wheel[keep]
        fit = mt.order_fit(time, angle, speed)['order']
        order8 = fit['8']
        assert np.isclose(order8['amplitude'], segment['speed8Rpm']['MT_CAN'], atol=1e-9)
        arg = 16 * np.pi * (angle % 1)
        residual = speed - (order8['real'] * np.cos(arg) - order8['imag'] * np.sin(arg))
        spec = scan(time, residual)
        if abs(target) == 100:
            curves[target] = spec
        cross8 = held_out(t, phase, wheel, end, target)['residual']
        both = held_out(t, phase, wheel, end, target, orders=(1, 8))['residual']
        report[label] = {
            'targetRpm': target,
            'order1AmplitudeRpm': fit['1']['amplitude'],
            'order8AmplitudeRpm': order8['amplitude'],
            'heldOutSdRpmWithout8': cross8['sdRpm'],
            'heldOutSdRpmWithout1And8': both['sdRpm'],
            'fullWindowPeaksWithout8': peaks(spec),
        }
    return report


def plot(curves):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size': 11, 'text.color': '#18324b', 'axes.labelcolor': '#18324b',
                         'xtick.color': '#385168', 'ytick.color': '#385168'})
    fig, axes = plt.subplots(2, 1, figsize=(12, 5.8), sharex=True)
    fig.subplots_adjust(left=.08, right=.97, bottom=.12, top=.86, hspace=.31)
    fig.suptitle('MT speed after subtracting the fitted 8th order', x=.08, y=.98, ha='left',
                 fontsize=18, fontweight='bold')
    for ax, (target, color) in zip(axes, [(100, '#1163bb'), (-100, '#d24b2a')]):
        spec = curves[target]
        ax.plot(FREQUENCIES, spec, lw=1.2, color=color)
        ax.set(xlim=(0, 49), ylim=(0, .50), ylabel='Amplitude (rpm)')
        ax.set_xticks(np.arange(0, 49, 5))
        ax.set_title(f'{target:+d} rpm', color=color, loc='left', fontsize=12, weight='bold')
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='y', lw=.65, color='#dce6ee')
        for row in peaks(spec)[:3]:
            f, v = row['hz'], row['amplitudeRpm']
            ax.scatter(f, v, s=16, color=color)
            ax.annotate(f'{f:.2f} Hz', (f, v), xytext=(-7 if f > 40 or f < 2 else 4, 7),
                        ha='right' if f>40 else 'left', textcoords='offset points', fontsize=10)
    axes[-1].set_xlabel('Frequency (Hz)')
    fig.savefig(BASE / 'residual-spectrum.png', dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--plot', action='store_true')
    args = parser.parse_args()
    curves = {}
    data = {r['trial']: inspect(r, curves) for r in RESULTS['captures'] if 'platforms' in r}
    args.output.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n', encoding='utf-8', newline='\n')
    if args.plot:
        plot(curves)
