# AL-514 read-only proof 1

Three fixed synthetic computations only. The workflow token has contents:read; there is no remote writer or owner acceptance here. Only the exact central claim commit may start the first-attempt job. Result publication is a separate coordinator CAS; no task can advance after RESULT without a future reviewed owner handoff. This branch is not batch-2 and not a production queue.
