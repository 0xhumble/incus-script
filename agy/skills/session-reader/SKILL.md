---
name: session-reader
description: 读取本工具或其他 AI agent 工具的会话对话（全文或指定区段）。当需要回读当前会话，或按会话 ID / 对话片段读取其他会话时使用。
---

# 1. 定位会话 `.jsonl` 文件

## Antigravity

根据上下文中的 `App Data Directory` 与 `<conversation-id>` 定位日志文件：

```text
<App Data Directory>/brain/<conversation-id>/.system_generated/logs/transcript_full.jsonl
```

## Claude Code

根据对话片段，用 `rg` 搜索 `~/.claude/projects/` 下的主会话文件 `~/.claude/projects/<project>/<session-id>.jsonl`（排除 `<session-id>/subagents/` 与 `<session-id>/tool-results/`），并核对两点：

1. **命中真实对话**：片段出现在实际对话中，而非仅出现在其他会话的工具参数或返回结果里。
2. **会话中途切换文件**：切换文件时只会把当前活跃上下文复制到新 `.jsonl` 文件，分两种情况处理：
   - **切换前未压缩**：完整历史会一并复制，导致多个文件命中；按修改时间和轮次范围选最新且完整的一份。
   - **切换前已压缩**：压缩前的轮次仅保留在旧文件中，新文件以该次 `compact_boundary` / `isCompactSummary: true` 记录开头，并与旧文件共享同一 `uuid`。需要更早轮次时，在项目目录下搜索该开头记录的 `uuid` 定位前序文件，按先后顺序解析。

# 2. 解析并载入上下文

解析命令（[parse_session.py](./scripts/parse_session.py)，`<skill-dir>` 为本 skill 所在目录）：

```text
uv run --no-project python "<skill-dir>/scripts/parse_session.py" <antigravity|claude> "<session_file_path>"
```

输出格式：按时间顺序排列，每条消息以 `=== [<n>] USER ===` 或 `=== [<n>] ASSISTANT ===` 标头开头。

## 读取完整会话

直接运行解析命令输出到 stdout。若输出过长被宿主截断到临时文件，继续读取该临时文件的剩余部分，使完整对话进入上下文。

## 只读指定区段

仅在当前具备 subagent 工具时可用。

1. **输出到临时文件**：将解析结果重定向到临时 UTF-8 文件 `<parsed_file_path>`。
2. **交由 subagent 定位与摘要**：调用 subagent 通读 `<parsed_file_path>`，返回：
   - **目标位置**：各目标区段在 `<parsed_file_path>` 中的消息序号范围（`[<start>]–[<end>]`）和行号范围（`<start_line>–<end_line>`），不复制原文。
   - **其余区间摘要**：对目标区段之外的每个连续区间分别给出独立摘要，并标注对应的序号与行号范围。
3. **读入目标原文**：按返回的行号范围从 `<parsed_file_path>` 读取目标区段全文进入上下文。
