# Commands Reference

## `scripts/check.py` — 主审查入口

### 子命令

| 命令 | 作用 |
|---|---|
| `init` | 生成默认配置到当前目录 |
| `run` | 执行一次 PRD 审查 |
| `demo` | 内置离线 demo（用 examples/ 数据） |

### `check.py run` 参数

| 参数 | 类型 | 说明 |
|---|---|---|
| `--prd-url` | str | **必填**。PRD 的飞书 URL 或本地文件路径 |
| `--config` | path | 配置文件路径（默认 `references/dimensions-default.yaml`） |
| `--mode` | choice | `full` / `quick` / `structural-only` / `historical-only` / `cross-doc-only` |
| `--post-comments` | flag | 启用评论锚定（dry-run 下仅预览） |
| `--create-tasks` | flag | 启用待办分派 |
| `--send-im` | chat_id | 推送 IM 卡片的群 id |
| `--output` | choice | `json` / `markdown`（默认 markdown） |
| `--output-dir` | path | 报告输出目录（默认 `./out`） |
| `--tech-spec` | url/path | 技术方案路径，启用跨文档校验 |
| `--test-case` | url/path | 测试用例路径 |
| `--related-wiki` | space_id | 历史 PRD 检索范围（可多次指定） |
| `--related-base` | url | Bug 多维表 URL |
| `--examples-dir` | path | 离线模式历史 PRD 目录 |
| `--bugs-file` | path | 离线模式 bugs.json |
| `--offline` | flag | 离线模式（不连飞书） |
| `--execute` | flag | 关闭 dry-run，真实写入飞书 |
| `--verbose` | flag | 输出过程日志 |

### 使用示例

```bash
# 最小调用：本地 PRD 做 10 维度结构化审查
python3 scripts/check.py run --prd-url ./my-prd.md --mode structural-only

# 完整流程：历史教训 + 跨文档 + 评论回写 + 任务分派
python3 scripts/check.py run \
  --prd-url https://xxx.feishu.cn/docx/XXX \
  --tech-spec https://xxx.feishu.cn/docx/YYY \
  --test-case https://xxx.feishu.cn/docx/ZZZ \
  --related-wiki <wiki-space-id> \
  --post-comments --create-tasks --send-im <chat-id> \
  --execute

# 离线 demo
PRD_SENTRY_OFFLINE=1 python3 scripts/check.py demo
```

## `scripts/pre_review.py` — 评审会联动

```bash
python3 scripts/pre_review.py \
  --meeting <event-id> \
  --hours-before 2 \
  [--wait] \
  [--notify-channel <chat-id>] \
  [--execute]
```

自动流程：
1. 从日程读 PRD / 技术方案 / 测试用例链接
2. 会前 N 小时触发完整审查（`--wait` 开启定时等待）
3. 推送 IM 卡片给参会人
4. 高风险转待办

## 退出码规范（供 CI / 审批流使用）

| Code | 含义 |
|---|---|
| `0` | PASS，verdict=pass 且无降级 |
| `1` | 致命错误（PRD 读取失败、配置缺失） |
| `2` | 参数错误 / 未登录 |
| `3` | BLOCKED，verdict=blocked（建议审批打回） |
| `4` | 部分 reviewer 降级，产出可用但不完整 |

审批流集成示例：
```bash
python3 scripts/check.py run --prd-url "$PRD" --mode quick
EXIT=$?
if [ $EXIT -eq 3 ]; then
  echo "PRD 严重缺失，打回审批"
  exit 1
fi
```
