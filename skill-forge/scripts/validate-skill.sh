#!/usr/bin/env bash
# Read-only structural and policy checks for one Agent skill directory.
set -euo pipefail

if [[ $# -ne 1 || "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  echo "usage: validate-skill.sh <skill-directory>"
  exit 0
fi

skill_dir=$1
skill_md="$skill_dir/SKILL.md"
failures=0
warnings=0

pass() { echo "PASS  $1"; }
fail() { echo "FAIL  $1"; failures=$((failures + 1)); }
warn() { echo "WARN  $1"; warnings=$((warnings + 1)); }

[[ -d "$skill_dir" ]] || { echo "FAIL  directory does not exist: $skill_dir"; exit 1; }
[[ -f "$skill_md" ]] || { echo "FAIL  missing SKILL.md"; exit 1; }

first_line=$(sed -n '1p' "$skill_md")
[[ "$first_line" == "---" ]] && pass "frontmatter starts correctly" || fail "SKILL.md must start with ---"

frontmatter_end=$(awk '/^---$/{count++; if(count==2){print NR; exit}}' "$skill_md")
if [[ -z "$frontmatter_end" ]]; then
  fail "frontmatter is not closed"
  frontmatter_end=99
else
  pass "frontmatter closes on line $frontmatter_end"
fi

name=$(sed -n "2,${frontmatter_end}p" "$skill_md" | sed -nE 's/^name:[[:space:]]*//p' | head -1)
description_line=$(sed -n "2,${frontmatter_end}p" "$skill_md" | sed -nE '/^description:/p' | head -1)
directory_name=$(basename "$skill_dir")

if [[ -z "$name" ]]; then
  fail "frontmatter name is missing"
elif [[ ! "$name" =~ ^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$ ]]; then
  fail "name must be kebab-case and at most 64 characters"
elif [[ "$name" != "$directory_name" ]]; then
  fail "name '$name' does not match directory '$directory_name'"
else
  pass "name is valid and matches the directory"
fi

[[ -n "$description_line" ]] && pass "description is present" || fail "description is missing"

body_lines=$(( $(wc -l < "$skill_md") - frontmatter_end ))
if (( body_lines > 500 )); then
  fail "body is $body_lines lines; hard ceiling is 500"
elif (( body_lines > 200 )); then
  warn "body is $body_lines lines; justify context cost or reduce it"
else
  pass "body is $body_lines lines"
fi

frontmatter=$(sed -n "2,${frontmatter_end}p" "$skill_md")
if grep -Eqi 'all tasks|any (task|request)|use (this )?skill immediately|must (always )?(load|use)|适用于所有|任何.*(请求|任务).*触发|必须.*(使用|加载)' <<<"$frontmatter"; then
  fail "frontmatter contains a broad mandatory trigger"
else
  pass "no broad mandatory trigger detected"
fi

if grep -Eqi 'only when|do not|not for|never|仅当|不得|不用于|不要' <<<"$frontmatter"; then
  pass "description includes a negative or explicit boundary"
else
  warn "description has no adjacent negative/explicit-only boundary"
fi

# Never print matched values. Credential files and assignment patterns are
# reported by location only.
while IFS= read -r credential_file; do
  case "$(basename "$credential_file")" in
    .env.example|*.example) continue ;;
  esac
  fail "credential-like file inside skill: ${credential_file#"$skill_dir/"}"
done < <(find "$skill_dir" -path '*/.git' -prune -o -type f \( -name '.env' -o -name '.env.*' -o -iname '*credentials*' -o -iname '*secrets*' \) -print)

secret_regex='(api[_-]?key|secret|password|access[_-]?token)[[:space:]]*[:=][[:space:]]*["'"'][^"'"']{10,}["'"']'
while IFS= read -r file; do
  if grep -Eqi "$secret_regex" "$file" 2>/dev/null; then
    fail "possible hard-coded credential in ${file#"$skill_dir/"}"
  fi
done < <(find "$skill_dir" -path '*/.git' -prune -o -type f -print)

if grep -Eqi -- '--yolo|dangerously-skip-permissions|bypassPermissions|auto-approve everything' "$skill_md"; then
  warn "permission-bypass term present; verify it appears only as a prohibition"
fi

missing=0
while IFS= read -r reference; do
  [[ -z "$reference" ]] && continue
  if [[ ! -e "$skill_dir/$reference" ]]; then
    fail "missing referenced file: $reference"
    missing=$((missing + 1))
  fi
done < <(grep -oE '(\.\./)*(references|scripts|assets|skill-auditor)/[A-Za-z0-9._/-]+' "$skill_md" | sed -E 's/[`)>,.;:]+$//' | sort -u || true)
(( missing == 0 )) && pass "referenced local files exist"

if [[ -f "$skill_dir/evals/skill-eval.json" || -f "$skill_dir/evals/results.json" ]]; then
  pass "comparative evaluation artifact is present"
else
  warn "no baseline-vs-skill evaluation; high-value release is unproven"
fi

echo "summary: failures=$failures warnings=$warnings"
(( failures == 0 ))
