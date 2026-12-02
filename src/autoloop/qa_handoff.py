"""Prepare a private immutable QA request; never run or authorize QA."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
from pathlib import Path
import uuid

from sqlalchemy.orm import Session

from autoloop.durable_offline_runner import exclusive_file
from autoloop.evidence import canonical_json,sha256_canonical
from autoloop.github_ci import REPO,CIObservation,ObservationRejected,require
from autoloop.models import Project,Task,Attempt,Lease


def prepare(engine,*,task_id,attempt_id,observation:CIObservation,acceptance_spec:bytes,output:Path):
    require(type(observation) is CIObservation and observation.repository==REPO,"CI_OBSERVATION_REQUIRED")
    require(isinstance(acceptance_spec,bytes) and 0<len(acceptance_spec)<=65536,"ACCEPTANCE_SPEC_REQUIRED")
    spec_hash=hashlib.sha256(acceptance_spec).hexdigest()
    with Session(engine) as session:
        task=session.get(Task,task_id)
        attempt=session.get(Attempt,attempt_id)
        lease=session.get(Lease,task_id)
        require(task is not None and task.state=="VERIFYING" and task.current_attempt_id==attempt_id
                and attempt is not None and attempt.task_id==task_id and attempt.status=="COMPLETED"
                and attempt.outcome_hash and lease is not None and lease.worker_id is None
                and lease.fencing_token==attempt.fencing_token,"TASK_NOT_READY_FOR_QA")
        project=session.get(Project,task.project_id)
        require(project is not None and project.repo_url in ("https://github.com/"+REPO,"https://github.com/"+REPO+".git"),"PROJECT_REPOSITORY_NOT_BOUND")
        require(task.acceptance_spec_hash==spec_hash,"ACCEPTANCE_SPEC_CHANGED")
        # No claim that a process artifact belongs to this CI tree. The
        # independent verifier must prove that mapping before any verdict.
        packet={"schema":1,"status":"QA_REQUEST_ONLY","qa_request_id":str(uuid.uuid4()),
                "project_id":task.project_id,"task_id":task.id,"attempt_id":attempt.id,
                "fencing_token":attempt.fencing_token,"attempt_artifact_hash":attempt.outcome_hash,
                "acceptance_spec_hash":spec_hash,"acceptance_spec":acceptance_spec.decode("utf-8"),
                "ci":observation.report(),"developer_worker_id":attempt.worker_id,
                "required_isolation":["fresh_context","read_only_tested_tree","no_push_or_merge_credentials",
                                     "no_developer_reasoning","independent_identity"],
                "required_evidence":["attempt_artifact_to_tested_tree_mapping","actual_suite_and_toolchain",
                                     "current_head_base_tree","independent_verdict"],
                "acceptance_authorized":False,"repair_authorized":False,"merge_authorized":False}
    packet["request_hash"]=sha256_canonical(packet)
    require(not output.parent.is_symlink() and output.parent.is_dir()
            and output.parent.stat().st_mode & 0o077==0,"PRIVATE_OUTPUT_DIRECTORY_REQUIRED")
    exclusive_file(output,canonical_json(packet)+b"\n")
    return {"qa_request_id":packet["qa_request_id"],"request_hash":packet["request_hash"],"status":"QA_REQUEST_ONLY"}
