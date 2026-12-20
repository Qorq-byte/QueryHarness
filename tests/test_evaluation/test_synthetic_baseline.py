"""Safety and provenance contracts for the aggregate offline baseline CLI."""

import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts.run_synthetic_baseline import main


def test_baseline_rejects_existing_output_and_unbounded_options(tmp_path):
    output = tmp_path / "baseline.json"
    output.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["--output", str(output)])
    with pytest.raises(SystemExit):
        main(["--output", str(tmp_path / "new.json"), "--requests", "0"])


def test_baseline_report_declares_no_external_calls(tmp_path):
    # Run the real CLI with an isolated working directory. The former test
    # serialized the assertions themselves without exercising any probe.
    output = tmp_path / "report.json"
    before = datetime.now(UTC).date().isoformat()
    result = subprocess.run(
        [sys.executable, "-m", "scripts.run_synthetic_baseline", "--output", str(output),
         "--requests", "2", "--rows", "30"],
        cwd=tmp_path, text=True, capture_output=True, timeout=240,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
             "AUTH_MYSQL_PORT": "1", "MYSQL_PORT": "1", "PYTHONUTF8": "1"},
    )
    assert result.returncode == 0, result.stderr[-1200:]
    loaded = json.loads(output.read_text(encoding="utf-8"))
    assert loaded["external_calls"] == {"llm": 0, "embedding": 0, "database": 0}
    assert "Not measured" in loaded["interpretation"]["accuracy"]
    assert loaded["date"] in {before, datetime.now(UTC).date().isoformat()}
    assert not Path(loaded["interpreter"]).is_absolute()
    reports = loaded["reports"]
    assert set(reports) == {
        "retrieval", "sql_validation", "sql_contracts", "schema_linking", "capacity",
    }
    for report in reports.values():
        data = (tmp_path / Path(report["report"]).name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == report["sha256"]
        assert json.loads(data) == report["result"]
    runs = reports["capacity"]["result"]["runs"]
    assert len(runs) == 8
    for run in runs:
        assert run["statuses"] == {"ok": 2}
        assert run["timeout_rate"] == 0
        assert run["success_latency"]["mean_ms"] >= 0


@pytest.mark.parametrize("name", ["quality.json", "sql-contracts.json", "load.json"])
def test_baseline_protects_companion_reports(tmp_path, name):
    protected = tmp_path / name
    protected.write_text("previous run", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["--output", str(tmp_path / "new.json")])
    assert protected.read_text(encoding="utf-8") == "previous run"
    assert list(tmp_path.iterdir()) == [protected]


def test_aggregate_filename_cannot_collide_with_probe(tmp_path):
    with pytest.raises(SystemExit):
        main(["--output", str(tmp_path / "load.json")])
    assert not list(tmp_path.iterdir())

def test_probes_do_not_import_callers_environment(monkeypatch):
    from scripts.run_synthetic_baseline import ROOT, run_isolated

    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-only")
    monkeypatch.setenv("MYSQL_HOST", "must-not-be-read")
    result = run_isolated([sys.executable, "-c", (
        "from pathlib import Path; import os; "
        "assert 'OPENAI_API_KEY' not in os.environ and 'MYSQL_HOST' not in os.environ; "
        "assert not Path('.env').exists(); print(Path.cwd())"
    )])
    assert result.returncode == 0
    assert Path(result.stdout.strip()) != ROOT
    assert not Path(result.stdout.strip()).exists()
