---
name: openclaw-ollama-step-thinker
description: 面向 OpenClaw + Ollama 原生 API + Qwen3.5 35B 等中小模型的保守型工具调用稳定 Skill。用于 XML-like/tag-wrapped tool call 不稳定、结构轻微损坏、多工具同轮输出导致漏执行等场景；强制每轮一个 tool call、每步执行后重新思考、低风险修复失败即重生。
---

# OpenClaw Ollama Step Thinker

用于在小模型工具调用不稳定时，执行“单步、保守、可恢复”的工具循环。

## 执行流程

1. 先使用 `references/prompt-templates.md` 中的 **pre-think** 模板，要求模型只规划“下一小步”。
2. 当前轮最多接收一个 tool call。
3. 如结构异常，调用 `scripts/repair_toolcall.py` 修复。
4. 修复成功则执行修复后的单个调用。
5. 修复失败则使用重生模板，要求模型重新生成且仅生成一个 tool call。
6. 工具执行后，立即使用 **post-think** 模板重新思考下一步。
7. 循环直至目标完成、达到轮数上限，或可直接回答。

## 硬约束

- 每轮**只允许一个** tool call。
- 若输出多个调用，只保留第一个合法调用。
- 强制遵循 **think → one tool → result → think again**。
- 优先稳定性，不追求最少轮数。
- 本 Skill 主流程仅面向 Ollama 原生 API，不依赖 `/v1` 兼容路径。

## 何时调用修复脚本

当出现下列问题时，调用：
`python scripts/repair_toolcall.py --input-text "..." [--tools tool1,tool2]`

- 缺少 `<tool_call>` 或 `</tool_call>`。
- `tool_call` 标签尖括号不完整。
- 正文与工具调用混杂，解析层无法稳定抽取。
- 同一轮出现多个调用，需要裁剪为第一个合法块。
- JSON 仅有轻微可确定修复问题（如尾逗号）。

脚本采用保守策略：不确定时直接失败，不猜测。

## 修复失败策略

当脚本返回失败时：

1. 禁止执行坏结构。
2. 使用 `references/prompt-templates.md` 的重生模板。
3. 强制模型仅输出一个 `<tool_call>...</tool_call>`，不带正文。
4. 重新校验后再继续循环。

## 上下文策略

默认采用 `references/context-policy.md`：

- `max_recent_thoughts = 3`
- `keep_tool_result = 2`
- 永久保留用户目标与约束
- 更早结果摘要化，避免上下文膨胀

## 参考索引

- 循环与终止条件：`references/loop-policy.md`
- 修复边界与失败条件：`references/repair-rules.md`
- 上下文保留：`references/context-policy.md`
- 提示词模板：`references/prompt-templates.md`

## 打包与交付（避免二进制入库）

- 仓库内仅保存 Skill 源文件，不提交 `skill.zip` 这类二进制产物。
- 需要分发时，在本地临时打包：
  - `zip -r skill.zip openclaw-ollama-step-thinker`
- 将生成的压缩包作为发布附件或消息附件传递，不要作为 Git 跟踪文件提交。

