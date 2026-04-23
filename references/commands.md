# Commands Reference

## `scripts/gather.py` — 数据采集(不调 LLM)

### 子命令

| 命令 | 作用 |
|---|---|
| `run` | 采集指定 PRD 的所有数据 |
| `demo` | 内置离线 demo(用 examples/) |

### `gather.py run` 参数

| 参数 | 类型 | 说明 |
|---|---|---|
| `--prd-url` | str | **必填**。PRD 飞书 URL 或本地文件路径 |
| `--config` | path | 配置文件路径(默认 `references/dimensions-default.yaml`) |
| `--tech-spec` | url/path | 技术方案路径,启用跨文档校验 |
| `--test-case` | url/path | 测试用例路径 |
| `--related-wiki` | space_id | 历史 PRD 检索范围(可多次) |
| `--examples-dir` | path | 离线模式历史 PRD 目录 |
| `--bugs-file` | path | 离线模式 bugs.json |
| `--offline` | flag | 离线模式(不连飞书) |

输出 JSON 到 stdout,包含:`prd` / `historical_prds` / `bugs_by_prd` / `tech_spec` / `test_case` / `dimensions` / `thresholds` / `prompts{structural, historical, cross_doc}` / `_agent_guide`。

退出码:
- `0` 成功
- `1` 采集失败(GatherError)
- `2` 参数错误 / 文件不存在

### 使用示例

```bash
# 离线 demo
python3 scripts/gather.py demo > bundle.json

# 最小调用
python3 scripts/gather.py run --prd-url ./my-prd.md > bundle.json

# 完整采集
python3 scripts/gather.py run \
  --prd-url     https://xxx.feishu.cn/docx/XXX \
  --tech-spec   https://xxx.feishu.cn/docx/YYY \
  --test-case   https://xxx.feishu.cn/docx/ZZZ \
  --related-wiki <wiki-space-id> \
  > bundle.json
```

## `scripts/write.py` — 回写 dispatcher

Agent 完成分析后,把结果回写到飞书/磁盘。默认 `dry_run`,加 `--execute` 才真落地。

### 子命令 1:`comments` — 评论锚定

```bash
python3 scripts/write.py comments \
  --prd <prd.json> \
  --findings <findings.json> \
  [--confidence-threshold 0.7] [--max 10] [--execute]
```

- `--prd`:PRD JSON(通常是 gather.py 输出里的 `prd` 字段,单独存成文件)
- `--findings`:Agent 分析产出的 findings 数组,每项需含 `issue / anchor_text / suggestion / confidence / severity`
- 路径支持 `-`(从 stdin 读)

### 子命令 2:`im-card` — 飞书交互卡片

```bash
python3 scripts/write.py im-card \
  --prd <prd.json> \
  --result <review-result.json> \
  --receive-id <chat_id-or-open_id> \
  [--receive-id-type chat_id|open_id|user_id|union_id|email] \
  [--only-build] [--execute]
```

- `--only-build` 只输出卡片 JSON 不推送
- 未传 `--execute` 时只生成卡片,打印到 stdout 预览

### 子命令 3:`tasks` — 创建待办

```bash
python3 scripts/write.py tasks \
  --risks <top-risks.json> \
  --prd-url <url> \
  [--rules <assignee-rules.json>] \
  [--default-assignee <open_id>] \
  [--execute]
```

### 子命令 4:`render` — markdown 报告

```bash
python3 scripts/write.py render \
  --result <review-result.json> \
  [--out <path.md>]            # 不填则打印到 stdout
```

## 典型端到端(Agent 视角)

```bash
# 1. 采集
python3 scripts/gather.py run --prd-url https://xxx.feishu.cn/docx/X > bundle.json

# 2. Agent 读 bundle.json,按 prompts 做分析,产出 findings.json / result.json / top-risks.json
#    (这一步在 Agent 自己的上下文里完成)

# 3. 保存 PRD 单独一份(write.py 的 --prd 入参)
python3 -c "import json; d=json.load(open('bundle.json',encoding='utf-8')); \
  json.dump(d['prd'],open('prd.json','w',encoding='utf-8'),ensure_ascii=False)"

# 4. 回写
python3 scripts/write.py comments --prd prd.json --findings findings.json
python3 scripts/write.py tasks    --risks top-risks.json --prd-url https://xxx.feishu.cn/docx/X
python3 scripts/write.py im-card  --prd prd.json --result result.json --receive-id <chat_id>
python3 scripts/write.py render   --result result.json --out out/report.md

# 5. 检查预览后加 --execute 真落地
```
