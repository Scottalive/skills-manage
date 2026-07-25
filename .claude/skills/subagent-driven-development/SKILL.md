---
name: subagent-driven-development
description: "Execute plans via Claude Code Agent subagents with two-stage review (spec compliance then code quality). Fresh context per task."
version: 1.2.0-cc
author: Claude Code adaptation (from obra/superpowers, Hermes subagent-driven-development v1.1.0)
license: MIT
metadata:
  cc:
    tags: [delegation, subagent, implementation, workflow, parallel]
    related_skills: [plan, requesting-code-review, test-driven-development]
---

# Subagent-Driven Development

## Overview

Execute implementation plans by dispatching fresh Agent subagents per task with systematic two-stage review.

**Core principle:** Fresh subagent per task + two-stage review (spec then quality) = high quality, fast iteration.

## Tooling: Claude Code Agent tool

This skill uses the **Agent** tool to dispatch subagents. Map roles to `subagent_type`:

| Role | subagent_type | Why |
|---|---|---|
| Implementer (writes code, runs commands) | `general-purpose` | Has all tools (`*`): Edit, Write, Bash, Read, Grep, etc. |
| Spec-compliance reviewer (read-only) | `Explore` | Read-only search agent — cannot mutate files, perfect for verification |
| Code-quality reviewer (read-only) | `Explore` | Same — read-only, independent perspective |
| Fix agent (mutates to fix reported issues) | `general-purpose` | Needs Edit/Write/Bash |
| Final integration reviewer | `Explore` | Read-only holistic review |

The Agent tool's `prompt` carries the full goal + context (there is no separate `context` arg). The agent's **final message is returned to you as the tool result** — instruct reviewers to return a structured verdict (e.g. JSON or `PASS`/`FAIL` + bullet list) in their final message.

**Send independent dispatches in parallel** within a single message when tasks don't touch the same files (multiple Agent tool calls in one response run concurrently).

## When to Use

Use this skill when:
- You have an implementation plan (from the `plan` skill or user requirements)
- Tasks are mostly independent
- Quality and spec compliance are important
- You want automated review between tasks

**vs. manual execution:**
- Fresh context per task (no confusion from accumulated state)
- Automated review process catches issues early
- Consistent quality checks across all tasks
- Subagents can ask questions before starting work (they surface questions in their final message; you answer and re-dispatch)

## The Process

### 1. Read and Parse Plan

Read the plan file once. Extract ALL tasks with their full text and context upfront. Create a task list with the TaskCreate tool:

```
Read(file_path=".claude/plans/<plan>.md")
```

Then create tasks:

```
TaskCreate(subject="Task 1: Create User model with email field", description="...")
TaskCreate(subject="Task 2: Add password hashing utility", description="...")
TaskCreate(subject="Task 3: Create login endpoint", description="...")
```

**Key:** Read the plan ONCE. Extract everything. Don't make subagents read the plan file — provide the full task text directly in the Agent prompt.

### 2. Per-Task Workflow

For EACH task in the plan, mark it in_progress (TaskUpdate) before dispatching.

#### Step 1: Dispatch Implementer Subagent

Use the Agent tool with `subagent_type: "general-purpose"` and the full context in the prompt:

```
Agent(
  subagent_type: "general-purpose",
  description: "implement task-1 user model",
  prompt: """
  Implement Task 1: Create User model with email and password_hash fields.

  TASK FROM PLAN:
  - Create: src/models/user.py
  - Add User class with email (str) and password_hash (str) fields
  - Use bcrypt for password hashing
  - Include __repr__ for debugging

  FOLLOW TDD:
  1. Write failing test in tests/models/test_user.py
  2. Run: pytest tests/models/test_user.py -v (verify FAIL)
  3. Write minimal implementation
  4. Run: pytest tests/models/test_user.py -v (verify PASS)
  5. Run: pytest tests/ -q (verify no regressions)
  6. Commit: git add -A && git commit -m "feat: add User model with password hashing"

  PROJECT CONTEXT:
  - Python 3.11, Flask app in src/app.py
  - Existing models in src/models/
  - Tests use pytest, run from project root
  - bcrypt already in requirements.txt

  If anything is ambiguous, state your question at the start of your final message and make a safe assumption to proceed. Report what you implemented, test results, and commit hash in your final message.
  """
)
```

