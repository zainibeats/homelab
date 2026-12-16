# Evals

A small task set that decides model swaps with numbers instead of impressions. Each task is a folder with `brief.md` (exactly what Claude would send pi) and `check.sh` (exits 0 on pass).

## Running

Inside the supervisor container:

```bash
evals/run.sh            # all tasks
evals/run.sh 01-env-var # one task
```

For each task, [`run.sh`](./run.sh) creates a fresh worktree from `main`, runs `pi -p "$(cat brief.md)"` in it, runs `check.sh`, and logs the result to `EVAL_LOG_DIR`. It prints one row for [`results.md`](./results.md).

## Adding a task

Draw tasks from real work: add a Compose service, fix a lint error, update a version pin, write a runbook section. Aim for 5–10. A brief names the exact files to edit and says "do not change anything else"; the check tests the result, not pi's wording.

## Swapping the model

1. Load the new model in Studio and point pi's live `models.json` and `settings.json` at its id.
2. Run the full set and add a row to `results.md`.
3. Open a PR that updates [`pi/models.example.json`](../pi/models.example.json), with the numbers in its description. Merge only if it beats the current baseline.

pi and Claude don't change during a swap. In daily use, also watch Claude usage per task, pi's first-try pass rate, wall time per task and review rounds per PR.
