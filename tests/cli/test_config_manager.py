import json

from typer.testing import CliRunner

from nanobot.cli.config_manager import config_app
from nanobot.cli.profile import minimal_profile, write_minimal_profile

runner = CliRunner()


def _write(tmp_path, data):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_set_and_get_roundtrip(tmp_path):
    path = _write(tmp_path, minimal_profile())
    result = runner.invoke(config_app, ["-c", str(path), "set", "channels.feishu.appId", "cli_123"])
    assert result.exit_code == 0, result.output
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["channels"]["feishu"]["appId"] == "cli_123"

    result = runner.invoke(config_app, ["-c", str(path), "get", "channels.feishu.appId"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "cli_123"


def test_snake_case_alias_is_accepted(tmp_path):
    path = _write(tmp_path, minimal_profile())
    result = runner.invoke(config_app, ["-c", str(path), "set", "channels.feishu.app_secret", "sec"])
    assert result.exit_code == 0, result.output
    assert json.loads(path.read_text(encoding="utf-8"))["channels"]["feishu"]["appSecret"] == "sec"


def test_unknown_key_is_rejected_without_writing(tmp_path):
    path = _write(tmp_path, minimal_profile())
    before = path.read_text(encoding="utf-8")
    result = runner.invoke(config_app, ["-c", str(path), "set", "agents.defaults.modle", "x"])
    assert result.exit_code == 1
    assert "Unknown key" in result.output
    assert path.read_text(encoding="utf-8") == before


def test_invalid_value_is_rejected_without_writing(tmp_path):
    path = _write(tmp_path, minimal_profile())
    before = path.read_text(encoding="utf-8")
    result = runner.invoke(config_app, ["-c", str(path), "set", "agents.defaults.contextWindowTokens", "abc"])
    assert result.exit_code == 1
    assert path.read_text(encoding="utf-8") == before


def test_minimal_profile_is_deepseek_and_feishu_only(tmp_path):
    path = tmp_path / "config.json"
    write_minimal_profile(path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert set(saved["providers"]) == {"deepseek"}
    assert set(saved["channels"]) == {"feishu"}
    assert saved["agents"]["defaults"]["provider"] == "deepseek"
