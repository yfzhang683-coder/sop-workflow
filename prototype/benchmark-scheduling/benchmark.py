import argparse,csv,functools,itertools,json,os,re,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
ROOT=Path(__file__).parent
BASES=("BASE-01","BASE-02","BASE-03")

def score(counts, labor, target, last):
    return (0 if all(counts) else 1,abs(labor-target),last)

def reference(c):
    caps=c["shifts"]; blocks=[c["segments"][b] for b in BASES]
    totals=[sum(s[1] for s in x) for x in blocks]
    candidates=[]
    for counts in itertools.product(*(range(lo,hi+1) for lo,hi in c["bounds"])):
        labor=sum(n*v for n,v in zip(counts,totals))
        if c["band"][0]<=labor<=c["band"][1]:
            candidates.append((score(counts,labor,c["target"],0),counts))
    best=None
    for quality,counts in sorted(candidates):
        if best and quality[:2]>best[0][:2]: break
        chains=[block*n for block,n in zip(blocks,counts)]
        if any(s[0]>max(caps) for chain in chains for s in chain):continue
        lengths=tuple(map(len,chains))
        suffix=[[sum(s[0] for s in chain[j:]) for j in range(len(chain)+1)] for chain in chains]
        @functools.lru_cache(None)
        def dfs(day,used,pos):
            if pos==lengths:return ()
            if day==len(caps) or sum(suffix[i][j] for i,j in enumerate(pos))>sum(caps[day:])-used:return None
            for i,j in enumerate(pos):
                if j==lengths[i]:continue
                span=chains[i][j][0]
                if used+span>caps[day]:continue
                next_pos=list(pos);next_pos[i]+=1
                rest=dfs(day,used+span,tuple(next_pos))
                if rest is not None:
                    q,r=divmod(j,len(blocks[i]))
                    return (dict(shift=day+1,start=used,base=BASES[i],run=q+1,segment=r+1),)+rest
            return dfs(day+1,0,pos)
        for n in range(1,len(caps)+1):
            original=caps;caps=original[:n]
            dfs.cache_clear()
            plan=dfs(0,0,(0,0,0))
            caps=original
            if plan is not None:
                rank=quality[:2]+(n,)
                if best is None or rank<best[0]:best=(rank,dict(status="ok",counts=list(counts),schedule=list(plan)))
                break
    return best[1] if best else {"status":"infeasible"}

def validate(c,p):
    if p.get("status")!="ok":raise ValueError("no schedule")
    counts=p["counts"]
    if len(counts)!=3 or any(type(n)!=int or not lo<=n<=hi for n,(lo,hi) in zip(counts,c["bounds"])):raise ValueError("invalid counts")
    expected={(b,k,j) for b,n in zip(BASES,counts) for k in range(1,n+1) for j in range(1,len(c["segments"][b])+1)}
    used=set();lane=[0]*len(c["shifts"]);progress={}
    labor=0;last=0
    for r in sorted(p["schedule"],key=lambda x:(x["shift"],x["start"])):
        b,k,j,d,t=(r[x] for x in ("base","run","segment","shift","start"))
        if any(type(v)!=int for v in (k,j,d,t)) or (b,k,j) not in expected or (b,k,j) in used:raise ValueError("invalid/duplicate segment")
        if not 1<=d<=len(lane):raise ValueError("invalid shift")
        span,active=c["segments"][b][j-1]
        if t<lane[d-1] or t+span>c["shifts"][d-1]:raise ValueError("overlap or shift overflow")
        idx=(k-1)*len(c["segments"][b])+j
        if idx!=progress.get(b,0)+1:raise ValueError("precedence violation")
        progress[b]=idx;lane[d-1]=t+span;used.add((b,k,j));labor+=active;last=max(last,d)
    if used!=expected:raise ValueError("incomplete runs")
    if not c["band"][0]<=labor<=c["band"][1]:raise ValueError("labor outside band")
    return dict(labor=labor,last=last,rank=score(counts,labor,c["target"],last))

def main():
    a=argparse.ArgumentParser()
    a.add_argument("cases",type=Path);a.add_argument("--config",type=Path)
    a.add_argument("--models",nargs="+",default=[]);a.add_argument("--out",type=Path,required=True)
    args=a.parse_args()
    cases=json.loads(args.cases.read_text(encoding="utf-8-sig"))
    refs={c["id"]:reference(c) for c in cases}
    results=[]
    for c in cases:
        p=refs[c["id"]]
        results.append(dict(case=c["id"],model="GPT + exact search",score=100,plan=p,
                            metrics=validate(c,p) if p["status"]=="ok" else None))
    if args.models:
        cfg=json.loads(args.config.read_text(encoding="utf-8-sig"))["llm"]
        key=cfg.get("api_key") or os.environ[cfg["api_key_env"]]
        prompt=(ROOT/"AGENT.md").read_text(encoding="utf-8-sig")
        def call(job):
            model,c=job; t=time.monotonic();out=dict(case=c["id"],model=model,score=0)
            try:
                req=Request(cfg["base_url"].rstrip("/")+"/chat/completions",
                    data=json.dumps(dict(model=model,messages=[dict(role="system",content=prompt),
                        dict(role="user",content=json.dumps(c))],max_tokens=6500,stream=False)).encode(),
                    headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
                with urlopen(req,timeout=150) as response: answer=json.load(response)
                message=answer["choices"][0]["message"]["content"] or ""
                match=re.search(r"\{.*\}",message,re.S)
                p=json.loads(match.group()) if match else None
                if not isinstance(p,dict):raise ValueError("no JSON object")
                out["plan"]=p
                ref=refs[c["id"]]
                if p.get("status")=="infeasible" and ref["status"]=="infeasible":out["score"]=100
                else:
                    metrics=validate(c,p);out["metrics"]=metrics
                    best=validate(c,ref)
                    diff=metrics["rank"][1]-best["rank"][1]
                    out["score"]=100 if metrics["rank"]==best["rank"] else max(1,100-20*max(0,metrics["rank"][0]-best["rank"][0])-max(0,diff)/3-max(0,metrics["last"]-best["last"]))
            except HTTPError as e:out["error"]=f"HTTP {e.code}"
            except ValueError as e:out["error"]=str(e) if not isinstance(e,json.JSONDecodeError) else "invalid JSON"
            except Exception as e:out["error"]=type(e).__name__
            out["seconds"]=round(time.monotonic()-t,2)
            return out
        with ThreadPoolExecutor(max_workers=4) as pool:
            results.extend(pool.map(call,itertools.product(args.models,cases)))
    args.out.write_text(json.dumps(results,indent=2),encoding="utf-8")
    for r in results:print(r["case"],r["model"],r["score"],r.get("error",""),r.get("plan",{}).get("counts"))

if __name__=="__main__":main()
