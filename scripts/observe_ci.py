#!/usr/bin/env python3
"""Read-only CI observation / private QA request, no provider or merge."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from autoloop.github_ci import GitHubReadOnly,ObservationRejected,observe
from autoloop.database import create_database_engine,sqlite_url
from autoloop.qa_handoff import prepare

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pr",type=int,required=True)
    parser.add_argument("--run",type=int,required=True)
    parser.add_argument("--db",type=Path)
    parser.add_argument("--task")
    parser.add_argument("--attempt")
    parser.add_argument("--spec",type=Path)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    fields=(args.db,args.task,args.attempt,args.spec,args.output)
    if any(fields) and not all(fields):
        parser.error("QA request requires --db --task --attempt --spec --output together")
    api=GitHubReadOnly(token=os.environ.get("AUTOLOOP_CI_READ_TOKEN"))
    try:
        observation=observe(api,pr_number=args.pr,run_id=args.run)
        if all(fields):
            if not args.db.is_file() or args.db.is_symlink() or not args.spec.is_file() or args.spec.is_symlink() or args.spec.stat().st_size>65536:
                raise ObservationRejected("EXISTING_PRIVATE_DB_AND_SPEC_REQUIRED")
            engine=create_database_engine(sqlite_url(args.db))
            try:
                result=prepare(engine,task_id=args.task,attempt_id=args.attempt,
                    observation=observation,acceptance_spec=args.spec.read_bytes(),output=args.output)
            finally:
                engine.dispose()
        else:
            result=observation.report()
        print(json.dumps(result,indent=2))
        return 0
    except (ObservationRejected,OSError,ValueError,KeyError,TypeError):
        # Do not print raw HTTP data, log content, credentials, or spec text.
        print(json.dumps({"status":"BLOCKED","reason":"OBSERVATION_OR_HANDOFF_NOT_PROVEN"}),file=sys.stderr)
        return 2
    finally:
        api.close()

if __name__=="__main__":
    raise SystemExit(main())
