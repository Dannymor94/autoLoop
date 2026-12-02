"""AL-504 synthetic delivery ledger; NOT canonical task state."""
import argparse
import base64
import copy
import json
import os
import re
from browser_queue import request, require, API, OWNER

BRANCH = "smoke/al-504-queue"
ISSUE = 15
EPOCH = "al504-smoke-1"
PROJECTS = ("autoLoop", "demo-A", "demo-B")
FIELDS = {"claim_id", "command_id", "depends_on", "evidence_comment_id",
          "project_id", "session_generation", "state"}


def validate(q):
    require(isinstance(q, dict) and set(q) == {"schema", "epoch", "revision", "commands"}
            and type(q["schema"]) is int and q["schema"] == 2 and q["epoch"] == EPOCH
            and type(q["revision"]) is int and 0 <= q["revision"] <= 100
            and isinstance(q["commands"], list) and len(q["commands"]) == 6, "INVALID_QUEUE")
    claims, acks = set(), set()
    for p, project in enumerate(PROJECTS, 1):
        previous_ack = True
        for n in (1, 2):
            c = q["commands"][(p-1)*2+n-1]
            require(isinstance(c, dict) and set(c) == FIELDS and c["command_id"] == f"SMOKE-MP-{p}-{n}"
                    and c["project_id"] == project and type(c["session_generation"]) is int
                    and c["session_generation"] == 1 and c["depends_on"] == (None if n == 1 else f"SMOKE-MP-{p}-1"), "INVALID_IDENTITY")
            state, claim, ack = c["state"], c["claim_id"], c["evidence_comment_id"]
            require(state in (("READY","CLAIMED","UNKNOWN","ACKED") if previous_ack else ("WAITING",)), "INVALID_SEQUENCE")
            if state in ("CLAIMED","UNKNOWN","ACKED"):
                require(isinstance(claim,str) and re.fullmatch(r"[a-z0-9-]{16,64}",claim) and claim not in claims,"INVALID_CLAIM")
                claims.add(claim)
            else:
                require(claim is None,"UNEXPECTED_CLAIM")
            if state == "ACKED":
                require(type(ack) is int and 0 < ack <= 9007199254740991 and ack not in acks,"INVALID_ACK")
                acks.add(ack)
            else:
                require(ack is None,"UNEXPECTED_ACK")
            previous_ack = state == "ACKED"
    return q


def transition(q, project, cid, operation, claim, evidence=None):
    validate(q)
    result = copy.deepcopy(q)
    matches = [(i,c) for i,c in enumerate(result["commands"]) if c["command_id"] == cid and c["project_id"] == project]
    require(len(matches) == 1,"UNKNOWN_PROJECT_COMMAND")
    i,c = matches[0]
    if operation == "claim":
        require(c["state"] == "READY","NOT_READY")
        c.update(state="CLAIMED",claim_id=claim)
    elif operation == "unknown":
        require(c["state"] == "CLAIMED" and c["claim_id"] == claim,"CLAIM_MISMATCH")
        c["state"] = "UNKNOWN"
    elif operation == "ack":
        require(c["state"] in ("CLAIMED","UNKNOWN") and c["claim_id"] == claim,"CLAIM_MISMATCH")
        c.update(state="ACKED",evidence_comment_id=evidence)
        if i%2 == 0:
            result["commands"][i+1]["state"] = "READY"
    else:
        raise ValueError("UNKNOWN_OPERATION")
    result["revision"] += 1
    return validate(result)


def load(token):
    file = request("/contents/queue.json?ref="+BRANCH,token)
    require(file.get("encoding") == "base64" and re.fullmatch(r"[a-f0-9]{40}",file.get("sha","")),"INVALID_BLOB")
    return validate(json.loads(base64.b64decode(file["content"]))),file["sha"]


def verify_comment(c, cid, claim, evidence):
    require(type(evidence) is int and c.get("id") == evidence and c.get("user",{}).get("login") == OWNER
            and c.get("issue_url") == API+"/issues/"+str(ISSUE) and c.get("body") == f"AUTOLOOP_ACK {cid} {claim}", "UNVERIFIED_ACK")


def execute(token, project, cid, operation, claim, evidence=None):
    q,sha = load(token)
    new = transition(q,project,cid,operation,claim,evidence)
    if operation == "ack":
        verify_comment(request("/issues/comments/"+str(evidence),token),cid,claim,evidence)
    encoded = base64.b64encode((json.dumps(new,indent=2)+"\n").encode()).decode()
    request("/contents/queue.json",token,{"branch":BRANCH,"sha":sha,"message":f"test(AL-504): {operation} {cid}","content":encoded})
    observed,_ = load(token)
    require(observed == new,"POST_WRITE_RECONCILIATION_REQUIRED")
    return observed


def reconcile(token):
    """One bounded ACK-only sweep. No claim, execution or new comment."""
    q,_ = load(token)
    pending = [c for c in q["commands"] if c["state"] in ("CLAIMED","UNKNOWN")]
    if not pending:
        return []
    comments = []
    for page in range(1,11):
        batch = request(f"/issues/{ISSUE}/comments?per_page=100&page={page}",token)
        require(isinstance(batch,list) and len(batch)<=100 and all(isinstance(c,dict) for c in batch),"INVALID_COMMENT_PAGE")
        comments.extend(batch)
        if len(batch)<100:
            break
    else:
        raise ValueError("ACK_SCAN_INCOMPLETE")
    plan = []
    for c in pending:
        cid,claim = c["command_id"],c["claim_id"]
        hits = [x for x in comments if isinstance(x.get("body"),str) and x["body"].startswith("AUTOLOOP_ACK "+cid+" ")]
        require(len(hits)<=1,"AMBIGUOUS_ACK")
        if hits:
            evidence = hits[0].get("id")
            verify_comment(hits[0],cid,claim,evidence)
            plan.append((c["project_id"],cid,claim,evidence))
    results = []
    for project,cid,claim,evidence in plan:
        new=execute(token,project,cid,"ack",claim,evidence)
        results.append({"command_id":cid,"revision":new["revision"],"evidence_comment_id":evidence})
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=["show","claim","ack","unknown","reconcile"])
    parser.add_argument("--project",choices=PROJECTS)
    parser.add_argument("--command-id")
    parser.add_argument("--claim-id")
    parser.add_argument("--evidence-id",type=int)
    args=parser.parse_args()
    token=os.environ.get("GITHUB_TOKEN")
    require(bool(token),"GITHUB_TOKEN_REQUIRED")
    if args.operation == "show":
        result=load(token)[0]
    elif args.operation == "reconcile":
        result=reconcile(token)
    else:
        result=execute(token,args.project,args.command_id,args.operation,args.claim_id,args.evidence_id)
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
