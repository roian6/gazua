import json
import os
from pathlib import Path
import subprocess
import textwrap

import pytest


def keepalive_workflow():
    path = Path(".github/workflows/keepalive.yml")
    assert path.is_file(), "Scheduled workflows need a non-transactional keepalive"
    return path.read_text(encoding="utf-8")


def test_buy_workflow_runs_on_friday_before_draw_day():
    workflow = Path(".github/workflows/action.yml").read_text(encoding="utf-8")

    assert 'cron: "50 23 * * 4"' in workflow
    assert workflow.count("cron:") == 1


def test_keepalive_has_narrow_permissions_without_transaction_code():
    workflow = keepalive_workflow()

    assert 'cron: "17 18 1 * *"' in workflow
    assert "workflow_dispatch:" in workflow
    assert "permissions: {}" in workflow
    assert "actions: write" in workflow
    assert "timeout-minutes: 2" in workflow
    assert "secrets." not in workflow
    assert "uses:" not in workflow
    assert "buy_lotto.py" not in workflow
    assert "contents: write" not in workflow
    assert "workflow_dispatches" not in workflow
    assert "/dispatches" not in workflow


@pytest.mark.parametrize("fail_second", [False, True])
def test_keepalive_only_enables_expected_workflows(tmp_path, fail_second):
    workflow = keepalive_workflow()
    script = textwrap.dedent(workflow.split("run: |\n", 1)[1])
    calls = tmp_path / "calls.jsonl"
    shim = tmp_path / "gh"
    shim.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "with open(os.environ['CALLS'], 'a') as f:\n"
        "    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        "if os.environ['FAIL_SECOND'] == '1' and 'action-result.yml' in ' '.join(sys.argv):\n"
        "    sys.exit(19)\n",
        encoding="utf-8",
    )
    shim.chmod(0o700)
    env = {
        "PATH": str(tmp_path) + os.pathsep + os.defpath,
        "GH_REPO": "example/gazua",
        "GH_TOKEN": "synthetic-test-token",
        "CALLS": str(calls),
        "FAIL_SECOND": str(int(fail_second)),
    }
    result = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    observed = [json.loads(line) for line in calls.read_text().splitlines()]
    expected = [
        [
            "api",
            "--method",
            "PUT",
            "repos/example/gazua/actions/workflows/" + name + "/enable",
        ]
        for name in ["action.yml", "action-result.yml", "keepalive.yml"]
    ]
    assert observed == (expected[:2] if fail_second else expected)
    assert result.returncode == (19 if fail_second else 0), result.stderr


def test_result_workflow_has_bounded_job_runtime():
    workflow = Path(".github/workflows/action-result.yml").read_text(encoding="utf-8")

    assert "timeout-minutes: 15" in workflow


def test_result_workflow_runs_after_the_weekend_maintenance_window():
    workflow = Path(".github/workflows/action-result.yml").read_text(encoding="utf-8")

    assert 'cron: "20 19 * * 6"' in workflow
