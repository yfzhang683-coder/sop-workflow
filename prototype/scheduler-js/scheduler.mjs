// Prototype: non-preemptive, minute-based scheduling with finish-to-start dependencies.
export function schedule(input) {
  const {units, tasks, workers, horizonMinutes = 480} = input;
  const unique = (rows, key) => {
    const ids = rows.map(x => x[key]);
    if (new Set(ids).size !== ids.length) throw Error(`Duplicate ${key}`);
  };
  unique(units, 'unitID'); unique(tasks, 'taskID');
  if (!workers.length || new Set(workers).size !== workers.length || workers.some(x => !Number.isInteger(x))) throw Error('Invalid workers');
  if (!Number.isInteger(horizonMinutes) || horizonMinutes < 1 || horizonMinutes > 480) throw Error('Horizon must be 1–480 minutes');
  const unitMap = new Map(units.map(x => [x.unitID, x]));
  for (const u of units) if (!Number.isInteger(u.durationMinutes) || u.durationMinutes <= 0) throw Error(`Missing or invalid duration: ${u.unitID}`);
  const taskMap = new Map(tasks.map(x => [x.taskID, x]));
  for (const t of tasks) {
    if (!unitMap.has(t.unitID)) throw Error(`Unknown unit: ${t.unitID}`);
    if (!Array.isArray(t.dependsOn)) throw Error(`Missing explicit dependency list: ${t.taskID}`);
    if (new Set(t.dependsOn).size !== t.dependsOn.length) throw Error('Duplicate dependency');
    for (const p of t.dependsOn) if (!taskMap.has(p)) throw Error(`Unknown predecessor: ${p}`);
    const crew = t.requiredWorkers ?? 1;
    if (!Number.isInteger(crew) || crew < 1 || crew > workers.length) throw Error(`Invalid crew: ${t.taskID}`);
    if (t.resources && (!Array.isArray(t.resources) || new Set(t.resources).size !== t.resources.length)) throw Error('Invalid resources');
  }
  const visiting = new Set(), visited = new Set();
  function visit(id) {
    if (visiting.has(id)) throw Error('Cyclic dependencies');
    if (visited.has(id)) return;
    visiting.add(id); for (const p of taskMap.get(id).dependsOn) visit(p);
    visiting.delete(id); visited.add(id);
  }
  tasks.forEach(t => visit(t.taskID));
  const booked = new Map(workers.map(w => [`worker:${w}`, []]));
  const plans = [], done = new Map(), pending = new Set(tasks.map(t => t.taskID));
  function crews(k, offset = 0, picked = []) {
    if (!k) return [picked];
    return workers.slice(offset).flatMap((w, i) => crews(k - 1, offset + i + 1, [...picked, w]));
  }
  function gap(keys, earliest, duration) {
    let start = earliest;
    while (true) {
      const conflicts = keys.flatMap(k => booked.get(k) ?? []).filter(x => start < x.endMinute && start + duration > x.startMinute);
      if (!conflicts.length) return start;
      start = Math.max(...conflicts.map(x => x.endMinute));
    }
  }
  while (pending.size) {
    const choices = [];
    for (const id of pending) {
      const t = taskMap.get(id);
      if (!t.dependsOn.every(p => done.has(p))) continue;
      const release = Math.max(0, ...t.dependsOn.map(p => done.get(p).endMinute));
      for (const crew of crews(t.requiredWorkers ?? 1)) {
        const keys = [...crew.map(w => `worker:${w}`), ...(t.resources ?? []).map(r => `resource:${r}`)];
        const startMinute = gap(keys, release, unitMap.get(t.unitID).durationMinutes);
        const endMinute = startMinute + unitMap.get(t.unitID).durationMinutes;
        choices.push({taskID:id, unitID:t.unitID, batchID:t.batchID, workerIDs:crew, startMinute, endMinute, dependsOn:[...t.dependsOn], resources:t.resources ?? [], keys});
      }
    }
    // Earliest feasible start, then finish; deterministic ties. This is a heuristic, not an optimality claim.
    choices.sort((a,b) => a.startMinute-b.startMinute || a.endMinute-b.endMinute || a.taskID.localeCompare(b.taskID) || a.workerIDs.join(',').localeCompare(b.workerIDs.join(',')));
    const pick = choices[0];
    if (!pick) throw Error('No schedulable task');
    if (pick.endMinute > horizonMinutes) throw Error(`Workday exceeded by ${pick.taskID}; no partial schedule exported`);
    for (const k of pick.keys) { if (!booked.has(k)) booked.set(k, []); booked.get(k).push(pick); }
    delete pick.keys; pending.delete(pick.taskID); done.set(pick.taskID, pick); plans.push(pick);
  }
  plans.sort((a,b) => a.startMinute-b.startMinute || a.taskID.localeCompare(b.taskID));
  const slots = new Map();
  for (const p of plans) for (const workerID of p.workerIDs) {
    // Half-open intervals: a task ending at minute 60 does not occupy slot 2.
    for (let timeslot = Math.floor(p.startMinute/60)+1; timeslot <= Math.ceil(p.endMinute/60); timeslot++) {
      const key = `${workerID}:${timeslot}`;
      if (!slots.has(key)) slots.set(key, {workerID, timeslot, task:[]});
      slots.get(key).task.push(p.taskID);
    }
  }
  return {
    summary:{elapsedMinutes:Math.max(0,...plans.map(p=>p.endMinute)), laborMinutes:plans.reduce((n,p)=>n+(p.endMinute-p.startMinute)*p.workerIDs.length,0), taskCount:tasks.length},
    timeline:plans,
    assignments:[...slots.values()].sort((a,b)=>a.timeslot-b.timeslot||a.workerID-b.workerID)
  };
}
