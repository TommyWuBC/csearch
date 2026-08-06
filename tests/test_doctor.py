import json

from typer.testing import CliRunner

from csearch.cli.main import _api_key_check, app

RUNNER = CliRunner()


def test_doctor_json_is_healthy_without_index_or_api_keys(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)

    result = RUNNER.invoke(app, ["doctor", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    checks = {check["name"]: check for check in payload["checks"]}
    assert checks["python"]["status"] == "pass"
    assert checks["sqlite_vec"]["status"] == "pass"
    assert checks["index"]["status"] == "warn"
    assert "api_key" not in checks


def test_doctor_pretty_output_has_one_check_per_line(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    result = RUNNER.invoke(app, ["doctor"])

    assert result.exit_code == 0
    assert "PASS python:" in result.stdout
    assert "PASS sqlite_vec:" in result.stdout
    assert "WARN index:" in result.stdout


def test_api_key_is_required_only_for_an_opted_in_api_model(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    missing = _api_key_check("api:openai:text-embedding-3-small")
    monkeypatch.setenv("OPENAI_API_KEY", "present")
    present = _api_key_check("api:openai:text-embedding-3-small")

    assert missing["status"] == "fail"
    assert "OPENAI_API_KEY is required" in missing["detail"]
    assert present["status"] == "pass"
