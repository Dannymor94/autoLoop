"""AL-514 bounded synthetic chat/cloud loop. No arbitrary task execution."""
import base64
import copy
import hashlib
import json
import os
import re
from browser_queue import request, require, OWNER

BRANCH="smoke/al-514-chat-loop"
PATH="loop-state.json"
ISSUE=30
EPOCH="al514-loop-1"
STATES=("WAITING","READY","CLAIMED","RESULT","ACKED")
SHA=re.compile(r"[0-9a-f]{40}")
DIGEST=re.compile(r"[0-9a-f]{64}")

def integer(x):
    return type(x) is int and 0<x<=9007199254740991

def fixture(n):
    return {"check":"triangular-sum","n":n,"value":sum(range(1,n+1))}

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def validate(q):
    require(isinstance(q,dict) and set(q)=={"schema","epoch","revision","rounds"} and type(q["schema"]) is int and q["schema"]==1
            and q["epoch"]==EPOCH and type(q["revision"]) is int and isinstance(q["rounds"],list) and len(q["rounds"])==3,"BAD_QUEUE")
    revision=0
    runs=set()
    acks=set()
    previous=True
    for n,r in enumerate(q["rounds"],1):
        require(isinstance(r,dict) and set(r)=={"round","state","claim","result","ack"} and type(r["round"]) is int and r["round"]==n,"BAD_ROUND")
        s=r["state"]
        require(s in (STATES if previous else ("WAITING",)),"BAD_SEQUENCE")
        revision+=STATES.index(s)
        if s in ("CLAIMED","RESULT","ACKED"):
            c=r["claim"]
            require(isinstance(c,dict) and set(c)=={"input_commit","run_id","run_attempt"}
                    and isinstance(c["input_commit"],str) and SHA.fullmatch(c["input_commit"])
                    and integer(c["run_id"]) and integer(c["run_attempt"]) and c["run_id"] not in runs,"BAD_CLAIM")
            runs.add(c["run_id"])
        else:
            require(r["claim"] is None,"UNEXPECTED_CLAIM")
        if s in ("RESULT","ACKED"):
            require(r["result"]=={"value":fixture(n),"sha256":digest(fixture(n))},"BAD_RESULT")
        else:
            require(r["result"] is None,"UNEXPECTED_RESULT")
        if s=="ACKED":
            require(integer(r["ack"]) and r["ack"] not in acks,"BAD_ACK")
            acks.add(r["ack"])
        else:
            require(r["ack"] is None,"UNEXPECTED_ACK")
        previous=s=="ACKED"
    require(q["revision"]==revision,"BAD_REVISION")
    return q

def load(token,ref=BRANCH,transport=request):
    r=transport("/contents/"+PATH+"?ref="+ref,token)
    require(r.get("encoding")=="base64" and SHA.fullmatch(r.get("sha","")),"BAD_BLOB")
    q=validate(json.loads(base64.b64decode(r["content"])))
    return q,r["sha"]

def put(token,old,new,transport=request):
    validate(new)
    body={"branch":BRANCH,"sha":old,"message":"test(AL-514): record bounded loop state",
          "content":base64.b64encode((json.dumps(new,indent=2)+"\n").encode()).decode()}
    transport("/contents/"+PATH,token,body)
    q,blob=load(token,transport=transport)
    require(q==new,"WRITE_RECONCILIATION_REQUIRED")
    return blob

def execute(token,commit,run_id,run_attempt,transport=request):
    require(SHA.fullmatch(commit) and integer(run_id) and integer(run_attempt),"BAD_RUN")
    source,source_blob=load(token,commit,transport)
    current,blob=load(token,transport=transport)
    # A stale push, duplicate run, or prior uncertain claim may not execute.
    if source_blob!=blob or current!=source:
        return {"status":"STALE_NO_EXECUTION"}
    ready=[r for r in current["rounds"] if r["state"]=="READY"]
    if not ready:
        return {"status":"NO_READY_NO_EXECUTION"}
    require(len(ready)==1,"AMBIGUOUS_READY")
    n=ready[0]["round"]
    claimed=copy.deepcopy(current)
    row=claimed["rounds"][n-1]
    row.update(state="CLAIMED",claim={"input_commit":commit,"run_id":run_id,"run_attempt":run_attempt})
    claimed["revision"]+=1
    claim_blob=put(token,blob,claimed,transport)
    # Only a fixed harmless deterministic calculation after a proven claim.
    result=fixture(n)
    require(result["value"]==n*(n+1)//2,"FIXTURE_FAILED")
    finished=copy.deepcopy(claimed)
    finished["rounds"][n-1].update(state="RESULT",result={"value":result,"sha256":digest(result)})
    finished["revision"]+=1
    result_blob=put(token,claim_blob,finished,transport)
    return {"status":"RESULT","round":n,"run_id":run_id,"revision":finished["revision"],"blob":result_blob}

def main():
    require(os.environ.get("GITHUB_REPOSITORY")=="Dannymor94/autoLoop"
            and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH
            and os.environ.get("GITHUB_ACTOR")==OWNER
            and os.environ.get("GITHUB_ACTOR_ID")=="129791508"
            and os.environ.get("GITHUB_EVENT_NAME")=="push","UNSAFE_RUN")
    print(json.dumps(execute(os.environ["GITHUB_TOKEN"],os.environ["GITHUB_SHA"],
          int(os.environ["GITHUB_RUN_ID"]),int(os.environ["GITHUB_RUN_ATTEMPT"])),indent=2))

if __name__=="__main__":
    main()
