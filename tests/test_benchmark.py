"""Standard-library checks also run through pytest, without requiring the solver."""
import csv
import io
import itertools
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from benchmark import (BENCHMARK, INPUTS, load_runs, aggregate, class_context,
                       synchronize, summary_text, verify_evidence)
from config import read, digest
from metrics import evaluate, scaling, lower_bound, sensitivity_values
from resource_audit import audit_resources
from validator import validate, input_errors
from survey import analyze


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs=load_runs(verify=True)
        cls.instance=read(INPUTS/'S6_202.json')
        cls.lessons=read(BENCHMARK/'runs/S6_202_CP-SAT_optimization/timetable.json')

    def test_complete_cartesian_product(self):
        self.assertEqual(len(self.runs),36)
        self.assertEqual(len({r['run_id'] for r in self.runs}),36)
        self.assertEqual(sum(r['has_timetable'] for r in self.runs),22)
        for r in self.runs:
            self.assertEqual((r['time_limit'],r['requested_workers'],r['solver_seed'],r['hint_count']), (600,4 if r['backend']=='CP-SAT' else 1,17,0))

    def test_aggregate_against_reported_values(self):
        s=aggregate(self.runs)
        self.assertEqual((s['cp_sat_valid'],s['cp_sat_total'],s['cp_sat_baseline_valid'],s['cp_sat_optimization_valid']), (17,18,9,8))
        self.assertEqual((s['comparable_pairs'],s['improving_pairs']),(10,10))
        self.assertAlmostEqual(s['median_improvement_percent'],30.411836228383883)
        self.assertEqual(s['minimum_run'],'S6_202_CP-SAT_optimization')
        self.assertEqual(s['minimum_F'],'36285233/188422500')
        expected={'S24_101_CP-SAT_optimization':.2197339089457646,
                  'S24_202_CP-SAT_optimization':.2184658840725851}
        for run in self.runs:
            if run['run_id'] in expected:self.assertAlmostEqual(run['values']['F'],expected[run['run_id']])
        for run_id,gap in [('S6_101_SCIP_optimization',.007292619602345682),('S6_202_SCIP_optimization',.008863856885077268)]:
            self.assertAlmostEqual(next(r['gap'] for r in self.runs if r['run_id']==run_id),gap)

    def test_all_inputs_and_group_contract(self):
        for path in INPUTS.glob('*.json'):
            d=read(path)
            self.assertFalse(input_errors(d))
            nc=len(d['classes']);self.assertEqual(len(d['teachers']),3*nc);self.assertEqual(len(d['rooms']),nc*4//3)
            self.assertEqual(d['weights'],['819/2425','803/2425','803/2425'])
            self.assertTrue(d['policies']['contiguous']);self.assertFalse(d['policies']['same_teacher'])
            for c,cl in d['classes'].items():
                self.assertEqual(cl['size'],24)
                self.assertEqual(set(cl['lower'].values()),{6});self.assertEqual(set(cl['upper'].values()),{7})
                self.assertEqual(sum(v['h'] for v in d['curriculum'][c].values()),30)
                self.assertEqual(sum(v['h']*v['L'] for v in d['curriculum'][c].values()),259)
                for s,v in d['curriculum'][c].items():
                    self.assertEqual(v.get('groups'),{'G1':12,'G2':12} if s in ('S3','S12') else None)

    def test_c05_concrete_example(self):
        rows=[r for r in self.lessons if r['class']=='C05']
        self.assertEqual(len(rows),35)
        self.assertEqual(len({(r['day'],r['period']) for r in rows}),30)
        context=class_context(self.instance,self.lessons,'C05')
        self.assertTrue(context['no_gaps'])
        self.assertEqual(sum(context['daily_load'].values()),259)
        for day in self.instance['days']:
            periods=sorted({r['period'] for r in rows if r['day']==day})
            self.assertIn(periods,[[f'P{i}' for i in range(1,7)],[f'P{i}' for i in range(2,8)]])
        for s in ['S3','S12']:
            sessions={(r['day'],r['period']) for r in rows if r['subject']==s}
            for day,p in sessions:
                groups=[r for r in rows if (r['subject'],r['day'],r['period'])==(s,day,p)]
                self.assertEqual({r['group'] for r in groups},{'G1','G2'})
                self.assertEqual(len({r['teacher'] for r in groups}),2)
                self.assertEqual(len({r['room'] for r in groups}),2)

    def test_deduplicated_group_metrics(self):
        full=evaluate(self.instance,self.lessons)
        deduplicated=list({(r['class'],r['subject'],r['day'],r['period']):r for r in self.lessons}.values())
        self.assertEqual(evaluate(self.instance,deduplicated),full)
        class_metrics=[class_context(self.instance,self.lessons,c)['metrics'] for c in self.instance['classes']]
        for key in ['D','B','Z']:
            self.assertEqual(sum(Fraction(m[key]) for m in class_metrics),Fraction(full[key]))
        self.assertEqual(Fraction(full['I']),Fraction(full['F'])*Fraction(full['U']))
        self.assertGreaterEqual(Fraction(full['D']),Fraction(full['D_LB']))

    def test_validator_rejects_resource_and_group_corruption(self):
        changes=['group_synchronization','teacher_conflict','room_conflict','qualification','equipment','room_capacity','teacher_availability','class_availability','subject_availability','room_availability','teacher_daily_cap','teacher_weekly_cap','subject_daily_cap','weekly_coverage','contiguous']
        for category in changes:
            with self.subTest(category=category):
                d=deepcopy(self.instance);tt=deepcopy(self.lessons);row=tt[0]
                if category=='group_synchronization':tt.pop(next(i for i,r in enumerate(tt) if r.get('group')=='G1'))
                elif category in ('teacher_conflict','room_conflict'):
                    a=next(r for r in tt if r.get('group')=='G1');b=next(r for r in tt if r['class']==a['class'] and r['subject']==a['subject'] and r['day']==a['day'] and r['period']==a['period'] and r.get('group')=='G2');b[category.split('_')[0]]=a[category.split('_')[0]]
                elif category=='qualification':d['teachers'][row['teacher']]['qualified']=[]
                elif category=='equipment':
                    row=next(r for r in tt if r['subject']=='S12');d['rooms'][row['room']]['equipment']=[]
                elif category=='room_capacity':d['rooms'][row['room']]['capacity']=1
                elif category.endswith('_availability'):
                    field=category.split('_')[0];collection={'class':'classes','subject':'subjects','teacher':'teachers','room':'rooms'}[field];d[collection][row[field]]['available']=[]
                elif category=='teacher_daily_cap':d['teachers'][row['teacher']]['daily_cap'][row['day']]=0
                elif category=='teacher_weekly_cap':d['teachers'][row['teacher']]['weekly_cap']=0
                elif category=='subject_daily_cap':d['curriculum'][row['class']][row['subject']]['daily_cap'][row['day']]=0
                elif category=='weekly_coverage':tt.pop()
                else:
                    for r in tt:
                        if r['class']=='C05' and r['day']=='D1' and r['period']=='P3':r['period']='P7'
                report=validate(d,tt)
                self.assertFalse(report['valid']);self.assertIn(category,{e['category'] for e in report['errors']})

    def test_machine_readable_csv_and_ui(self):
        rows=list(csv.DictReader(io.StringIO(summary_text(self.runs))))
        bundle=read(ROOT/'frontend/data.json')
        self.assertEqual(len(rows),36);self.assertEqual(bundle['stats'],aggregate(self.runs))
        self.assertEqual(bundle['runs'],self.runs)
        for row,run in zip(rows,self.runs):
            self.assertEqual(row['F'],run.get('F',''))
        self.assertEqual(bundle['timetables']['S6_202_CP-SAT_optimization']['classes']['C05'],class_context(self.instance,self.lessons,'C05'))
        self.assertTrue(bundle['paper']['available'])
        self.assertEqual(bundle['paper']['reference'], 'paper.pdf')
        self.assertTrue((ROOT/'docs/final paper.pdf').is_file())

    def test_integrity_and_synchronization(self):
        self.assertEqual(verify_evidence(),0)
        self.assertEqual(synchronize(check=True),aggregate(self.runs))

    def test_derived_drift_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'index.json';p.write_text('wrong statistics')
            with patch('benchmark.generated_files',return_value={p:'expected statistics'}):
                with self.assertRaisesRegex(ValueError,'out of sync'):synchronize(check=True)

    def test_necessary_resource_audit(self):
        for scale,rooms in [('S6',8),('S12',16),('S24',32)]:
            data=read(INPUTS/f'{scale}_101.json');report=audit_resources(data)
            self.assertEqual(report['status'],'PASS_NECESSARY_CHECKS')
            self.assertEqual(report['room_weekly_capacity'],rooms*35)
            self.assertFalse(report['solver_called'])
        broken=deepcopy(self.instance)
        for room in broken['rooms'].values():room['equipment']=[]
        self.assertEqual(audit_resources(broken)['status'],'RESOURCE_SHORTAGE')

    def test_zero_normalization_and_ranking_bound(self):
        d=read(ROOT/'data/example_tiny.json')
        tt=[dict(zip(('class','subject','teacher','room','day','period'),row)) for row in
            [('C01','S1','T001','R01','D1','P1'),('C01','S4','T002','R02','D2','P1')]]
        d['M']=dict.fromkeys(d['M'],0);d['days']={day:['P1'] for day in d['days']}
        metrics=evaluate(d,tt)
        self.assertEqual(metrics['Bn'],'0');self.assertEqual(metrics['Zn'],'0')
        self.assertEqual(scaling(d)['J'],0)
        self.assertEqual(lower_bound(1,['1/2','1/2']),1)
        self.assertTrue(sensitivity_values('1/2','1/4','3/5','1/4','1/10')['guarantee'])
        self.assertFalse(sensitivity_values('1/2','1/4','3/5','1/4','1/4')['guarantee'])

    def test_missing_run_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError,'36 distinct'):load_runs(Path(folder))

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'bad.json';p.write_text('{"x":1,"x":2}')
            with self.assertRaisesRegex(ValueError,'duplicate JSON key'):read(p)

    def test_survey_weights_reproduce(self):
        report,weights=analyze(ROOT/'data/survey.csv')
        self.assertEqual(report['N'],225)
        self.assertEqual(weights['vector_D_B_Z'],self.instance['weights'])
        self.assertEqual(weights['source_sha256'],read(ROOT/'src/survey_weights.json')['source_sha256'])

    def test_no_gap_equivalence_all_patterns(self):
        for bits in itertools.product((0,1),repeat=7):
            inequality=all(bits[i]+bits[k]-1<=bits[j] for i,j,k in itertools.combinations(range(7),3))
            starts=sum(b and (i==0 or not bits[i-1]) for i,b in enumerate(bits))
            self.assertEqual(inequality,starts<=1)


if __name__=='__main__':unittest.main()
