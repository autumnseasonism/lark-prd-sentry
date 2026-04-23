# LLM Provider 详解

本 skill 支持 16 种 LLM Provider，覆盖 Anthropic / OpenAI / 国产主流 / 本地自托管 / 飞书原生。
除 Anthropic 与 lark-ai 外，其余均走 **OpenAI 兼容 Chat Completions 协议**。

## Provider 速查表

| Provider | 默认模型 | API Key 环境变量 | Base URL |
|---|---|---|---|
| `anthropic` | claude-opus-4-5-20251101 | `ANTHROPIC_API_KEY` | api.anthropic.com |
| `openai` | gpt-4o | `OPENAI_API_KEY` | api.openai.com/v1 |
| `azure` | (填 deployment 名) | `AZURE_OPENAI_API_KEY` | (自定义) |
| `deepseek` | deepseek-chat | `DEEPSEEK_API_KEY` | api.deepseek.com/v1 |
| `qwen` | qwen-max | `DASHSCOPE_API_KEY` | dashscope.aliyuncs.com/compatible-mode/v1 |
| `moonshot` | moonshot-v1-32k | `MOONSHOT_API_KEY` | api.moonshot.cn/v1 |
| `zhipu` | glm-4-plus | `ZHIPUAI_API_KEY` | open.bigmodel.cn/api/paas/v4 |
| `doubao` | (填 endpoint_id) | `ARK_API_KEY` | ark.cn-beijing.volces.com/api/v3 |
| `minimax` | abab6.5s-chat | `MINIMAX_API_KEY` | api.minimax.chat/v1 |
| `yi` | yi-large | `YI_API_KEY` | api.lingyiwanwu.com/v1 |
| `baichuan` | Baichuan4 | `BAICHUAN_API_KEY` | api.baichuan-ai.com/v1 |
| `hunyuan` | hunyuan-pro | `HUNYUAN_API_KEY` | api.hunyuan.cloud.tencent.com/v1 |
| `ollama` | qwen2.5:14b | (无需) | localhost:11434/v1 |
| `vllm` | (填模型) | `VLLM_API_KEY` | localhost:8000/v1 |
| `lark-ai` | lark-ai | 无（走 lark-cli） | 飞书租户内部 |
| `custom` | 任意 | 自定义 env | 自定义 base_url |

## 配置方式

在 `prd-sentry.yaml` 的 `llm:` 段落指定：

```yaml
# 方案 A：Anthropic Claude（推荐，效果最好）
llm:
  provider: anthropic
  model: claude-opus-4-5-20251101
  model_fallback: claude-sonnet-4-5-20250929

# 方案 B：DeepSeek（性价比首选）
llm:
  provider: deepseek

# 方案 C：阿里通义千问
llm:
  provider: qwen
  model: qwen-max-latest

# 方案 D：本地 Ollama（免 key，弱网可用）
llm:
  provider: ollama
  model: qwen2.5:14b

# 方案 E：自建 vLLM/LMDeploy
llm:
  provider: custom
  model: your-model
  base_url: https://llm.your-company.com/v1
  api_key_env: COMPANY_LLM_KEY
  extra_headers:
    X-Team: product
```

## 选型建议

| 场景 | 推荐 | 理由 |
|---|---|---|
| 效果最好，不差钱 | `anthropic` | Claude 在长文推理、格式稳定、指令跟随最强 |
| 性价比（国内） | `deepseek` | 效果接近第一梯队，价格低一个量级 |
| 强合规（数据不出境） | `qwen` / `zhipu` / `doubao` / `hunyuan` | 国内厂商提供等保/数据落地保障 |
| 弱网 / 离线 | `ollama` + qwen2.5 | 本地部署，无依赖 |
| 私有化 | `custom` | 接入自建 vLLM / LMDeploy |

## JSON Mode 兼容性

不同 provider 对 `response_format: {type: "json_object"}` 支持不一：

- ✅ 完整支持：OpenAI GPT-4o+、DeepSeek、Qwen、Kimi、Zhipu GLM-4+
- ⚠️ 部分支持：豆包部分 endpoint、百川、零一
- ❌ 不支持：Ollama 大部分模型、一些旧版本

本 skill 默认 `json_mode=true`。遇到 400/422 会自动去掉 `response_format` 重试一次。

## 连通性测试

```bash
# 所有 provider 预设结构检查（不调真实 API）
python3 scripts/llm_test.py

# 对已设置 API Key 的 provider 真实调用
python3 scripts/llm_test.py --live

# 单测某个 provider
python3 scripts/llm_test.py --provider deepseek --live
```

## 新增 provider

在 `scripts/llm_client.py` 的 `PROVIDERS` 字典里加一行：

```python
"new-provider": {
    "style": "openai",  # 几乎所有国产 / 海外都是这个
    "base_url": "https://api.new-provider.com/v1",
    "api_key_env": "NEW_PROVIDER_API_KEY",
    "default_model": "model-name",
    "default_fallback": "model-name-mini",
},
```

不需要改其他代码。
