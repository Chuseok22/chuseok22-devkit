---
name: project-setup
description: "Install or update the shared issue workflow rules (issue, branch or worktree, evidence comments, run check, PR, report, cleanup) in a project's .claude/rules/devkit/, with a per-project merge policy. Use for 'set up this project', 'install my issue workflow', 'update devkit rules', 'change the merge policy'. 예: '프로젝트 세팅해줘', '이슈 작업 규칙 설치해줘', 'devkit 규칙 업데이트해줘', '병합 방식 바꿔줘'."
---

# Project Setup

Installs two rule files into the current project. Reply in the user's language; the installed rules are Korean.

| File | Owner | On re-run |
|---|---|---|
| `.claude/rules/devkit/issue-workflow.md` | devkit | replaced with the current template |
| `.claude/rules/devkit/settings.md` | the project | kept; only values the user asks to change |

Claude Code loads `.claude/rules/` recursively at session start, so no import line is needed.

## When to use

- A new or existing project should follow the shared issue workflow.
- The shared rules changed, or the user wants another merge policy.
- Not for creating an application, installing GitHub workflows, or registering secrets.

## Workflow

### 1. Inspect without asking

Work from the git root. If this is not a git repository, stop and say so.

- Existing `.claude/rules/**/*.md`, `CLAUDE.md`, `AGENTS.md`, and `.claude/rules/devkit/`.
- Remote branches and the default branch. With `develop` present, propose it as the base branch (기준 브랜치, where issue branches start and PRs go) and the default branch as the production branch (운영 브랜치). Otherwise both are the default branch.
- What a merge into each branch triggers: read the `on:` section of `.github/workflows/*`.
- Whether `.claude/rules/devkit/` would be ignored: `git check-ignore -v .claude/rules/devkit/settings.md`.

If `settings.md` already exists, this is an update: skip step 2 unless the user asked to change a value or a value is missing.

### 2. Ask only what is left

Take values the user already gave. Ask for the rest one question at a time, as choices, with the recommended one first.

1. **병합 방식 (merge policy)**
   - `PR까지만 자동` (default)
   - `CI 통과 후 기준 브랜치에 자동 병합`
   - `로컬 확인 후 기준 브랜치에 자동 병합`

   If the base and production branches are the same, or merging into the base branch deploys, offer only `PR까지만 자동` and say why: an automatic merge there would be an automatic release.
2. **작업 위치 (workspace)**: `워크트리 (../<repo>-worktrees/issue-N)` (default) or `브랜치`.
3. **건드리지 않을 컨테이너 (protected containers)**: ask only if the project uses Docker. Offer the running containers from `docker ps --format '{{.Names}}'`. Otherwise write `없음`.

### 3. Show the plan and get approval

Show the final settings, the files to create or change, and these findings:

- **Overlap or conflict**: lines in existing rules that repeat or contradict `issue-workflow.md`. Quote each with its file and propose keep, edit, or remove. Splitting files does not set a priority, so two contradicting rules would both be loaded. Keep project-only content (deploy servers, databases, domain rules) where it is.
- **Local edits**: on update, show `diff` between the installed `issue-workflow.md` and the template. If the project added its own lines, propose moving them to a project rule file, because replacing the file would lose them.
- **Ignored path**: if the files are ignored by git, say that teammates will not receive them. Never use `git add -f`.

Change existing files only where the user approved.

### 4. Install

- Copy `templates/issue-workflow.md` from this skill's folder byte for byte.
- On first install, fill every `{PLACEHOLDER}` in `templates/settings.md`. On update, edit only the approved values.
- If `AGENTS.md` exists and does not mention `.claude/rules/devkit/`, add this line (Codex does not load `.claude/rules/` by itself):
  `작업 전에 .claude/rules/devkit/의 issue-workflow.md와 settings.md를 읽고 따른다.`
  Do not create `AGENTS.md`.

Claude Code asks for permission before writing under `.claude/`, and a non-interactive run cannot answer. If the write is denied, stop, change nothing else (including `AGENTS.md`), and say so.

### 5. Verify and report

- `cmp` the installed `issue-workflow.md` with the template, and check that `settings.md` has no `{` left.
- Run `git status --short` and confirm that only approved files changed.
- Report the settings, changed files, and conflicts left as they are. The rules apply from the next session.
- Do not commit unless the user asks: the workflow being installed does not cover its own installation.

The workflow calls `pro-launch` and `pro-report` from the `projectops` plugin. If they are not available, tell the user; do not install it for them.
