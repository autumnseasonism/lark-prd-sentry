#!/usr/bin/env python3
"""
LLM Provider 连通性测试
- 离线模式：验证所有 provider 能被正确构造（预设表不缺字段）
- 在线模式：对已配置 API Key 的 provider 做一次真实调用
用法：
  python3 scripts/llm_test.py                   # 所有 provider 结构性测试
  python3 scripts/llm_test.py --live            # 对有 key 的 provider 真实调用
  python3 scripts/llm_test.py --provider deepseek --live
"""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass

from llm_client import LLMClient, LLMError, PROVIDERS


TEST_PROMPT = "请输出一个 JSON 对象：{\"greeting\": \"你好\", \"ok\": true}。只输出 JSON，不要有其他文字。"


def structural_check():
    """所有 provider 预设配置完整性检查。"""
    print("━━ Provider 预设完整性 ━━")
    pass_cnt = 0
    fail_cnt = 0
    for name, preset in PROVIDERS.items():
        required_keys = ["style"]
        missing = [k for k in required_keys if k not in preset]
        if missing:
            print(f"  ❌ {name:14s} 缺字段: {missing}")
            fail_cnt += 1
            continue

        # 在 offline 模式下构造应该成功
        try:
            client = LLMClient(
                provider=name,
                base_url=preset.get("base_url") or "http://example.com/v1",
                offline_mode=True,
            )
            api_env = preset.get("api_key_env", "(无需 key)" if preset["style"] == "lark-cli" else "?")
            style = preset["style"]
            default_model = preset.get("default_model", "") or "(需填 model)"
            print(f"  ✅ {name:14s} style={style:11s} env={api_env:24s} model={default_model}")
            pass_cnt += 1
        except Exception as e:
            print(f"  ❌ {name:14s} 构造失败: {e}")
            fail_cnt += 1

    print(f"\n预设检查: {pass_cnt} 个可用 / {fail_cnt} 个异常")
    return fail_cnt == 0


def mock_check():
    """mock 响应覆盖三种 reviewer prompt。"""
    print("\n━━ Mock 响应覆盖 ━━")
    client = LLMClient(provider="anthropic", offline_mode=True)
    cases = [
        ("结构化", "对 PRD 做逐维度审查，维度包括用户场景完整性等"),
        ("历史教训", "你是负责把历史教训注入新 PRD 评审的 AI。历史相似 PRD 及其问题：..."),
        ("跨文档", "请做跨文档一致性校验：PRD 与技术方案、测试用例的矛盾"),
    ]
    for name, prompt in cases:
        result = client.call_json(prompt)
        if "error" in result:
            print(f"  ❌ {name}: mock 未匹配 → {result['error']}")
            return False
        keys = list(result.keys())[:3]
        print(f"  ✅ {name}: keys={keys}")
    return True


def live_check(providers: list[str] | None = None):
    """对已配置 API Key 的 provider 做一次真实调用。"""
    print("\n━━ Live 连通性测试 ━━")
    targets = providers or list(PROVIDERS.keys())
    pass_cnt = 0
    skip_cnt = 0
    fail_cnt = 0
    for name in targets:
        if name not in PROVIDERS:
            print(f"  ❓ {name}: 未知 provider")
            continue
        preset = PROVIDERS[name]
        env_name = preset.get("api_key_env", "")
        has_key = bool(env_name and os.getenv(env_name)) or bool(preset.get("api_key_default"))
        if preset["style"] == "lark-cli":
            print(f"  ⏭  {name}: 跳过（lark-ai 需企业内部接入测试）")
            skip_cnt += 1
            continue
        if not has_key:
            print(f"  ⏭  {name}: 未设置 {env_name}，跳过")
            skip_cnt += 1
            continue
        if not preset.get("default_model"):
            print(f"  ⏭  {name}: 未配 default_model，跳过（需显式指定）")
            skip_cnt += 1
            continue

        try:
            client = LLMClient(provider=name, verbose=False)
            result = client.call_json(TEST_PROMPT)
            ok = "greeting" in result or "ok" in result
            if ok:
                print(f"  ✅ {name:14s} → {json.dumps(result, ensure_ascii=False)[:80]}")
                pass_cnt += 1
            else:
                print(f"  ⚠️  {name:14s} 返回但无预期字段: {result}")
                pass_cnt += 1
        except LLMError as e:
            print(f"  ❌ {name:14s} {str(e)[:120]}")
            fail_cnt += 1
        except Exception as e:
            print(f"  ❌ {name:14s} 未捕获异常: {e}")
            fail_cnt += 1

    print(f"\nLive 测试: {pass_cnt} 通过 / {skip_cnt} 跳过 / {fail_cnt} 失败")
    return fail_cnt == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="对已配置 key 的 provider 做真实调用")
    ap.add_argument("--provider", help="仅测试指定 provider")
    args = ap.parse_args()

    print("🧪 LLM Client 测试\n")
    ok1 = structural_check()
    ok2 = mock_check()
    ok3 = True
    if args.live:
        ok3 = live_check([args.provider] if args.provider else None)
    else:
        print("\n(跳过 live 测试 — 加 --live 启用)")

    print("\n" + "=" * 60)
    if ok1 and ok2 and ok3:
        print("🎉 全部通过")
        sys.exit(0)
    else:
        print("❌ 存在失败项")
        sys.exit(1)


if __name__ == "__main__":
    main()