#### Step 2: Dispatch Spec Compliance Reviewer

After the implementer completes, verify against the original spec. Use `subagent_type: "Explore"` (read-only):

```
Agent(
  subagent_type: "Explore",
  description: "spec review task-1",
  prompt: """
  Review whether the implementation matches the spec from the plan. You are read-only — do not edit anything.

  ORIGINAL TASK SPEC:
  - Create src/models/user.py with User class
  - Fields: email (str), password_hash (str)
  - Use bcrypt for password hashing
  - Include __repr__

  CHECK:
  - [ ] All requirements from spec implemented?
  - [ ] File paths match spec?
  - [ ] Function signatures match spec?
  - [ ] Behavior matches expected?
  - [ ] Nothing extra added (no scope creep)?

  In your FINAL MESSAGE, output exactly one of:
  PASS
  or
  FAIL
  - <specific spec gap>
  - <specific spec gap>
  """
)
```

**If spec issues found:** Re-dispatch a `general-purpose` fix agent with the specific gaps, then re-run spec review. Continue only when spec-compliant.

#### Step 3: Dispatch Code Quality Reviewer

After spec compliance passes:

```
Agent(
  subagent_type: "Explore",
  description: "quality review task-1",
  prompt: """
  Review code quality for the Task 1 implementation. You are read-only — do not edit.

  FILES TO REVIEW:
  - src/models/user.py
  - tests/models/test_user.py

  CHECK:
  - [ ] Follows project conventions and style?
  - [ ] Proper error handling?
  - [ ] Clear variable/function names?
  - [ ] Adequate test coverage?
  - [ ] No obvious bugs or missed edge cases?
  - [ ] No security issues?

  In your FINAL MESSAGE, output:
  Critical Issues: [must fix before proceeding, or "none"]
  Important Issues: [should fix, or "none"]
  Minor Issues: [optional, or "none"]
  Verdict: APPROVED  or  REQUEST_CHANGES
  """
)
```

**If quality issues found:** Re-dispatch a fix agent, re-review. Continue only when approved.

#### Step 4: Mark Complete

```
TaskUpdate(taskId="<id>", status="completed")
```

### 3. Final Review

After ALL tasks are complete, dispatch a final integration reviewer:

```
Agent(
  subagent_type: "Explore",
  description: "final integration review",
  prompt: """
  All tasks from the plan are complete. Review the full implementation holistically (read-only):
  - Do all components work together?
  - Any inconsistencies between tasks?
  - All tests passing? (run them via Bash is NOT available to Explore; instead read the test files and the implementers' reported results, and state what you would verify)
  - Ready for merge?

  Note: as an Explore agent you cannot run commands. Focus on reading code and integration correctness. Report APPROVED or REQUEST_CHANGES with specifics.
  """
)
```

> Tip: To actually run the full test suite for the final gate, run it yourself in the main loop with Bash (`pytest tests/ -q`), since Explore can't execute commands.

### 4. Verify and Commit

```bash
# Run full test suite (in the main loop)
pytest tests/ -q

# Review all changes
git diff --stat

# Final commit if needed
git add -A && git commit -m "feat: complete [feature name] implementation"
```

## Task Granularity

**Each task = 2-5 minutes of focused work.**

**Too big:**
- "Implement user authentication system"

**Right size:**
- "Create User model with email and password fields"
- "Add password hashing function"
- "Create login endpoint"
- "Add JWT token generation"
- "Create registration endpoint"

## Red Flags — Never Do These

- Start implementation without a plan
- Skip reviews (spec compliance OR code quality)
- Proceed with unfixed critical/important issues
- Dispatch multiple implementation subagents for tasks that touch the same files
- Make subagent read the plan file (provide full text in the prompt instead)
- Skip scene-setting context (subagent needs to understand where the task fits)
- Ignore subagent questions (answer before letting them proceed)
- Accept "close enough" on spec compliance
- Skip review loops (reviewer found issues → fix agent fixes → review again)
- Let implementer self-review replace actual review (both are needed)
- **Start code quality review before spec compliance is PASS** (wrong order)
- Move to next task while either review has open issues

