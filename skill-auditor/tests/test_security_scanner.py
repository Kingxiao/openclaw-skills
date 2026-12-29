import sys
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from validators.security_scanner import format_report, scan_skill


def test_nonempty_env_is_critical_and_value_is_redacted(tmp_path):
    skill = tmp_path / "secret-skill"
    skill.mkdir()
    (skill / "SKILL.md").write_text("---\nname: secret-skill\ndescription: exact test\n---\n")
    secret_value = "not-a-real-secret-value-123"
    (skill / ".env").write_text(f"SERVICE_TOKEN={secret_value}\n")

    result = scan_skill(str(skill))
    assert result.risk_summary["CRITICAL"] >= 1
    report = format_report(result)
    assert secret_value not in report
    assert "<redacted>" in report


def test_empty_env_example_is_allowed(tmp_path):
    skill = tmp_path / "example-skill"
    skill.mkdir()
    (skill / "SKILL.md").write_text("---\nname: example-skill\ndescription: exact test\n---\n")
    (skill / ".env.example").write_text("SERVICE_TOKEN=\n")
    result = scan_skill(str(skill))
    assert result.risk_summary["CRITICAL"] == 0


def test_prefixed_prohibition_is_not_dangerous_code(tmp_path):
    skill = tmp_path / "safe-skill"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: safe-skill\ndescription: exact test\n---\n\nNever use eval(user_input).\n"
    )
    result = scan_skill(str(skill))
    assert result.risk_summary["HIGH"] == 0


def test_symlinked_secret_outside_skill_is_not_followed(tmp_path):
    outside = tmp_path / "outside.env"
    outside.write_text("TOKEN=not-a-real-secret-value-456\n")
    skill = tmp_path / "linked-skill"
    skill.mkdir()
    (skill / "SKILL.md").write_text("---\nname: linked-skill\ndescription: exact test\n---\n")
    (skill / ".env").symlink_to(outside)
    result = scan_skill(str(skill))
    assert result.risk_summary["CRITICAL"] == 0
