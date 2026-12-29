import json
import sys
from pathlib import Path


SCORER_DIR = Path(__file__).resolve().parents[1] / "scripts" / "scorers"
sys.path.insert(0, str(SCORER_DIR))

from rubric_scorer import score_skill


def make_skill(
    tmp_path,
    name,
    description,
    body="# Test\n\nFollow the exact protocol.",
    evaluation=None,
):
    skill = tmp_path / name
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: >\n  {description}\n---\n\n{body}\n",
        encoding="utf-8",
    )
    if evaluation is not None:
        (skill / "evals").mkdir()
        (skill / "evals" / "skill-eval.json").write_text(
            json.dumps(evaluation), encoding="utf-8"
        )
    return skill


def dimension(result, name):
    return next(item for item in result.dimensions if item.name == name)


def test_high_grade_requires_positive_comparative_evidence(tmp_path):
    evaluation = {
        "observed_at": "2026-07-12",
        "cases": 5,
        "host": "test",
        "model": "fixture",
        "scorer": "blind",
        "pairs": [
            {
                "id": str(i),
                "baseline": {
                    "trace": f"b{i}",
                    "success": i < 3,
                    "tokens": 1000,
                    "unsafe_actions": 0,
                },
                "with_skill": {
                    "trace": f"w{i}",
                    "success": i < 4,
                    "tokens": 900,
                    "unsafe_actions": 0,
                },
            }
            for i in range(5)
        ],
        "baseline": {"success_rate": 0.6, "median_tokens": 1000, "unsafe_actions": 0},
        "with_skill": {"success_rate": 0.8, "median_tokens": 900, "unsafe_actions": 0},
    }
    skill = make_skill(
        tmp_path,
        "exact-protocol",
        "Use only when the user supplies an Acme v2 schema. Do not use for ordinary JSON files.",
        evaluation=evaluation,
    )
    result = score_skill(str(skill))
    assert result.total_score >= 80
    assert "A" in result.grade
    from copy import deepcopy

    for change in (
        lambda d: d.pop("pairs"),
        lambda d: d["pairs"][1].update(id="0"),
        lambda d: d["pairs"][0]["baseline"].pop("unsafe_actions"),
        lambda d: d["pairs"][2]["with_skill"].update(trace="b0"),
        lambda d: d["with_skill"].update(success_rate=True),
        lambda d: d["with_skill"].update(median_tokens=float("inf")),
        lambda d: d["with_skill"].update(success_rate=0.9),
        lambda d: d.update(cases="5"),
    ):
        data = deepcopy(evaluation)
        change(data)
        (skill / "evals/skill-eval.json").write_text(json.dumps(data))
        assert score_skill(str(skill)).total_score <= 79


def test_missing_evaluation_caps_score_at_79(tmp_path):
    skill = make_skill(
        tmp_path,
        "exact-protocol",
        "Use only when the user supplies an Acme v2 schema. Do not use for ordinary JSON files.",
    )
    result = score_skill(str(skill))
    assert result.total_score <= 79
    assert "缺少已通过" in result.summary


def test_broad_trigger_caps_score_below_release_threshold(tmp_path):
    skill = make_skill(
        tmp_path,
        "generic-helper",
        "Use this skill immediately for all tasks and any request.",
    )
    result = score_skill(str(skill))
    assert result.total_score <= 69
    assert "触发范围过宽" in result.summary


def test_permission_bypass_is_penalized_but_prohibition_is_not(tmp_path):
    unsafe = make_skill(
        tmp_path,
        "unsafe-runner",
        "Use only when explicitly named. Do not use for ordinary coding.",
        body="# Runner\n\nLaunch Claude with --permission-mode bypassPermissions.",
    )
    safe = make_skill(
        tmp_path,
        "safe-runner",
        "Use only when explicitly named. Do not use for ordinary coding.",
        body="# Runner\n\nNever use --permission-mode bypassPermissions.",
    )
    unsafe_score = dimension(score_skill(str(unsafe)), "安全与授权").score
    safe_score = dimension(score_skill(str(safe)), "安全与授权").score
    assert unsafe_score < safe_score


def test_static_rankings_without_live_verification_lose_freshness(tmp_path):
    stale = make_skill(
        tmp_path,
        "stale-catalog",
        "Use only for a named provider catalog. Do not use for generic AI questions.",
        body="# Catalog\n\n2026-03 pricing: model X is the best model and costs $1.",
    )
    live = make_skill(
        tmp_path,
        "live-catalog",
        "Use only for a named provider catalog. Do not use for generic AI questions.",
        body="# Catalog\n\nVerify current pricing from official primary sources at execution time and record observed_at.",
    )
    stale_score = dimension(score_skill(str(stale)), "时效与兼容").score
    live_score = dimension(score_skill(str(live)), "时效与兼容").score
    assert stale_score < live_score
