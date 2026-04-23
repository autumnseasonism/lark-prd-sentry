# 飞书权限 Scope 速查

本 skill 使用的 lark-cli 命令及所需 scope：

## 文档

| 操作 | scope | 命令 |
|---|---|---|
| 读取 docx 正文 | `docs:document:readonly` | `lark-cli docs docx +get-content` |
| 读取文档 blocks | `docs:document:readonly` | `lark-cli api GET /open-apis/docx/v1/documents/{id}/blocks` |
| 创建文档评论（锚定 block） | `docs:document:comment` | `lark-cli api POST /open-apis/drive/v1/files/{token}/comments?file_type=docx` |
| 读取评论 | `docs:document:comment:readonly` | - |

## 知识库（搜索历史 PRD）

| 操作 | scope | 命令 |
|---|---|---|
| 搜索云空间文档 | `docs:document:readonly` | `lark-cli docs +search --query <kw>` |
| 搜索知识库 | `wiki:wiki:readonly` | `lark-cli wiki +search` |
| 读取知识空间节点 | `wiki:wiki:readonly` | `lark-cli wiki node get` |

## 多维表格（Bug 记录）

| 操作 | scope | 命令 |
|---|---|---|
| 读取记录 | `bitable:app:readonly` | `lark-cli base +records --app-token X --table-id Y` |
| 读取字段定义 | `bitable:app:readonly` | `lark-cli base fields list` |

## 日历（评审会联动）

| 操作 | scope | 命令 |
|---|---|---|
| 读取日程 | `calendar:calendar:readonly` | `lark-cli calendar events get --event-id X` |
| 读取日历参会人 | `calendar:calendar:readonly` | 随日程查询返回 |

## IM（卡片推送）

| 操作 | scope | 命令 |
|---|---|---|
| 发送卡片消息 | `im:message:send_as_bot` | `lark-cli im msg send --msg-type interactive` |

## 任务（待办分派）

| 操作 | scope | 命令 |
|---|---|---|
| 创建任务 | `task:task` | `lark-cli task +create --summary X --assignee Y` |

## 审批（流程卡点）

| 操作 | scope | 命令 |
|---|---|---|
| 查询审批实例 | `approval:approval` | `lark-cli approval instances get` |
| 审批动作（通过/打回） | `approval:approval` | `lark-cli approval +action` |

## 最小 scope 推荐组合

**只读演示模式**（不回写任何内容）：
- `docs:document:readonly`
- `wiki:wiki:readonly`
- `bitable:app:readonly`
- `calendar:calendar:readonly`

**完整落地模式**（含评论/任务/IM 推送）：
以上全部 + `docs:document:comment`, `task:task`, `im:message:send_as_bot`

## scope 不足时的降级

| 缺少 | 影响 | 降级表现 |
|---|---|---|
| `docs:document:comment` | 无法回写评论 | 报告中显示评论，但不执行 |
| `task:task` | 无法建待办 | 报告中列出任务，但不创建 |
| `im:message:send_as_bot` | 无法推送 IM | 报告生成但不推送 |
| `wiki:wiki:readonly` | 搜不到历史 PRD | 历史复盘跳过，跳到纯结构化审查 |
| `bitable:app:readonly` | 读不到 Bug | 历史复盘不含 Bug 依据 |

所有降级走的都是模块级熔断（core.py），产出仍可用，但会返回 exit_code=4。
