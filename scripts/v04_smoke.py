"""Isolated AL-510/503C Actions smoke. Never executes tasks or posts ACKs."""
import base64
import concurrent.futures
import json
import os
import re
import threading
import urllib.error
from browser_queue import request, require, API, OWNER

RACE_BRANCH = "smoke/al-510-cas"
ACK_BRANCH = "smoke/al-503c-reconcile"
CID = "SMOKE-ACTIONS-001"
ISSUE = 17
OWNER_ID = 129791508


def load(token, branch, path, validator, transport=request):
    result = transport("/contents/" + path + "?ref=" + branch, token)
    require(result.get("encoding") == "base64" and re.fullmatch(r"[a-f0-9]{40}", result.get("sha", "")), "BAD_BLOB")
    q = json.loads(base64.b64decode(result["content"]))
    validator(q)
    return q, result["sha"]


def put(token, branch, path, sha, q, transport=request):
    require((branch, path) in ((RACE_BRANCH, "race-probe.json"), (ACK_BRANCH, "queue.json")), "UNSAFE_TARGET")
    body = {"branch": branch, "sha": sha, "message": "test(v0.4): isolated fixture CAS",
            "content": base64.b64encode((json.dumps(q, indent=2) + "\n").encode()).decode()}
    return transport("/contents/" + path, token, body)


def race_valid(q):
    require(isinstance(q, dict) and set(q) == {"schema", "fixture", "revision", "winner"} and type(q["schema"]) is int and q["schema"] == 1
            and q["fixture"] == "AL-510-RACE" and type(q["revision"]) is int
            and ((q["revision"] == 0 and q["winner"] is None) or (q["revision"] == 1 and q["winner"] in ("A", "B"))), "INVALID_RACE")


def race(token, transport=request):
    q, sha = load(token, RACE_BRANCH, "race-probe.json", race_valid, transport)
    if q["revision"] == 1:
        return {"result": "ALREADY_COMPLETED", "winner": q["winner"]}
    barrier = threading.Barrier(2, timeout=10)
    def contender(name):
        barrier.wait()
        try:
            put(token, RACE_BRANCH, "race-probe.json", sha, {**q, "revision": 1, "winner": name}, transport)
            return name, "ACCEPTED"
        except urllib.error.HTTPError as error:
            if error.code == 409:
                return name, "CONFLICT"
            raise
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(contender, ("A", "B")))
    require(sorted(status for _, status in results) == ["ACCEPTED", "CONFLICT"], "CAS_RACE_NOT_PROVEN")
    winner = next(name for name, status in results if status == "ACCEPTED")
    after, blob = load(token, RACE_BRANCH, "race-probe.json", race_valid, transport)
    require(after == {**q, "revision": 1, "winner": winner}, "RACE_REREAD_MISMATCH")
    return {"result": "PASS", "contenders": results, "winner": winner, "blob": blob}


def ack_valid(q):
    require(isinstance(q, dict) and set(q) == {"schema","fixture","revision","command_id","state","claim_id","evidence_comment_id"}
            and type(q["schema"]) is int and q["schema"] == 1 and q["fixture"] == "AL-503C" and q["command_id"] == CID
            and type(q["revision"]) is int, "INVALID_ACK_FIXTURE")
    state, rev, claim, evidence = q["state"], q["revision"], q["claim_id"], q["evidence_comment_id"]
    if state == "READY":
        require(rev == 0 and claim is None and evidence is None, "INVALID_READY")
    elif state in ("CLAIMED", "UNKNOWN", "ACKED"):
        require(isinstance(claim, str) and re.fullmatch(r"[a-z0-9-]{16,64}", claim), "INVALID_CLAIM")
        if state == "ACKED":
            require(rev in (2, 3) and type(evidence) is int and 0 < evidence <= 9007199254740991, "INVALID_ACK")
        else:
            require(rev == (1 if state == "CLAIMED" else 2) and evidence is None, "INVALID_PENDING")
    else:
        raise ValueError("INVALID_STATE")


def matching_ack(token, q, transport=request):
    hits = []
    for page in range(1, 11):
        batch = transport(f"/issues/{ISSUE}/comments?per_page=100&page={page}", token)
        require(isinstance(batch, list) and len(batch) <= 100 and all(isinstance(c, dict) for c in batch), "INVALID_COMMENT_PAGE")
        hits.extend(c for c in batch if isinstance(c.get("body"), str) and c["body"].startswith("AUTOLOOP_ACK " + CID + " "))
        if len(batch) < 100:
            break
    else:
        raise ValueError("ACK_SCAN_INCOMPLETE")
    require(len(hits) <= 1, "AMBIGUOUS_ACK")
    if not hits:
        return None
    c = hits[0]
    evidence = c.get("id")
    require(type(evidence) is int and evidence > 0, "BAD_EVIDENCE")
    exact = transport("/issues/comments/" + str(evidence), token)
    for comment in (c, exact):
        require(comment.get("id") == evidence and comment.get("user", {}).get("login") == OWNER
                and comment.get("user", {}).get("id") == OWNER_ID and comment.get("issue_url") == API + "/issues/" + str(ISSUE)
                and comment.get("body") == f"AUTOLOOP_ACK {CID} {q['claim_id']}", "UNVERIFIED_ACK")
    return evidence


def reconcile(token, transport=request):
    q, sha = load(token, ACK_BRANCH, "queue.json", ack_valid, transport)
    if q["state"] == "READY":
        return {"result": "NO_CLAIM", "revision": q["revision"]}
    evidence = matching_ack(token, q, transport)
    if q["state"] == "ACKED":
        require(evidence == q["evidence_comment_id"], "ACK_EVIDENCE_CHANGED")
        return {"result": "ALREADY_ACKED", "revision": q["revision"], "evidence": evidence}
    if evidence is None:
        return {"result": "WAITING_ACK", "revision": q["revision"]}
    new = {**q, "state": "ACKED", "revision": q["revision"] + 1, "evidence_comment_id": evidence}
    ack_valid(new)
    # A rejected or ambiguous write never authorizes execution or triggers a retry.
    # A later independent sweep re-reads both ledger and evidence.
    put(token, ACK_BRANCH, "queue.json", sha, new, transport)
    observed, blob = load(token, ACK_BRANCH, "queue.json", ack_valid, transport)
    require(observed == new, "POST_WRITE_RECONCILIATION_REQUIRED")
    return {"result": "ACK_RECONCILED", "revision": observed["revision"], "evidence": evidence, "blob": blob}


def main():
    require(os.environ.get("GITHUB_REPOSITORY") == "Dannymor94/autoLoop", "WRONG_REPOSITORY")
    require(os.environ.get("GITHUB_REF") == "refs/heads/feat/al-510-dispatcher-v040", "WRONG_REF")
    require(os.environ.get("GITHUB_ACTOR") == OWNER and os.environ.get("GITHUB_ACTOR_ID") == str(OWNER_ID), "WRONG_ACTOR")
    require(os.environ.get("GITHUB_EVENT_NAME") in ("push", "workflow_dispatch"), "WRONG_EVENT")
    token = os.environ.get("GITHUB_TOKEN")
    require(bool(token), "TOKEN_REQUIRED")
    results = {"race": race(token), "reconcile": reconcile(token)}
    print(json.dumps(results, indent=2))
    require(results["reconcile"]["result"] in ("ACK_RECONCILED", "ALREADY_ACKED"), "ACK_SMOKE_NOT_COMPLETE")
    # ALREADY_COMPLETED is recovery evidence, not proof of a new race.


if __name__ == "__main__":
    main()
