import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {filterRuns,lessonCells,comparePair,format,escapeHtml} from '../view.js';
const data=JSON.parse(fs.readFileSync(new URL('../data.json',import.meta.url)));
test('all six experiment filters compose and retain missing outcomes',()=>{
 assert.equal(data.runs.length,36);
 assert.equal(filterRuns(data.runs,{backend:'CP-SAT',validation_status:'VALID'}).length,data.stats.cp_sat_valid);
 assert.equal(filterRuns(data.runs,{template:'S6',seed:'202',backend:'SCIP',mode:'optimization',validation_status:'VALID',native_status:'FEASIBLE'}).length,1);
 assert.equal(filterRuns(data.runs,{validation_status:'NO_SOLUTION'}).length,data.stats.no_solution_runs);
 assert.equal(filterRuns(data.runs,{template:'S24',backend:'SCIP',validation_status:'VALID'}).length,0);
});
test('comparison includes incomplete pairs without manufacturing a score',()=>{
 const [base,opt]=comparePair(data.runs,'S24_303','CP-SAT');assert.equal(base.validation_status,'VALID');assert.equal(opt.values.F,null);
 assert.equal(data.stats.pairs.find(p=>p.instance_id==='S24_303'),undefined);
});
test('C05 cells preserve simultaneous groups and resource assignments',()=>{
 const saved=data.timetables['S6_202_CP-SAT_optimization'];const rows=saved.lessons.filter(r=>r.class==='C05');
 assert.equal(rows.length,35);let sessions=0,splits=0;
 for(const day of Object.keys(data.instances.S6_202.days))for(const period of data.instances.S6_202.days[day]){
  const cell=lessonCells(saved.lessons,'C05',day,period);if(cell.length)sessions++;
  if(cell.length===2){splits++;assert.deepEqual(cell.map(r=>r.group),['G1','G2']);assert.notEqual(cell[0].teacher,cell[1].teacher);assert.notEqual(cell[0].room,cell[1].room);}
 }
 assert.equal(sessions,30);assert.equal(splits,5);assert.equal(saved.classes.C05.no_gaps,true);assert.equal(Object.values(saved.classes.C05.daily_load).reduce((a,b)=>a+b),259);
});
test('source unavailable values and unsafe strings render honestly',()=>{
 assert.equal(format(null),'—');assert.equal(format(0),'0.000');assert.equal(escapeHtml('<script>"&'), '&lt;script&gt;&quot;&amp;');
 assert.equal(data.paper.available,true);
});
