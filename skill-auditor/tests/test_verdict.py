import json
from pathlib import Path
import subprocess
import sys

CLI = Path(__file__).resolve().parents[1] / "scripts/audit_skill.py"


def audit(path, *options):
    proc = subprocess.run(
        [sys.executable, str(CLI), str(path), "--format", "json", *options],
        text=True,
        capture_output=True,
    )
    assert proc.stdout, proc.stderr
    return proc.returncode, json.loads(proc.stdout)


def test_audit_scope(tmp_path):
    skill = tmp_path / "named-tool"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: named-tool\ndescription: Use only for Acme exports on explicit request. Do not use for regular files.\n---\n\n# Tool\n\nExport Acme files locally."
    )
    code, report = audit(skill)
    assert code == 2 and report["checks_passed"] and not report["passed"]
    assert report["functional_status"] == "unverified"
    assert audit(skill, "--static-only")[0] == 0
    rules = tmp_path / "rules"
    for content in (None, "", "判断是否真的完成", "必须包含missing章节"):
        if content is not None:
            rules.write_text(content)
        code, report = audit(
            skill, "--static-only", "--baseline", str(skill), "--assertions", str(rules)
        )
        assert code == 1 and report["assertions"] and report["regression"]
    rules.write_text("必须包含Acme章节")
    assert audit(skill, "--static-only", "--assertions", str(rules))[0] == 0
    (skill / "linked").symlink_to(rules)
    assert audit(skill, "--static-only")[0] == 1
