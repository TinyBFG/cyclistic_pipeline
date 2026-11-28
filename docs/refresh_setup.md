# Local recurring dataset refresh

The refresh command checks the most recent 12 published Divvy months and
compares their source identity with the managed raw snapshot. It also checks
the last successful receipt against the current snapshot manifest and the
activity CSV. When both match, it skips downloads and analysis. A changed
source, missing receipt, or edited BI CSV triggers rebuild on the next run.
The receipt is written after a successful managed run. A cached run that
writes to the same output workspace invalidates it. Maintainers should bump
`REFRESH_EXPORT_VERSION` in `main.py` when a released change alters the
analytical output contract so existing workspaces rebuild on their next run.

## Check eligibility

From the checkout, using the project's virtual environment:

```powershell
pwsh -NoProfile -File scripts/refresh.ps1 -PythonPath .venv/Scripts/python.exe -CheckOnly
```

The check contacts the official source, checks local state and reports whether
refresh is required. A recovery marker makes the result `Refresh required`.
The check writes status and lock metadata in the refresh workspace. It leaves
existing data and BI exports in place.

## Run and schedule after review

Use the same command without `-CheckOnly` after the reviewed changes are
merged and the local checkout is on `main`. The default workspace is
`data/staging/recurring_refresh`, under a Git-ignored directory. Use
`-Workspace` to point to a local directory with adequate storage. Use this
same workspace for manual refreshes and tests that must coordinate with it.
The first successful run can download all eligible months. Close resource-heavy
apps and avoid starting a full-dataset benchmark while refresh is active.

After one-time owner approval, create a Windows Task Scheduler task with
an action that runs PowerShell 7. Set the start directory to the checkout,
and use absolute paths for the script and virtual-environment interpreter.
Reuse the manual command arguments without `-CheckOnly`. Begin with a
monthly trigger on a day when the machine is normally available. Change the
trigger in Task Scheduler if publications are consistently missed. Enable
the missed-start option if appropriate and select **Do not start a new
instance** for overlapping triggers.

## Logs, recovery and removal

- Read `<workspace>/.refresh/last-run.log` for status, stage errors and the
  exit code. The helper retains the latest attempt.
- The pipeline lock rejects concurrent runs targeting the same workspace.
  Acquisition validation and snapshot rollback protect the previous raw
  snapshot when replacement fails.
- After a failed run, resolve the logged problem and rerun. A failed rebuild
  has no success receipt for the new artifacts. Consume the newly generated
  outputs after a successful run.
- Pause with a `<workspace>/.refresh/paused` marker or disable the Windows
  task. Remove the marker or enable the task to resume.
- Remove the Windows task through Task Scheduler. Keep the workspace if you
  need its current inputs and BI exports. The development scheduler is
  independent of this refresh task.
