"""Policy source separation and exact presentation integrity."""
from fractions import Fraction
from datasets import revised_bundle
from benchmark import ROOT, read, verify_evidence
from live_api import PRESETS


def test_revised_presentation_and_same_policy_pairs():
    bundle = revised_bundle()
    assert bundle['ready']
    assert len(bundle['runs']) == 6
    assert len(bundle['timetables']) == 5
    assert bundle['stats']['minimum_run'] == 'S6_303_CP-SAT_optimization'
    assert bundle['stats']['minimum_F'] == '12120981/62807500'
    for pair in bundle['stats']['pairs']:
        base, opt = [next(r for r in bundle['runs'] if r['run_id'] == pair[k]) for k in ('baseline','optimization')]
        assert base['dataset'] == opt['dataset'] == 'revised'
        assert base['input_hash'] == opt['input_hash']
        assert pair['improvement_percent'] == float((Fraction(base['F'])-Fraction(opt['F']))/Fraction(base['F'])*100)
    for identity, table in bundle['timetables'].items():
        run = next(r for r in bundle['runs'] if r['run_id'] == identity)
        instance = bundle['instances'][run['instance_id']]
        for c in instance['classes']:
            for day, periods in instance['days'].items():
                occupied = {r['period'] for r in table['lessons'] if r['class']==c and r['day']==day}
                assert ''.join('1' if p in occupied else '0' for p in periods) == '1111110'
    assert verify_evidence() == 0


def test_live_presets_use_revised_inputs():
    for preset in PRESETS.values():
        assert preset['start_at_first_period'] is True
        assert preset['dataset'] == 'revised'
        assert read(ROOT/'data/start_p1_study/instances'/f"{preset['instance']}.json")['policies']['start_at_first_period'] is True
