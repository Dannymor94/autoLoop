"""Fixed, side-effect-free cloud execution. No API/token/network writes."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

REPO = "Dannymor94/autoLoop"
BRANCH = "refs/heads/smoke/al514-readonly-proof-1"
EPOCH = "al514-ro-proof-1"
PROJECTS = ["autoLoop", "demo-A", "demo-B"]
def require(ok):
    if not ok:
        raise ValueError("INVALID_FIXED_PROOF")
def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
def main():
    e = os.environ
    require(e.get("GITHUB_ACTIONS") == "true" and e.get("GITHUB_REPOSITORY") == REPO)
    require(e.get("GITHUB_REF") == BRANCH and e.get("GITHUB_EVENT_NAME") == "push")
    require(e.get("GITHUB_ACTOR_ID") == "129791508" and e.get("GITHUB_ACTOR") == "Dannymor94")
    require(e.get("GITHUB_RUN_ATTEMPT") == "1")
    commit = e["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}", commit) is not None)
    event = json.loads(Path(e["GITHUB_EVENT_PATH"]).read_text())
    require(event["repository"]["full_name"] == REPO and event["sender"]["id"] == 129791508)
    require(event["ref"] == BRANCH and event["after"] == commit and event["forced"] is False and event["deleted"] is False)
    q = json.loads(Path("ledger.json").read_text())
    require(set(q) == {"schema", "epoch", "revision", "state", "base_commit", "tasks"})
    require(q["schema"] == 1 and q["epoch"] == EPOCH and q["revision"] == 2 and q["state"] == "CLAIMED")
    base = q["base_commit"]
    require(re.fullmatch(r"[a-f0-9]{40}", base) is not None and event["before"] == base)
    require(event["head_commit"]["message"] == "AL514 READONLY CLAIM " + EPOCH)
    require(subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip() == commit)
    expected = [{"project":p,"round":1,"claim_id":f"{EPOCH}:{p}:1:{base}","state":"CLAIMED"} for p in PROJECTS]
    require(q["tasks"] == expected)
    results = []
    for task in expected:
        value = {"check":"triangular-sum","project":task["project"],"round":1,"value":sum(range(1,2))}
        results.append({"claim_id":task["claim_id"],"result":value,"sha256":hashlib.sha256(canonical(value).encode()).hexdigest()})
    run = int(e["GITHUB_RUN_ID"])
    require(run > 0)
    print("AL514_READONLY_RESULT " + canonical({"epoch":EPOCH,"input_commit":commit,"run_id":run,"run_attempt":1,"results":results}),flush=True)
if __name__ == "__main__":
    main()
