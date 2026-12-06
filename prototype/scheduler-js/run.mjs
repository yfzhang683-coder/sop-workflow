import fs from 'node:fs/promises';
import {schedule} from './scheduler.mjs';
// Pass any compatible JSON input; results are printed only after full validation.
const inputPath=process.argv[2];
if(!inputPath){console.error('Usage: node run.mjs input.json');process.exitCode=1;}
else {
 try { console.log(JSON.stringify(schedule(JSON.parse((await fs.readFile(inputPath,'utf8')).replace(/^\uFEFF/,''))),null,2)); }
 catch(error){console.error(error.message);process.exitCode=1;}
}
