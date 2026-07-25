---
name: workflow-loop-engineering
description: "强制闭环开发流程。任何非 trivial 任务（>30 行代码、涉及外部依赖、GUI、网络）必须走完整循环。每个 Loop 有明确出口条件，不满足就循环，禁止跳步。Claude Code 适配版——子代理用 Agent 工具，澄清用 AskUserQuestion，计划用 EnterPlanMode。"
version: 2.0.0
author: adapted from Hermes workflow-loop-engineering for Claude Code
license: MIT
platforms: [linux, macos, windows]
---

# Workflow + Loop Engineering（Claude Code 适配）

## 核心原则

**不是单向流水线，是闭环循环。每个环节必须验证通过才能前进。**

Claude Code 的工具映射：

| 原概念 | Claude Code 工具 |
|---|---|
| 子 Agent / 委托编码 | `Agent` 工具（`subagent_type: general-purpose`）；并行 = 一条消息里发多个 Agent 调用 |
| 澄清需求 `clarify()` | `AskUserQuestion` |
| 计划 | `EnterPlanMode` / `ExitPlanMode`，配合 `plan` skill |
| 任务跟踪 | `TaskCreate` / `TaskUpdate` |
| 编辑代码 | `Edit` / `Write` |
| 跑命令 / 验证 | `Bash` |
| 搜索 | `Grep` / `Glob`，或 codegraph MCP |

## 任务分级（按复杂度选择流程）

不是所有任务都要走完整 6 Loop。按变更规模选择：

| 级别 | 触发条件 | 走哪些 Loop | 谁执行 |
|------|---------|------------|--------|
| **L0 — 微调** | ≤50 行，单文件，无新依赖 | Loop 0 → Loop 3 → Loop 5 | 自己动手（Edit + Bash） |
| **L1 — 常规** | 50-200 行，多文件，可能有新依赖 | 完整 6 Loop | 自己或 Agent 子代理 |
| **L2 — 大项目** | >200 行，多模块，新架构 | 完整 6 Loop + 子代理两阶段审查 | `Agent` 子代理并行实现 |

**L0 跳过的 Loop 及其原因：**
- Loop 1 (spike)：改动范围小，不需要原型验证
- Loop 2 (plan)：任务本身简单，口头确认即可
- Loop 4 (code review)：如果改动确实简单（如修改配置常量），可跳过；否则走 `/simplify` 快速审查

## 审查层级（避免重复审查）

三个审查机制，各有定位，互不替代：

```
子代理两阶段审查（per task，L2 用）
  └─ 每个子代理任务完成后，再起一个 Agent 子代理做审查
  └─ 规格审查（spec compliance）→ 质量审查（code quality）
  └─ 定位：实现中审查，每个子任务必做

requesting-code-review（最终门禁）
  └─ 全部 task 完成后跑一次
  └─ 安全扫描 + lint + 独立审查
  └─ 定位：提交前最终验证，通过后才能 commit

simplify-code（事后清理）
  └─ 用户主动触发（说 "simplify" 时）
  └─ 3 个并行 Agent reviewer：复用 / 质量 / 效率
  └─ 定位：已完成代码的优化清理，非阻塞流程
```

**禁止：** 在子代理两阶段审查后再跑 RCR 作为同一个 task 的审查——这是重复。RCR 只在全部 task 完成后跑一次。

## 6-Loop 流程

