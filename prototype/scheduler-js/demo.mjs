import fs from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {schedule} from './scheduler.mjs';
const dir=path.dirname(fileURLToPath(import.meta.url));
// Fixed-seed pseudo-random mock times; unrelated to actual laboratory labor measurements.
let seed=20261028;
function mockMinutes(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return 20+(seed%66);}
const units=[
 {unitID:2,name:'称量一份秸秆粉',sourceTaskID:1002},
 {unitID:3,name:'按秸秆质量量取ME',sourceTaskID:1003},
 {unitID:4,name:'向10:1组基质加ME液体',sourceTaskID:1004},
 {unitID:8,name:'混匀10:1组基质',sourceTaskID:1004},
].map(u=>({...u,durationMinutes:mockMinutes(),durationSource:'mock',standardUnit:'一批次内一份10:1组的指定操作；仅用于模拟'}));
const tasks=['A','B'].flatMap(batchID=>units.map((u,i)=>({taskID:`${batchID}-${i+1}`,batchID,unitID:u.unitID,dependsOn:i?[`${batchID}-${i}`]:[],requiredWorkers:1,resources:[]})));
const input={mock:true,seed:20261028,workers:[1,2],horizonMinutes:480,units,tasks};
const result=schedule(input);
await fs.writeFile(path.join(dir,'mock-input.json'),JSON.stringify(input,null,2));
await fs.writeFile(path.join(dir,'schedule-output.json'),JSON.stringify(result,null,2));
await fs.writeFile(path.join(dir,'assignments.json'),JSON.stringify(result.assignments,null,2));
const hhmm=n=>`${String(9+Math.floor(n/60)).padStart(2,'0')}:${String(n%60).padStart(2,'0')}`;
const report=`# 模拟任务安排\n\n四种unit，两批独立样品，两名操作员。09:00仅为展示起点。时长为固定种子的模拟整数分钟，未写回SOP数据库。\n\n${units.map(u=>`- unit ${u.unitID}：${u.name}，${u.durationMinutes}分钟`).join('\n')}\n\n每批依赖：称量 → 量取 → 加液 → 混匀。批次A和B互不依赖。\n\n|任务实例|批次|unitID|操作员|开始|结束|前置任务|\n|---|---|---|---|---|---|---|\n${result.timeline.map(t=>`|${t.taskID}|${t.batchID}|${t.unitID}|${t.workerIDs.join(',')}|${hhmm(t.startMinute)}|${hhmm(t.endMinute)}|${t.dependsOn.join(',')||'无'}|`).join('\n')}\n\n总人工工时：${result.summary.laborMinutes}分钟。两批全部完成的经过时间：${result.summary.elapsedMinutes}分钟。\n\n小时段输出见 assignments.json；分钟级顺序见 schedule-output.json。\n`;
await fs.writeFile(path.join(dir,'模拟排程.md'),report);
console.log(JSON.stringify({units,summary:result.summary,timeline:result.timeline},null,2));