## Handling Issues

### If Subagent Asks Questions

The subagent's question appears in its final message. Answer clearly and completely in a re-dispatch with the answer added to the prompt. Don't rush them into implementation.

### If Reviewer Finds Issues

- Dispatch a `general-purpose` fix agent with the specific issues
- Re-dispatch the same reviewer to review again
- Repeat until approved
- Don't skip the re-review

### If Subagent Fails a Task

- Dispatch a new fix agent (`general-purpose`) with specific instructions about what went wrong
- Don't try to fix manually in the controller session (context pollution)

## Efficiency Notes

**Why fresh subagent per task:**
- Prevents context pollution from accumulated state
- Each subagent gets clean, focused context
- No confusion from prior tasks' code or reasoning

**Why two-stage review:**
- Spec review catches under/over-building early
- Quality review ensures the implementation is well-built
- Catches issues before they compound across tasks

**Cost trade-off:**
- More Agent invocations (implementer + 2 reviewers per task)
- But catches issues early (cheaper than debugging compounded problems later)

**Parallelism:** Independent tasks (no shared files) can have their implementers dispatched concurrently — put multiple Agent tool calls in a single response. Never parallelize tasks that touch the same files.

## Integration with Other Skills

### With plan

This skill EXECUTES plans created by the `plan` skill:
1. User requirements → `plan` → implementation plan
2. Implementation plan → `subagent-driven-development` → working code

### With test-driven-development

Implementer subagents should follow TDD:
1. Write failing test first
2. Implement minimal code
3. Verify test passes
4. Commit

Include TDD instructions in every implementer prompt.

### With requesting-code-review

The two-stage review process IS the code review. For the final integration review and pre-commit gate, use the `requesting-code-review` skill's verification pipeline (security scan + baseline tests + independent reviewer).

### With systematic-debugging

If a subagent encounters bugs during implementation:
1. Follow the `systematic-debugging` process
2. Find root cause before fixing
3. Write regression test
4. Resume implementation

## Example Workflow

```
[Read plan: .claude/plans/auth-feature.md]
[TaskCreate for 5 tasks]

--- Task 1: Create User model ---
[Agent general-purpose: implement task 1]
  Implementer final msg: "Should email be unique?" (assumed yes, implemented, 3/3 tests passing, committed)

[Agent Explore: spec review task 1]
  Spec reviewer final msg: "PASS"

[Agent Explore: quality review task 1]
  Quality reviewer final msg: "APPROVED"

[TaskUpdate task-1 → completed]

--- Task 2: Password hashing ---
[Agent general-purpose: implement task 2]
  Implementer final msg: implemented, 5/5 tests passing.

[Agent Explore: spec review task 2]
  Spec reviewer final msg: "FAIL - Missing: password strength validation (spec says min 8 chars)"

[Agent general-purpose: fix]
  Fix agent: Added validation, 7/7 tests passing.

[Agent Explore: spec review task 2 again]
  Spec reviewer final msg: "PASS"

[Agent Explore: quality review task 2]
  Quality reviewer final msg: "Important: Magic number 8, extract to constant. REQUEST_CHANGES"

[Agent general-purpose: fix]
  Fix agent: Extracted MIN_PASSWORD_LENGTH constant.

[Agent Explore: quality review task 2 again]
  Quality reviewer final msg: "APPROVED"

[TaskUpdate task-2 → completed]

... (continue for all tasks)

[After all tasks: Agent Explore final integration review]
[Bash: pytest tests/ -q  → all passing]
[Done!]
```

## Remember

```
Fresh Agent subagent per task (general-purpose implements, Explore reviews)
Two-stage review every time
Spec compliance FIRST
Code quality SECOND
Never skip reviews
Catch issues early
```

**Quality is not an accident. It's the result of systematic process.**
