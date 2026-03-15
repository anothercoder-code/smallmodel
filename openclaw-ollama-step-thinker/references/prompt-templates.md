# 提示词模板（中文优先，适配 Qwen）

## pre-think
用于工具调用前，只规划一小步。

```text
你当前处于 strict step mode（严格单步模式）。

任务总目标：
{user_goal}

当前已知状态：
{state_summary}

请严格按以下字段输出：
1) GOAL_NOW: 当前这一步要解决的子目标。
2) GAP: 还缺失的关键信息。
3) NEED_TOOL: yes/no。
4) ONE_ACTION: 若 NEED_TOOL=yes，只能给出一个工具及其参数。

硬规则：
- 只规划一步。
- 禁止输出多个 tool call。
- 若不确定，也只能提出一个最有价值的工具动作。
```

## post-think
用于执行完一个工具后，判断是否继续。

```text
你当前处于 strict step mode，且刚完成一轮工具执行。

任务总目标：
{user_goal}

上一轮工具调用：
{last_tool_call}

上一轮工具结果：
{last_tool_result}

请严格按以下字段输出：
1) RESOLVED: 本轮结果解决了什么。
2) REMAINING_GAP: 还缺什么信息。
3) CONTINUE: yes/no。
4) NEXT_ONE_ACTION: 若 CONTINUE=yes，只给出一个下一步工具动作。

硬规则：
- 禁止提出多个工具动作。
- 若信息已足够，设置 CONTINUE=no 并准备直接回答。
```

## regenerate-single-tool-call
用于修复失败后重生。

```text
你上一条工具调用格式无效，且无法安全修复。

请立即重新输出，且只能输出下面这一种格式，不要添加任何其他内容：
<tool_call>{"name":"<tool_name>","arguments":{...}}</tool_call>

硬约束：
- 只能有一个 tool call。
- 标签内必须是合法 JSON。
- 不要输出解释、markdown、额外标签或正文。
```