```
需求输入
 │
 ├─ LOOP 0: 需求确认（brainstorming skill）
 │   工具: brainstorming skill + AskUserQuestion
 │   出口: 用户说「对，就这样」或「可以了」
 │   禁止: 用户没说清楚就假设、脑补
 │
 ├─ LOOP 1: 原型验证（spike skill）
 │   工具: spike skill + Bash
 │   规则: ≤50 行代码，只测核心链路
 │   出口: 核心链路跑通（有真实工具输出，不是 mock）
 │   禁止: 原型阶段写完整功能
 │
 ├─ LOOP 2: 任务拆分（plan skill）
 │   工具: EnterPlanMode + plan skill + TaskCreate
 │   规则: 每个子任务 ≤50 行变更，有明确输入/输出/验证方式
 │   出口: 全部子任务可独立验证，ExitPlanMode 获用户批准
 │   禁止: 超过 3 步不拆、不确定验证方式就开工
 │
 ├─ LOOP 3: TDD 编码（test-driven-development）
 │   工具: TDD skill + Edit/Write + Bash（跑测试）；大块用 Agent 子代理
 │   规则: RED → GREEN → REFACTOR，每个子任务独立循环
 │   出口: 该子任务的测试全部通过 + 重构完成
 │   禁止: 先写实现后补测试、跳过重构
 │
 ├─ LOOP 4: 代码审查
 │   规则:
 │     • 大项目 (L2): 子代理两阶段审查 (per task) + RCR 最终门禁 (全 task 完成后一次)
 │     • 常规 (L1): RCR 最终门禁
 │     • 微调 (L0): 可选，简化审查或跳过
 │   工具: Agent 子代理（审查者）+ requesting-code-review skill
 │   出口: 审查通过，无阻塞问题
 │   禁止: 自己写自己审；子代理审查后再跑 RCR 作为同一 task 的重复审查
 │
 └─ LOOP 5: 交付验证
    工具: Bash 实际运行，不是「应该能跑」
    规则: 完整测试套件通过 + 用户确认可用
    出口: 用户说「好了」
    禁止: 凭想象说「应该没问题」
```

## 委托规则

| 任务类型 | 谁来做 | 工具 |
|---------|--------|------|
| 大项目编码（>100行变更、多文件） | Agent 子代理 | `Agent`（`subagent_type: general-purpose`，可并行发多个） |
| 常规小改动（<50行、单文件） | 自己动手 | `Edit` / `Write` + `Bash` |
| 代码审查 | 另一个 Agent 子代理 | `Agent`（独立上下文，避免自己审自己） |
| 原型验证 | 自己或 Agent 子代理 | `spike` skill + `Bash` |

并行委托要点：在**一条消息里发多个 Agent 工具调用**即可并行；每个子代理给独立、明确的任务描述和验收标准。不要串行等待不必要。

## 跳步检测清单

任何一步以下行为 = 违规，必须退回上一步：

- [ ] Loop 0: 用户没说清楚就假设需求 → 回 Loop 0（用 AskUserQuestion）
- [ ] Loop 1: 原型没跑通就写完整功能 → 回 Loop 0 重新选方案
- [ ] Loop 2: 任务 >3 步没拆、验证方式不明确 → 回 Loop 2
- [ ] Loop 3: 没写测试就写实现 / 跳过重构 → 回 Loop 3
- [ ] Loop 4: 自己审查自己 → 回 Loop 4，起一个 Agent 子代理审
- [ ] Loop 5: 没实际运行就说「能跑」 → 回 Loop 5（用 Bash 跑）

## 反例速查

| 想法 | 真相 |
|------|------|
| 「这个简单，跳过计划直接写」 | 简单需求也会因为理解偏差反复改 |
| 「原型跑通了，直接上完整版」 | 原型只验证链路，不等于架构正确 |
| 「一个小改动不需要子 Agent」 | 自己审查自己 = 审查无效 |
| 「用户大概是要这个意思」 | 回到 Loop 0，用 AskUserQuestion 问清楚 |
| 「测试后面补」 | 不补的。永远不补的。 |

## 和 CLAUDE.md / AGENTS.md 的关系

本 Skill 是 CLAUDE.md / AGENTS.md 的执行层补充：
- CLAUDE.md / AGENTS.md 定义了「什么是对的」（纪律、约定）
- 本 Skill 定义了「怎么做」（循环 + 出口条件）

遇到任何非 trivial 任务，两个文件一起遵守。

## 沟通铁律

- **直接说技术限制，不绕弯** — 方案不可行时，第一句话就说明原因，不要包装
- **呈现多方案** — 2-3 个选项，带优劣说明，让用户选，不替用户做架构决策（用 AskUserQuestion）
- **先确认再动手** — 不确定就问，不要脑补

## 相关 skill

`brainstorming`（Loop 0）、`spike`（Loop 1）、`plan`（Loop 2）、`test-driven-development`（Loop 3）、`subagent-driven-development` + `requesting-code-review`（Loop 4）、`simplify-code`（事后清理）、`systematic-debugging`（出 bug 时）。这些在 Claude Code 里都已可用，组合起来即覆盖完整闭环。
