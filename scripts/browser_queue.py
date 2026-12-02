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
FIELDS = {"command_id", "project_id", "session_generation", "depends_on",
          "state", "claim_id", "evidence_comment_id"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(q):
    require(isinstance(q, dict) and set(q) == {"schema", "revision", "commands"},
            "INVALID_QUEUE")
    require(type(q["schema"]) is int and q["schema"] == 1 and
            type(q["revision"]) is int and 0 <= q["revision"] <= 100,
            "INVALID_REVISION")
    commands = q["commands"]
    require(isinstance(commands, list) and len(commands) == len(IDS), "INVALID_COUNT")
    prior = True
    claims, evidence = set(), set()
    for i, c in enumerate(commands):
        require(isinstance(c, dict) and set(c) == FIELDS and c["command_id"] == IDS[i]
                and c["project_id"] == "autoLoop" and type(c["session_generation"]) is int
                and c["session_generation"] == 1
                and c["depends_on"] == (IDS[i-1] if i else None), "INVALID_IDENTITY")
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


def transition(q, operation, command_id, claim_id, evidence_id=None):
    """Pure transition. Caller must CAS the returned snapshot before side effects."""
    validate(q)
    result = copy.deepcopy(q)
    require(command_id in IDS, "UNKNOWN_COMMAND")
    c = result["commands"][IDS.index(command_id)]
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
            i = IDS.index(command_id)
            if i+1 < len(IDS):
                result["commands"][i+1]["state"] = "READY"
    else:
        raise ValueError("UNKNOWN_OPERATION")
    result["revision"] += 1
    return validate(result)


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


def load(token):
    file = request("/contents/queue.json?ref="+BRANCH, token)
    require(file.get("encoding") == "base64" and re.fullmatch(r"[a-f0-9]{40}", file.get("sha","")), "BAD_BLOB")
    return validate(json.loads(base64.b64decode(file["content"]))), file["sha"]


def verify_comment(comment, command_id, claim_id, evidence_id):
    require(comment.get("id") == evidence_id and comment.get("user",{}).get("login") == OWNER
            and comment.get("issue_url") == API+"/issues/"+str(ISSUE)
            and comment.get("body") == f"AUTOLOOP_ACK {command_id} {claim_id}", "UNVERIFIED_ACK")


def execute(token, operation, command_id, claim_id, evidence_id=None):
    q, sha = load(token)
    if operation == "ack":
        require(type(evidence_id) is int and evidence_id > 0, "EVIDENCE_REQUIRED")
        verify_comment(request("/issues/comments/"+str(evidence_id), token),
                       command_id, claim_id, evidence_id)
    new = transition(q, operation, command_id, claim_id, evidence_id)
    payload = base64.b64encode((json.dumps(new, indent=2)+"\n").encode()).decode()
    # GitHub contents API uses the old blob SHA as compare-and-swap.
    # Any conflict/timeout propagates; do not blindly retry or execute.
    request("/contents/queue.json", token, {"branch":BRANCH,"sha":sha,
            "message":f"test(AL-503): {operation} {command_id}","content":payload})
    return new


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=["show","claim","ack","unknown"])
    p.add_argument("--command-id")
    p.add_argument("--claim-id")
    p.add_argument("--evidence-id", type=int)
    a = p.parse_args()
    token = os.environ.get("GITHUB_TOKEN")
    require(bool(token), "GITHUB_TOKEN_REQUIRED")
    q = load(token)[0] if a.operation == "show" else execute(token,a.operation,a.command_id,a.claim_id,a.evidence_id)
    print(json.dumps(q, indent=2))


if __name__ == "__main__":
    main()
