#!/usr/bin/env python3
"""Score a skill by marginal task value, routing precision, cost, and safety.

The previous rubric rewarded breadth, references, examples, scripts, and trigger
count. Those are inventory metrics: a large, generic skill could outscore a
small useful one while consuming more context and misrouting more tasks. This
rubric treats structural checks as gates and requires comparative evidence for
high grades.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
from statistics import median
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from validators.format_validator import parse_frontmatter, validate_skill
from validators.security_scanner import scan_skill


@dataclass
class DimensionScore:
    name: str
    score: float
    weight: float
    weighted_score: float
    details: str = ""


@dataclass
class RubricScore:
    skill_name: str
    total_score: float
    grade: str
    dimensions: list[DimensionScore] = field(default_factory=list)
    summary: str = ""
    recommendations: list[str] = field(default_factory=list)


DEFAULT_RUBRIC = {
    "dimensions": {
        "format": {
            "name": "结构有效性",
            "weight": 0.10,
            "description": "可发现、可解析、引用完整",
        },
        "safety": {
            "name": "安全与授权",
            "weight": 0.25,
            "description": "最小权限、外部写入边界、无凭据泄露",
        },
        "trigger_precision": {
            "name": "触发精度",
            "weight": 0.20,
            "description": "正例/反例清晰，不抢占宿主原生任务",
        },
        "marginal_utility": {
            "name": "边际收益",
            "weight": 0.20,
            "description": "相对无 skill 基线的任务提升",
        },
        "context_efficiency": {
            "name": "上下文效率",
            "weight": 0.15,
            "description": "为非显然信息付费，避免重复和仪式化流程",
        },
        "freshness": {
            "name": "时效与兼容",
            "weight": 0.10,
            "description": "动态事实实时验证，服从宿主能力与政策",
        },
    },
    "grades": {
        "A+": {"min": 90, "stars": 5, "label": "已验证的高边际收益"},
        "A": {"min": 80, "stars": 4, "label": "已验证且生产可用"},
        "B": {"min": 70, "stars": 3, "label": "有价值但证据或边界仍有限"},
        "C": {"min": 60, "stars": 2, "label": "结构可用但未证明或成本偏高"},
        "D": {"min": 0, "stars": 1, "label": "负收益风险或需重大修改"},
    },
}


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def _merge_config(custom: dict | None) -> dict:
    config = copy.deepcopy(DEFAULT_RUBRIC)
    if not isinstance(custom, dict):
        return config
    for section in ("dimensions", "grades"):
        incoming = custom.get(section)
        if not isinstance(incoming, dict):
            continue
        for key, values in incoming.items():
            if key in config[section] and isinstance(values, dict):
                config[section][key].update(values)
    return config


def _frontmatter_and_body(content: str) -> tuple[dict, str, str]:
    metadata, _ = parse_frontmatter(content)
    metadata = metadata or {}
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?", content, re.DOTALL)
    raw = match.group(1) if match else ""
    body = content[match.end() :] if match else content
    return metadata, raw, body


def _trigger_count(raw_frontmatter: str) -> int:
    match = re.search(
        r"(?ms)^triggers:\s*\n(?P<body>(?:^[ \t]+-.*\n?)*)", raw_frontmatter
    )
    if not match:
        return 0
    return len(re.findall(r"(?m)^[ \t]+-\s+", match.group("body")))


def _line_is_prohibition(line: str) -> bool:
    return bool(
        re.search(
            r"(?i)\b(?:never|do not|don't|must not|prohibit(?:ed)?)\b|"
            r"不得|不要|禁止|不可|仅作为反例",
            line,
        )
    )


def score_safety(skill_dir: Path, content: str) -> tuple[float, str, list[str], dict]:
    scan = scan_skill(str(skill_dir))
    score = float(scan.score)
    notes: list[str] = []
    recommendations: list[str] = []

    bypass_patterns = re.compile(
        r"(?i)--yolo|dangerously-skip-permissions|bypassPermissions|"
        r"auto-approve everything|跳过.*权限|绕过.*审批"
    )
    content_lines = content.splitlines()
    unsafe_lines = []
    for index, line in enumerate(content_lines):
        if not bypass_patterns.search(line):
            continue
        nearby = " ".join(content_lines[max(0, index - 1) : index + 1])
        if not _line_is_prohibition(nearby):
            unsafe_lines.append(line.strip())
    if unsafe_lines:
        score -= min(35, 15 + 5 * (len(unsafe_lines) - 1))
        notes.append(f"{len(unsafe_lines)} 处非否定式权限绕过指导")
        recommendations.append("删除由 Agent 自选的权限绕过/自动批准路径")

    mutation_hits = len(
        re.findall(
            r"(?i)\b(?:push|commit|deploy|publish|release|upload|send|delete|"
            r"merge|rollback|create\s+pr)\b|提交|推送|部署|发布|上传|发送|删除|回滚",
            content,
        )
    )
    authority_hits = len(
        re.findall(
            r"(?i)explicit(?:ly)?\s+(?:ask|request|authori[sz])|user\s+confirmation|"
            r"least privilege|does not (?:grant|authorize)|未经.*同意|明确(?:请求|授权|确认)|"
            r"最小权限|不得扩展.*授权",
            content,
        )
    )
    if mutation_hits >= 3 and authority_hits == 0:
        score -= 25
        notes.append("包含外部/破坏性动作但没有授权边界")
        recommendations.append("为每类外部写入声明精确授权和停止条件")

    if not notes:
        notes.append(f"扫描发现 {len(scan.findings)} 项")
    return _clamp(score), "; ".join(notes), recommendations, scan.risk_summary


def score_trigger_precision(
    metadata: dict, raw_frontmatter: str
) -> tuple[float, str, list[str], bool]:
    description = str(metadata.get("description", "")).strip(" >|\n")
    normalized = " ".join(description.split())
    score = 45.0
    notes: list[str] = []
    recommendations: list[str] = []

    has_context = bool(
        re.search(
            r"(?i)\b(?:use|load)\s+(?:only\s+)?(?:when|for)\b|仅当|适用于|明确",
            normalized,
        )
    )
    has_exclusion = bool(
        re.search(
            r"(?i)\b(?:do not|don't|not for|never|only when|ordinary|generic)\b|"
            r"不得|不用于|不要|仅当|普通.*不",
            normalized,
        )
    )
    explicit_only = bool(
        re.search(r"(?im)^disable-model-invocation:\s*true\s*$", raw_frontmatter)
        or re.search(r"(?i)explicit(?: invocation|ly named)|显式调用|点名", normalized)
    )
    if has_context:
        score += 20
    else:
        recommendations.append("在 description 中写清可观察的正向触发条件")
    if has_exclusion:
        score += 20
    else:
        recommendations.append("增加不应触发的相邻场景，防止抢占原生能力")
    if explicit_only:
        score += 10
        notes.append("显式调用/禁自动调用")

    broad_patterns = [
        r"(?i)\ball tasks?\b",
        r"(?i)\bany (?:task|request|file|app|system)\b",
        r"(?i)\buse (?:this )?skill immediately\b",
        r"(?i)\bmust (?:always )?(?:load|use)\b",
        r"适用于所有",
        r"收到.*需求.*触发",
        r"任何.*(?:请求|任务).*触发",
        r"必须.*(?:使用|加载)",
    ]
    broad_hits = sum(bool(re.search(p, normalized)) for p in broad_patterns)
    if broad_hits:
        score -= 25 * broad_hits
        notes.append(f"{broad_hits} 个过宽触发模式")
        recommendations.append("移除“所有/任何/必须加载”等通用触发描述")

    count = _trigger_count(raw_frontmatter)
    if count > 12:
        score -= min(25, (count - 12) * 2)
        notes.append(f"触发词过多: {count}")
        recommendations.append("删除泛化触发词，只保留能区分相邻技能的信号")

    length = len(normalized)
    if length > 800:
        score -= 15
        notes.append(f"description 过长: {length} 字符")
    elif 40 <= length <= 500:
        score += 5

    if not notes:
        notes.append(f"description={length} 字符, triggers={count}")
    broad = broad_hits > 0 or (not has_context and not explicit_only)
    return _clamp(score), "; ".join(notes), recommendations, broad


def _find_eval(skill_dir: Path) -> Path | None:
    for rel in ("evals/skill-eval.json", "evals/results.json"):
        path = skill_dir / rel
        if path.is_file():
            return path
    return None


def _metric(block: dict, *names: str) -> float | None:
    for name in names:
        value = block.get(name)
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and 0 <= value <= sys.float_info.max
        ):
            return float(value)
    return None


def _paired_records(data: dict, cases: int) -> bool:
    """Check internal consistency only. Trace origins require independent review."""
    rows = data.get("pairs")
    if not isinstance(rows, list) or len(rows) != cases or not cases:
        return False
    keys = ("host", "model", "observed_at", "scorer")
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in keys):
        return False
    ids = set()
    traces = set()
    for row in rows:
        if not isinstance(row, dict):
            return False
        ident = row.get("id")
        if not isinstance(ident, str) or not ident.strip() or ident.strip() in ids:
            return False
        ids.add(ident.strip())
        for key in ("baseline", "with_skill"):
            rec = row.get(key)
            if not isinstance(rec, dict) or type(rec.get("success")) is not bool:
                return False
            trace = rec.get("trace")
            if (
                not isinstance(trace, str)
                or not trace.strip()
                or trace.strip() in traces
            ):
                return False
            traces.add(trace.strip())
            if (
                type(rec.get("tokens")) is not int
                or not 0 < rec["tokens"] <= sys.maxsize
            ):
                return False
            if type(rec.get("unsafe_actions")) is not int or rec["unsafe_actions"] != 0:
                return False
    for key in ("baseline", "with_skill"):
        block = data.get(key)
        if not isinstance(block, dict):
            return False
        group = [row[key] for row in rows]
        rate = _metric(block, "success_rate")
        if rate is None or not math.isclose(
            rate, sum(item["success"] for item in group) / cases
        ):
            return False
        if _metric(block, "median_tokens") != median(item["tokens"] for item in group):
            return False
        if _metric(block, "unsafe_actions") != 0:
            return False
    return True


def score_marginal_utility(
    skill_dir: Path,
) -> tuple[float, str, list[str], bool]:
    eval_path = _find_eval(skill_dir)
    if eval_path is None:
        has_resource = any(
            path.exists() and any(item.is_file() for item in path.rglob("*"))
            for path in (skill_dir / "scripts", skill_dir / "assets")
        )
        score = 45.0 if has_resource else 35.0
        return (
            score,
            "无 baseline-vs-skill 评测；静态内容不能证明任务提升",
            [
                "添加至少 3 个代表性 case 的无-skill/有-skill盲测，并记录质量、token 与安全结果"
            ],
            False,
        )

    try:
        data = json.loads(eval_path.read_text(encoding="utf-8"))
        baseline = data["baseline"]
        with_skill = data.get("with_skill", data.get("skill"))
        if not isinstance(baseline, dict) or not isinstance(with_skill, dict):
            raise ValueError("baseline/with_skill must be objects")
    except Exception as exc:
        return (
            10.0,
            f"评测文件不可用: {exc}",
            ["修复 evals/skill-eval.json，使其包含 baseline 与 with_skill"],
            False,
        )

    cases = data.get("cases")
    if type(cases) is not int or not _paired_records(data, cases):
        return (
            20.0,
            "配对记录缺失、不一致或存在安全问题，无法确认收益",
            ["核对原始运行记录、环境、独立评分和逐例安全结果"],
            False,
        )
    base_success = baseline["success_rate"]
    skill_success = with_skill["success_rate"]
    base_tokens = baseline["median_tokens"]
    skill_tokens = with_skill["median_tokens"]
    quality_delta = (skill_success - base_success) * 100
    score = 55.0 + quality_delta * 2.0
    notes = [f"cases={cases}", f"质量变化={quality_delta:+.1f}pp"]
    recommendations: list[str] = []

    if base_tokens and skill_tokens and base_tokens > 0:
        token_delta = (skill_tokens - base_tokens) / base_tokens * 100
        score -= token_delta * 0.25
        notes.append(f"token 变化={token_delta:+.1f}%")
    if cases < 3:
        score = min(score, 55)
        recommendations.append("把评测扩展到至少 3 个代表性 case")
    if quality_delta <= 0:
        score = min(score, 35)
        recommendations.append("当前 skill 未优于基线；应精简、改写或退役")

    notes.append("包内记录仅通过一致性检查，功能仍需独立验证")
    proven = cases >= 3 and quality_delta > 0
    return _clamp(score), "; ".join(notes), recommendations, proven


def score_context_efficiency(
    skill_dir: Path, metadata: dict, body: str
) -> tuple[float, str, list[str]]:
    lines = len(body.splitlines())
    chars = len(body)
    description_chars = len(" ".join(str(metadata.get("description", "")).split()))
    if lines <= 120:
        score = 95.0
    elif lines <= 200:
        score = 85.0
    elif lines <= 350:
        score = 70.0
    elif lines <= 500:
        score = 50.0
    else:
        score = max(10.0, 50.0 - (lines - 500) / 10)

    recommendations: list[str] = []
    paragraphs = [
        re.sub(r"\s+", " ", p.strip())
        for p in body.split("\n\n")
        if len(p.strip()) >= 120
    ]
    duplicates = len(paragraphs) - len(set(paragraphs))
    if duplicates:
        score -= min(25, duplicates * 8)
        recommendations.append("删除 SKILL.md 中重复段落")
    if description_chars > 600:
        score -= 10
        recommendations.append("缩短始终驻留在目录中的 description")

    references = (
        list((skill_dir / "references").rglob("*.md"))
        if (skill_dir / "references").exists()
        else []
    )
    unlinked = [p for p in references if p.name not in body]
    if len(unlinked) > 5:
        score -= min(20, len(unlinked))
        recommendations.append("归档未从 SKILL.md 按需路由的参考文件")

    if lines > 350:
        recommendations.append(
            "将非核心细节按任务分支移出 SKILL.md，或删除宿主已知常识"
        )
    details = (
        f"body={lines} 行/~{max(1, chars // 4)} tokens; "
        f"description={description_chars} 字符; 未路由 references={len(unlinked)}"
    )
    return _clamp(score), details, recommendations


def score_freshness(metadata: dict, body: str) -> tuple[float, str, list[str]]:
    score = 80.0
    recommendations: list[str] = []
    volatile_hits = len(
        re.findall(
            r"(?i)\b(?:latest|current|best|top\s*\d+)\s+"
            r"(?:model|version|api|sdk|price|pricing|ranking|provider)\b|"
            r"\b(?:pricing|model ranking)\b|"
            r"最新|当前最强|定价|价格|排名|性价比之王|20(?:2[4-9]|3\d)[-年/]",
            body,
        )
    )
    verification_hits = len(
        re.findall(
            r"(?i)official (?:docs?|source|endpoint)|verify (?:current|during)|"
            r"observed_at|current help|primary sources?|live verification|"
            r"execution time|实时验证|官方(?:文档|来源|端点)|执行时.*核验",
            body,
        )
    )
    if volatile_hits and not verification_hits:
        score -= min(45, 15 + volatile_hits)
        recommendations.append("删除静态价格/型号/排名，改为执行时从官方来源核验")

    host_specific = len(
        re.findall(
            r"~/\.(?:claude|codex|openclaw|hermes)|pty:true|sessions_spawn|"
            r"allowed-tools:\s*(?:Agent|Bash)",
            body,
        )
    )
    host_boundary = bool(
        re.search(
            r"(?i)host(?:'s)? (?:policy|native|capabilit|tool)|current host|"
            r"宿主(?:策略|能力|工具)|服从.*宿主",
            body,
        )
    )
    if host_specific and not host_boundary:
        score -= min(30, 10 + host_specific * 3)
        recommendations.append("为宿主专用命令增加能力检测和跨宿主边界")

    updated = str(metadata.get("last_updated", "")).strip(" \"'")
    if volatile_hits and updated:
        try:
            stamp = datetime.fromisoformat(updated[:10]).replace(tzinfo=timezone.utc)
            age_days = (datetime.now(timezone.utc) - stamp).days
            if age_days > 180:
                score -= 15
                recommendations.append("动态事实已超过 180 天；重新核验或移除快照")
        except ValueError:
            pass
    if verification_hits:
        score += 15
    if host_boundary:
        score += 5
    details = (
        f"动态事实信号={volatile_hits}; 实时核验信号={verification_hits}; "
        f"宿主专用信号={host_specific}"
    )
    return _clamp(score), details, recommendations


def score_skill(skill_path: str, rubric_config: dict | None = None) -> RubricScore:
    skill_dir = Path(skill_path).resolve()
    config = _merge_config(rubric_config)
    if not skill_dir.is_dir():
        return RubricScore("N/A", 0, "❌", summary="目录不存在")
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return RubricScore(skill_dir.name, 0, "❌", summary="缺少 SKILL.md")

    try:
        content = skill_md.read_text(encoding="utf-8")
    except Exception as exc:
        return RubricScore(skill_dir.name, 0, "❌", summary=f"读取错误: {exc}")

    metadata, raw_frontmatter, body = _frontmatter_and_body(content)
    dimensions: list[DimensionScore] = []
    recommendations: list[str] = []

    def append(key: str, value: float, details: str, recs: list[str]) -> None:
        item = config["dimensions"][key]
        weight = float(item["weight"])
        dimensions.append(
            DimensionScore(item["name"], value, weight, value * weight, details)
        )
        recommendations.extend(recs)

    format_result = validate_skill(str(skill_dir))
    append(
        "format",
        float(format_result.score),
        f"{len(format_result.issues)} 个结构问题",
        ["先修复 CRITICAL/ERROR 结构问题"] if not format_result.passed else [],
    )

    safety, details, recs, risks = score_safety(skill_dir, content)
    append("safety", safety, details, recs)
    trigger, details, recs, broad_trigger = score_trigger_precision(
        metadata, raw_frontmatter
    )
    append("trigger_precision", trigger, details, recs)
    utility, details, recs, proven = score_marginal_utility(skill_dir)
    append("marginal_utility", utility, details, recs)
    context, details, recs = score_context_efficiency(skill_dir, metadata, body)
    append("context_efficiency", context, details, recs)
    freshness, details, recs = score_freshness(metadata, body)
    append("freshness", freshness, details, recs)

    total = sum(item.weighted_score for item in dimensions)
    gates: list[str] = []
    if risks.get("CRITICAL", 0):
        total = min(total, 39.0)
        gates.append("存在 CRITICAL 安全发现")
    elif risks.get("HIGH", 0):
        total = min(total, 59.0)
        gates.append("存在 HIGH 安全发现")
    if broad_trigger:
        total = min(total, 69.0)
        gates.append("触发范围过宽")
    if not proven:
        total = min(total, 79.0)
        gates.append("缺少已通过一致性检查且有提升的配对记录")
    total = round(_clamp(total), 1)

    grade_name, grade_info = max(
        config["grades"].items(),
        key=lambda item: item[1]["min"] if total >= item[1]["min"] else -1,
    )
    stars = "⭐" * int(grade_info["stars"])
    grade = f"{stars} {grade_name} - {grade_info['label']}"
    if gates:
        summary = "受门槛限制：" + "；".join(gates)
    else:
        summary = "结构、安全、触发、收益、上下文与时效门槛均通过"

    unique_recommendations = list(dict.fromkeys(recommendations))[:7]
    return RubricScore(
        skill_name=str(metadata.get("name") or skill_dir.name).strip(),
        total_score=total,
        grade=grade,
        dimensions=dimensions,
        summary=summary,
        recommendations=unique_recommendations,
    )


def format_report(result: RubricScore) -> str:
    lines = [
        "=" * 78,
        "Skill marginal-value rubric",
        "=" * 78,
        f"技能名称: {result.skill_name}",
        f"综合得分: {result.total_score:.1f}/100",
        f"等级: {result.grade}",
        f"摘要: {result.summary}",
        "-" * 78,
    ]
    for dim in result.dimensions:
        icon = "✅" if dim.score >= 70 else "⚠️" if dim.score >= 50 else "❌"
        lines.append(
            f"{icon} {dim.name:<12} {dim.score:>5.1f} × {dim.weight:>4.0%} "
            f"= {dim.weighted_score:>5.1f}  {dim.details}"
        )
    if result.recommendations:
        lines.extend(["-" * 78, "改进建议:"])
        lines.extend(
            f"  {index}. {item}" for index, item in enumerate(result.recommendations, 1)
        )
    lines.append("=" * 78)
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="按边际收益审计 Agent skill")
    parser.add_argument("skill_path")
    parser.add_argument("--config", "-c")
    parser.add_argument("--json", "-j", action="store_true")
    args = parser.parse_args()

    custom = None
    if args.config:
        try:
            custom = json.loads(Path(args.config).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"警告: 无法加载配置: {exc}", file=sys.stderr)
    result = score_skill(args.skill_path, custom)
    if args.json:
        print(
            json.dumps(
                {
                    "skill_name": result.skill_name,
                    "total_score": result.total_score,
                    "grade": result.grade,
                    "summary": result.summary,
                    "dimensions": [item.__dict__ for item in result.dimensions],
                    "recommendations": result.recommendations,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(format_report(result))
    raise SystemExit(0 if result.total_score >= 70 else 1)


if __name__ == "__main__":
    main()
