"""Read-only, deliberately scoped GitHub CI observation.

A successful observation is NOT CIProof or QAProof: the existing workflow lacks
a fully pinned runtime/toolchain and independently attested execution.
Never calls GitHub writes, launches agents or changes task state.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, asdict
import hashlib
import json
import re
from urllib.parse import urlsplit

import httpx

from autoloop.evidence import sha256_canonical

REPO = "Dannymor94/autoLoop"
REPO_ID = 1464553691
WORKFLOW_ID = 424234982
WORKFLOW = ".github/workflows/contracts-check.yml"
WORKFLOW_BLOB = "78c092f3e7b5667b5a31c92fc9a6cea11d4c39de"
STEPS = ("Checkout","Python","Install contract tooling","Validate normative contract invariants",
         "Fail on generated instruction drift","Check contract tests",
         "Check disposable pilot mock harness (no external effects)")
COMMANDS = ("python -m pip install -r requirements-dev.txt","python scripts/validate_contracts.py",
            "python scripts/generate_agent_docs.py --check","python -m unittest discover -s tests -v",
            "cd pilot/fixture && python -m unittest discover -s harness_tests -v")
SHA = re.compile(r"[a-f0-9]{40}")
MAX_BODY = 8 * 1024 * 1024


class ObservationRejected(RuntimeError):
    pass


def require(ok, reason):
    if not ok:
        raise ObservationRejected(reason)


def number(n):
    require(type(n) is int and n > 0, "INVALID_NUMERIC_ID")
    return n


def sha(s):
    require(isinstance(s,str) and SHA.fullmatch(s), "INVALID_GIT_SHA")
    return s


class GitHubReadOnly:
    """GET-only transport; never forwards the API token to a log download host."""
    def __init__(self, token=None):
        headers={"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"}
        if token:
            headers["Authorization"]="Bearer "+token
        self.client=httpx.Client(headers=headers,timeout=20,follow_redirects=False,trust_env=False)

    def close(self):
        self.client.close()

    @staticmethod
    def _body(response):
        require(response.status_code==200,"GITHUB_HTTP_"+str(response.status_code))
        data=bytearray()
        for chunk in response.iter_bytes():
            data.extend(chunk)
            require(len(data)<=MAX_BODY,"GITHUB_RESPONSE_TOO_LARGE")
        return bytes(data)

    def json(self,path):
        require(path.startswith("/") and not path.startswith("//") and not any(c in path for c in ("#","\\","\r","\n")), "INVALID_API_PATH")
        try:
            with self.client.stream("GET","https://api.github.com/repos/"+REPO+path) as r:
                return json.loads(self._body(r))
        except (httpx.HTTPError,ValueError) as exc:
            raise ObservationRejected("GITHUB_READ_UNAVAILABLE") from exc

    def logs(self,job):
        path="/actions/jobs/"+str(number(job))+"/logs"
        try:
            with self.client.stream("GET","https://api.github.com/repos/"+REPO+path) as r:
                if r.status_code==200:
                    return self._body(r).decode("utf-8")
                require(r.status_code in (302,303,307,308),"GITHUB_LOGS_UNAVAILABLE")
                target=r.headers.get("location","")
            u=urlsplit(target)
            host=u.hostname or ""
            require(u.scheme=="https" and u.username is None and u.password is None and u.port in (None,443)
                    and (host.endswith(".blob.core.windows.net") or host.endswith(".actions.githubusercontent.com")),
                    "UNTRUSTED_LOG_REDIRECT")
            with httpx.Client(timeout=20,follow_redirects=False,trust_env=False) as download:
                with download.stream("GET",target) as r:
                    return self._body(r).decode("utf-8")
        except (httpx.HTTPError,ValueError) as exc:
            raise ObservationRejected("GITHUB_LOG_READ_UNAVAILABLE") from exc


def file_at(api,path,commit):
    obj=api.json("/contents/"+path+"?ref="+sha(commit))
    require(isinstance(obj,dict) and obj.get("type")=="file" and obj.get("encoding")=="base64",
            "GITHUB_FILE_UNAVAILABLE")
    try:
        raw=base64.b64decode("".join(obj["content"].split()),validate=True)
    except (ValueError,TypeError,KeyError) as exc:
        raise ObservationRejected("BAD_GITHUB_BLOB") from exc
    oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    require(obj.get("sha")==oid,"GITHUB_BLOB_MISMATCH")
    return oid,hashlib.sha256(raw).hexdigest()


def pr_identity(pr,number_):
    require(pr.get("number")==number_ and pr.get("state")=="open" and pr.get("merged") is False,
            "PR_NOT_OPEN")
    for key in ("head","base"):
        require(pr[key]["repo"]["id"]==REPO_ID and pr[key]["repo"]["full_name"]==REPO,"WRONG_PR_REPOSITORY")
    return sha(pr["head"]["sha"]),sha(pr["base"]["sha"]),sha(pr["merge_commit_sha"])


def run_identity(run,run_id,pr_number,head,base):
    require(run.get("id")==run_id and run.get("repository",{}).get("id")==REPO_ID
            and run.get("head_repository",{}).get("id")==REPO_ID and run.get("event")=="pull_request"
            and run.get("workflow_id")==WORKFLOW_ID and run.get("path")==WORKFLOW
            and run.get("head_sha")==head,"WRONG_CI_RUN")
    prs=run.get("pull_requests",[])
    require(len(prs)==1 and prs[0].get("number")==pr_number
            and prs[0]["head"]["sha"]==head and prs[0]["base"]["sha"]==base
            and prs[0]["head"]["repo"]["id"]==REPO_ID and prs[0]["base"]["repo"]["id"]==REPO_ID,
            "CI_PR_IDENTITY_MISMATCH")
    require(run.get("status")=="completed" and run.get("conclusion")=="success","CI_NOT_SUCCESSFUL")
    return number(run.get("run_attempt"))


def checkout_evidence(log):
    # Only the checkout/setup portion of the runner log; do not parse later
    # agent-controlled test stdout as evidence. This is observation, not an
    # independent signed execution attestation.
    lines=[re.sub(r"^\d{4}-\d\d-\d\dT\S+Z ","",line) for line in log.splitlines()]
    boundary=next((i for i,line in enumerate(lines) if line=="##[group]Run "+COMMANDS[0]),None)
    require(boundary is not None,"CI_SETUP_BOUNDARY_MISSING")
    setup=lines[:boundary]
    candidates=[setup[i+1] for i,line in enumerate(setup[:-1])
                if line=="[command]/usr/bin/git log -1 --format=%H"]
    versions=[m.group(1) for line in setup if (m:=re.fullmatch(r"Successfully set up CPython \((3\.12\.\d+)\)",line))]
    require(len(candidates)==1 and len(versions)==1,"CI_SETUP_EVIDENCE_AMBIGUOUS")
    return sha(candidates[0]),versions[0]


@dataclass(frozen=True)
class CIObservation:
    repository: str
    pr_number: int
    run_id: int
    run_attempt: int
    job_id: int
    head_sha: str
    base_sha: str
    tested_commit_sha: str
    tested_tree_sha: str
    workflow_blob: str
    workflow_sha256: str
    requirements_sha256: str
    python_version: str
    log_sha256: str

    def report(self):
        return {"schema":1,"status":"OBSERVED_CI_SUCCESS","evidence":asdict(self),
                "observation_hash":sha256_canonical(asdict(self)),
                "required_steps":list(STEPS),"check_commands":list(COMMANDS),
                "acceptance_authorized":False,
                "limitations":["mutable_action_tags","incomplete_transitive_dependency_lock",
                               "no_independent_qa_attestation","no_signed_runtime_provenance"]}


def observe(api,*,pr_number,run_id):
    p=number(pr_number);r=number(run_id)
    prpath="/pulls/"+str(p);runpath="/actions/runs/"+str(r)
    head,base,merge=pr_identity(api.json(prpath),p)
    attempt=run_identity(api.json(runpath),r,p,head,base)
    data=api.json(runpath+"/attempts/"+str(attempt)+"/jobs?per_page=100")
    jobs=data.get("jobs",[])
    require(data.get("total_count")==1 and len(jobs)==1,"CI_JOB_SET_MISMATCH")
    job=jobs[0]
    require(job.get("name")=="check" and job.get("run_id")==r and job.get("run_attempt")==attempt
            and job.get("head_sha")==head and job.get("status")=="completed"
            and job.get("conclusion")=="success","CI_JOB_NOT_SUCCESSFUL")
    steps=job.get("steps",[])
    seen=[s for s in steps if s.get("name") in STEPS]
    require(tuple(s["name"] for s in seen)==STEPS and all(s.get("status")=="completed" and s.get("conclusion")=="success" for s in seen),"CI_REQUIRED_STEP_MISSING")
    job_id=number(job.get("id"))
    log=api.logs(job_id)
    commit,python=checkout_evidence(log)
    require(commit==merge,"CI_TESTED_COMMIT_STALE")
    git=api.json("/git/commits/"+commit)
    require(git.get("sha")==commit and [x["sha"] for x in git.get("parents",[])]==[base,head],"CI_MERGE_PARENTS_MISMATCH")
    tree=sha(git["tree"]["sha"])
    workflow,digest=file_at(api,WORKFLOW,commit)
    require(workflow==WORKFLOW_BLOB and file_at(api,WORKFLOW,base)[0]==WORKFLOW_BLOB,"UNTRUSTED_WORKFLOW")
    _,requirements=file_at(api,"requirements-dev.txt",commit)
    require(pr_identity(api.json(prpath),p)==(head,base,merge),"PR_CHANGED_DURING_OBSERVATION")
    require(run_identity(api.json(runpath),r,p,head,base)==attempt,"RUN_CHANGED_DURING_OBSERVATION")
    return CIObservation(REPO,p,r,attempt,job_id,head,base,commit,tree,workflow,digest,requirements,python,
                         hashlib.sha256(log.encode("utf-8")).hexdigest())
