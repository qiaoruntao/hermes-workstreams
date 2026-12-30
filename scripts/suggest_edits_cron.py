"""Cron pre-run script: print the Suggest edits prompt for the job's workdir, or skip the run.

Copy to ~/.hermes/scripts/ (cron runs scripts only from there) and attach with --script; the job's
--workdir is the workstream directory.
"""
import json
import sys
from pathlib import Path

HERMES_HOME = Path.home() / ".hermes"
sys.path.insert(0, str(HERMES_HOME / "plugins" / "hermes-workstreams"))

from hermes_workstreams import suggest  # noqa: E402

workstream = Path.cwd()
prompt = suggest.prompt_if_enough_new_cards(workstream)
print(prompt if prompt else json.dumps({"wakeAgent": False}))
