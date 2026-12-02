"""Disposable browser delivery ledger; NOT canonical task state or QA."""
import argparse
import base64
import copy
import json
import os
import re
import urllib.request

API = "https://api.github.com/repos/Dannymor94/autoLoop"
BRANCH = "smoke/al-503-queue"
OWNER = "Dannymor94"
ISSUE = 11
IDS = [f"SMOKE-DYN-{i:03d}" for i in range(1, 6)]
PROFILES = {"al503": (BRANCH, ISSUE, tuple(IDS)),
            "al508": ("smoke/al-508-queue", 13, ("SMOKE-UX-001", "SMOKE-UX-002"))}
FIELDS = {"command_id", "project_id", "session_generation", "depends_on",
          "state", "claim_id", "evidence_comment_id"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(q, profile="al503"):
    _, _, ids = PROFILES[profile]
    require(isinstance(q, dict) and set(q) == {"schema", "revision", "commands"},
            "INVALID_QUEUE")
    require(type(q["schema"]) is int and q["schema"] == 1 and
            type(q["revision"]) is int and 0 <= q["revision"] <= 100,
            "INVALID_REVISION")
    commands = q["commands"]
    require(isinstance(commands, list) and len(commands) == len(ids), "INVALID_COUNT")
    prior = True
    claims, evidence = set(), set()
    for i, c in enumerate(commands):
        require(isinstance(c, dict) and set(c) == FIELDS and c["command_id"] == ids[i]
                and c["project_id"] == "autoLoop" and type(c["session_generation"]) is int
                and c["session_generation"] == 1
                and c["depends_on"] == (ids[i-1] if i else None), "INVALID_IDENTITY")
        s, claim, ev = c["state"], c["claim_id"], c["evidence_comment_id"]
        require(s in (("READY", "CLAIMED", "UNKNOWN", "ACKED") if prior else ("WAITING",)), "INVALID_SEQUENCE")
        if s in ("CLAIMED", "UNKNOWN", "ACKED"):
            require(isinstance(claim, str) and re.fullmatch(r"[a-z0-9-]{16,64}", claim)
                    and claim not in claims, "INVALID_CLAIM")
            claims.add(claim)
        else:
            require(claim is None, "UNEXPECTED_CLAIM")
        if s == "ACKED":
            require(type(ev) is int and 0 < ev <= 9007199254740991 and ev not in evidence, "INVALID_EVIDENCE")
            evidence.add(ev)
        else:
            require(ev is None, "UNEXPECTED_EVIDENCE")
        prior = s == "ACKED"
    return q


def transition(q, operation, command_id, claim_id, evidence_id=None, *, profile="al503"):
    """Pure transition. Caller must CAS the returned snapshot before side effects."""
    validate(q, profile)
    _, _, ids = PROFILES[profile]
    result = copy.deepcopy(q)
    require(command_id in ids, "UNKNOWN_COMMAND")
    c = result["commands"][ids.index(command_id)]
    if operation == "claim":
        require(c["state"] == "READY", "NOT_READY")
        c.update(state="CLAIMED", claim_id=claim_id)
    elif operation in ("ack", "unknown"):
        require(c["state"] in (("CLAIMED", "UNKNOWN") if operation == "ack" else ("CLAIMED",))
                and c["claim_id"] == claim_id, "CLAIM_MISMATCH")
        if operation == "unknown":
            c["state"] = "UNKNOWN"
        else:
            c.update(state="ACKED", evidence_comment_id=evidence_id)
            i = ids.index(command_id)
            if i+1 < len(ids):
                result["commands"][i+1]["state"] = "READY"
    else:
        raise ValueError("UNKNOWN_OPERATION")
    result["revision"] += 1
    return validate(result, profile)


def request(path, token, body=None):
    """Fixed repository API only; no redirects, retries or token output."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    headers = {"Accept":"application/vnd.github+json","Authorization":"Bearer "+token,
               "X-GitHub-Api-Version":"2022-11-28","Cache-Control":"no-cache"}
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API+path, data=data, headers=headers,
                                 method="GET" if data is None else "PUT")
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=15) as response:
        return json.load(response)


def load(token, profile="al503"):
    branch, _, _ = PROFILES[profile]
    file = request("/contents/queue.json?ref="+branch, token)
    require(file.get("encoding") == "base64" and re.fullmatch(r"[a-f0-9]{40}", file.get("sha","")), "BAD_BLOB")
    return validate(json.loads(base64.b64decode(file["content"])), profile), file["sha"]


def verify_comment(comment, command_id, claim_id, evidence_id, profile="al503"):
    _, issue, _ = PROFILES[profile]
    require(comment.get("id") == evidence_id and comment.get("user",{}).get("login") == OWNER
            and comment.get("issue_url") == API+"/issues/"+str(issue)
            and comment.get("body") == f"AUTOLOOP_ACK {command_id} {claim_id}", "UNVERIFIED_ACK")


def execute(token, operation, command_id, claim_id, evidence_id=None, *, profile="al503"):
    branch, _, _ = PROFILES[profile]
    q, sha = load(token, profile)
    if operation == "ack":
        require(type(evidence_id) is int and evidence_id > 0, "EVIDENCE_REQUIRED")
        verify_comment(request("/issues/comments/"+str(evidence_id), token),
                       command_id, claim_id, evidence_id, profile)
    new = transition(q, operation, command_id, claim_id, evidence_id, profile=profile)
    payload = base64.b64encode((json.dumps(new, indent=2)+"\n").encode()).decode()
    # GitHub contents API uses the old blob SHA as compare-and-swap.
    # Any conflict/timeout propagates; do not blindly retry or execute.
    request("/contents/queue.json", token, {"branch":branch,"sha":sha,
            "message":f"test({profile.upper()}): {operation} {command_id}","content":payload})
    # Never report success without reconciling the exact committed snapshot.
    observed, _ = load(token, profile)
    require(observed == new, "POST_WRITE_RECONCILIATION_REQUIRED")
    return new



def reconcile(token, *, profile="al508"):
    """One bounded, ACK-only pass. Never claims, executes, posts or retries."""
    q, _ = load(token, profile)
    _, issue, _ = PROFILES[profile]
    active = next((c for c in q["commands"] if c["state"] in ("CLAIMED", "UNKNOWN")), None)
    if active is None:
        return {"result": "NO_PENDING_ACK", "revision": q["revision"]}
    cid, claim = active["command_id"], active["claim_id"]
    matching = []
    # Bound scan and require full pagination. No write on incomplete evidence.
    for page in range(1, 11):
        comments = request(f"/issues/{issue}/comments?per_page=100&page={page}", token)
        require(isinstance(comments, list) and len(comments) <= 100, "BAD_COMMENT_PAGE")
        for comment in comments:
            require(isinstance(comment, dict), "BAD_COMMENT")
            body = comment.get("body")
            if isinstance(body, str) and body.startswith(f"AUTOLOOP_ACK {cid} "):
                matching.append(comment)
        if len(comments) < 100:
            break
    else:
        raise ValueError("ACK_SCAN_INCOMPLETE")
    if not matching:
        return {"result": "WAITING_FOR_ACK", "revision": q["revision"], "command_id": cid}
    require(len(matching) == 1, "AMBIGUOUS_ACK")
    evidence = matching[0].get("id")
    require(type(evidence) is int and evidence > 0, "BAD_ACK_ID")
    verify_comment(matching[0], cid, claim, evidence, profile)
    # execute() re-reads queue and comment; CAS protects against another writer.
    new = execute(token, "ack", cid, claim, evidence, profile=profile)
    return {"result": "ACK_RECONCILED", "revision": new["revision"], "command_id": cid,
            "evidence_comment_id": evidence}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=["show","claim","ack","unknown","reconcile"])
    p.add_argument("--profile", choices=sorted(PROFILES), default="al503")
    p.add_argument("--command-id")
    p.add_argument("--claim-id")
    p.add_argument("--evidence-id", type=int)
    a = p.parse_args()
    token = os.environ.get("GITHUB_TOKEN")
    require(bool(token), "GITHUB_TOKEN_REQUIRED")
    if a.operation == "reconcile":
        q = reconcile(token, profile=a.profile)
    else:
        q = load(token, a.profile)[0] if a.operation == "show" else execute(token,a.operation,a.command_id,a.claim_id,a.evidence_id,profile=a.profile)
    print(json.dumps(q, indent=2))


if __name__ == "__main__":
    main()
