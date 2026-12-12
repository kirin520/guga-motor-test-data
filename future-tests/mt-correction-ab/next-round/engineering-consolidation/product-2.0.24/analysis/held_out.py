"""Read the four captures locally and check the eighth order on held-out half windows."""
from pathlib import Path
import json
import numpy as np
from analyze_product import mt

BASE = Path(__file__).resolve().parents[1]
RESULTS = mt.read_json(BASE / 'analysis/results.json')


def load(record):
    folder = BASE/'captures'/record['trial']
    tr = mt.read_json(folder/'trial.json')
    assert tr['status']=='complete' and tr['stopConfirmed'] and not tr['errors']
    rows = [r for r in mt.read_lines(folder/'feedback.jsonl') if r['type']=='feedback']
    speed = np.array([r['outputMilliRpm'] for r in rows])/1000
    motor = np.array([r['motorMilliRpm'] for r in rows])/(1000*record['gearRatio'])
    counts = np.array([r['positionCount'] for r in rows])
    turn = (record['zeroCount']+record['wheelSign']*counts)/mt.CPR
    t = mt.ticks([r['sampleUs'] for r in rows],record['referenceUs'])
    edges = mt.ticks([e['acceptUs'] for e in tr['timing']],record['referenceUs'])
    return tr,t,edges,speed,motor,turn


def held_out(t, angle, speed, end, target, orders=(8,)):
    t0=end-10000000
    tail=(t>=t0)&(t<end)
    x=t[tail]
    phase=angle[tail]
    y=speed[tail]
    correction=np.zeros_like(y)
    split=x<t0+5000000
    coeff=[]
    for train in (split,~split):
        fit = mt.order_fit(x[train], phase[train], y[train])['order']
        components = [fit[str(k)] for k in orders]
        coeff.append(components[0] if len(components) == 1 else dict(zip(map(str, orders), components)))
        for k, c in zip(orders, components):
            p = 2 * np.pi * k * (phase[~train] % 1)
            correction[~train] += c['real'] * np.cos(p) - c['imag'] * np.sin(p)
    grid=np.r_[t0,x[x>t0],end]
    v=np.interp(grid,t[t<end],speed[t<end])
    residual=v-np.interp(grid,x,correction)
    return dict(fit=coeff,original=mt.weighted_metrics(grid,v,target),
                residual=mt.weighted_metrics(grid,residual,target),
                motorTail=None)


def compute(record):
    tr,t,edges,speed,motor,turn=load(record)
    name=record['trial']
    f=BASE/'captures'/name
    status=list(mt.read_lines(f/'status.jsonl'))
    standby=[r for r in status if r['type']=='master']
    assert all(not r['left_target_mrpm'] and not r['left_fault'] and not r['right_fault'] for r in standby)
    assert all((r['line'].split(' ')[2] in ('201','101','141','041')) for r in mt.read_lines(f/'uart.jsonl')
               if r['type']=='tx' and r['line'].startswith('#CANFD '))
    result={'startAngleDeg':float((record['zeroCount']+record['wheelSign']*tr['initialMtCount'])%mt.CPR*360/mt.CPR),
            'maxAbsLeftMrpm':max(abs(r['left_mrpm']) for r in standby),
            'samples':record['feedbackFrames'],'stopVerified':tr['stopConfirmed'],
            'afterStats':tr['standardStatusRestored']['controlTask'],
            'timing':[],'platforms':{}}
    for row in tr['timing']:
        if 'pwmUs' in row:
            result['timing'].append({'kind':row['kind'],'sequence':row['sequence'],
                'sofToPwmUs':(row['pwmUs']-row['sofUs'])%2**32,
                'acceptToPwmUs':(row['pwmUs']-row['acceptUs'])%2**32})
    for idx,(label,p) in enumerate(record.get('platforms',{}).items()):
        end=edges[idx+1]
        goal=p['targetRpm']
        q=held_out(t,turn,speed,end,goal)
        assert abs(p['sdRpm']-q['original']['sdRpm'])<1e-6
        q['motorTail']=held_out(t,turn,motor,end,goal)['original']
        q['varianceReductionPercent']=100*(1-(q['residual']['sdRpm']/p['sdRpm'])**2)
        result['platforms'][label]=q
        print(name,label,'sd %.3f, residual %.3f, outside %.2f, variance reduction %.1f%%, motor sd %.3f'%(
            p['sdRpm'],q['residual']['sdRpm'],q['residual']['outsidePercent'],q['varianceReductionPercent'],q['motorTail']['sdRpm']))
    print(name,result['startAngleDeg'],result['maxAbsLeftMrpm'],result['timing'])
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = {c['trial']: compute(c) for c in RESULTS['captures']}
    args.output.write_text(json.dumps(report, allow_nan=False, indent=2) + '\n', encoding='utf8')
