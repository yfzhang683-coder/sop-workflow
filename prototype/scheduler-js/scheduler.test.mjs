import test from 'node:test';
import assert from 'node:assert/strict';
import {schedule} from './scheduler.mjs';
const input=(tasks,units=[{unitID:1,durationMinutes:30}],workers=[1,2])=>({units,tasks,workers});
const task=(taskID,dependsOn=[],extra={})=>({taskID,unitID:1,dependsOn,...extra});
test('join waits for every predecessor, even if input is out of order',()=>{
 const r=schedule(input([task('join',['short','long']),task('short'),task('long',[],{unitID:2})],[{unitID:1,durationMinutes:30},{unitID:2,durationMinutes:95}]));
 const by=new Map(r.timeline.map(t=>[t.taskID,t]));
 assert.equal(by.get('join').startMinute,95);
});
test('independent batches overlap; each chain preserves completion order',()=>{
 const r=schedule(input([task('A2',['A1']),task('B2',['B1']),task('A1'),task('B1')]));
 assert.equal(r.summary.elapsedMinutes,60);assert.equal(r.summary.laborMinutes,120);
 for(const t of r.timeline)for(const dep of t.dependsOn)assert.ok(t.startMinute>=r.timeline.find(p=>p.taskID===dep).endMinute);
});
test('one worker cannot overlap tasks; dependencies can cross workers',()=>{
 const r=schedule(input([task('a'),task('b'),task('c',['a','b'])],undefined,[1]));
 assert.deepEqual(r.timeline.map(t=>t.startMinute),[0,30,60]);
});
test('exclusive equipment cannot overlap across workers',()=>{
 const r=schedule(input([task('a',[],{resources:['balance']}),task('b',[],{resources:['balance']})]));
 assert.equal(r.summary.elapsedMinutes,60);
});
test('collaborative task occupies both workers with same task reference',()=>{
 const r=schedule(input([task('team',[],{requiredWorkers:2}),task('after',['team'])]));
 assert.deepEqual(r.timeline[0].workerIDs,[1,2]);assert.equal(r.timeline[1].startMinute,30);
 assert.ok(r.assignments.filter(x=>x.task.includes('team')).length===2);
});
test('long task repeats across slots; exact-hour end does not spill',()=>{
 const r=schedule(input([task('long'),task('next',['long'],{unitID:2})],[{unitID:1,durationMinutes:120},{unitID:2,durationMinutes:15}],[1]));
 assert.deepEqual(r.assignments,[{workerID:1,timeslot:1,task:['long']},{workerID:1,timeslot:2,task:['long']},{workerID:1,timeslot:3,task:['next']}]);
});
test('two sequential short tasks can share a slot without losing detailed order',()=>{
 const r=schedule(input([task('a'),task('b',['a'])],undefined,[1]));
 assert.deepEqual(r.assignments,[{workerID:1,timeslot:1,task:['a','b']}]);
});
test('reject cycles, missing references, missing durations and overtime',()=>{
 assert.throws(()=>schedule(input([task('a',['b']),task('b',['a'])])),/Cyclic/);
 assert.throws(()=>schedule(input([task('a',['missing'])])),/Unknown predecessor/);
 assert.throws(()=>schedule(input([task('a')],[{unitID:1}])) ,/duration/);
 assert.throws(()=>schedule(input([task('a')],[{unitID:1,durationMinutes:481}])),/Workday exceeded/);
});
