---
name: vet-llm-reseller
description: Evaluate the trustworthiness of third-party LLM API reseller platforms (New-API/One-API based intermediaries). Assess risk of model substitution, check business legitimacy, and provide actionable recommendations.
trigger:
  - User asks "is xyz.com legit?" for an LLM API reseller platform
  - User wants to verify a third-party API key seller before purchasing
  - User found a New-API/One-API based site and wants risk assessment
  - User is concerned about model substitution or being scammed by an API reseller
  - User asks for help choosing between multiple LLM API distribution platforms
tags: [llm, api, reseller, vetting, security, new-api, model-substitution]
---

# Vetting Third-Party LLM API Resellers

Many small platforms use [New-API](https://github.com/QuantumNous/new-api) or [One-API](https://github.com/songquanpeng/one-api) as a backend to resell LLM API access (GPT-4, Claude, DeepSeek, etc.). While some are legitimate, the risk of **model substitution** (charging for GPT-4 but routing to a cheaper model) is real.

## Investigation Checklist

### Phase 1: Surface-Level Reconnaissance

| Check | What to look for |
|---|---|
| **Homepage** | Is it a default New-API skin? Minimal customization = lower effort operation |
| **About / Documentation** | Do they have real docs, or just stock New-API help pages? |
| **Model list** | Are models clearly listed with pricing? Or vague promises? |
| **Pricing** | If pricing matches official API rates exactly — how do they make money? |
| **Contact methods** | Enterprise WeChat (企业微信) > personal WeChat > QQ group > nothing |
| **Sales channel** | Taobao store (buyer protection) > no store at all (highest risk) |
| **Company info** | Any business registration / ICP filing / real company name? |

### Phase 2: Business Legitimacy Check

Look for these in order:

1. **ICP 备案** — Chinese mainland servers must display it in the footer. Missing = hosted overseas (common but means no Chinese legal recourse)
2. **淘宝店/企业店** — Provides buyer protection for refunds. Check store age and reviews
3. **企业微信客服** — Legitimate business communication channel. Harder to fake than personal accounts
4. **飞书/语雀文档** — Enterprise-level documentation tools (feishu.yuque). Guest accounts are weaker signal than verified org accounts
5. **Domain WHOIS** — Check registration date. Recently registered (< 6 months) = higher risk

### Phase 3: Technical Model Verification

If the user decides to test, suggest these methods:

```
Prompt to detect model identity:
"请用三个自然段介绍你自己，包括你的训练截止日期、创建公司、最新版本号。
 然后描述一件2026年4月发生的重大新闻。"

Example expected answers:
- GPT-4: "I'm OpenAI's GPT-4, knowledge cutoff..."
- DeepSeek: "我是DeepSeek，由深度求索公司创建..."
- Claude: "I'm Claude, created by Anthropic..."
```

| Method | What it detects |
|---|---|
| **Self-identification prompt** | Different models have distinct self-introductions |
| **Knowledge cutoff comparison** | GPT-4 → Apr 2025, DeepSeek V3 → Feb 2025, Claude → Jan 2025 |
| **Code output style** | Different models format code differently; test with LeetCode-style problems |
| **Response speed** | GPT-4 is slower than GPT-3.5/DeepSeek; if it's too fast for a $20 model, be suspicious |
| **logprobs analysis** | Token probability distributions differ by model (advanced, requires API logprobs support) |
| **Small batch test** | Buy minimum amount first, run 10-20 varied prompts, compare quality against known-good API |

### Phase 4: Risk Categorization

Assign a risk level:

- **Low risk**: Taobao store + verified customer reviews + transparent pricing + responsive enterprise WeChat support + operates >1 year
- **Medium risk**: Has sales channel + documentation + support, but no company registration or ICP. Test before committing
- **High risk**: No sales channel, only personal payment (支付宝转账/微信转账), no documentation, domain registered <6 months, vague model info. **Do not use**

### Common Red Flags

- ⚠️ No transparent pricing — "联系客服询价" (contact for pricing)
- ⚠️ Price significantly below official rates for premium models (GPT-4, Claude Opus)
- ⚠️ Only accepts personal transfer (个人转账) with no buyer protection
- ⚠️ Documentation is a copy-paste of New-API defaults with branding swapped
- ⚠️ No public system announcements or status page
- ⚠️ Cannot provide independent logs/quota tracking (query.xiaoai.plus-style tools are a positive sign)

### What to Tell the User

1. **Start small** — never buy more than the minimum amount for first test
2. **Test with identifying prompts** before trusting the service
3. **Prefer platforms with buyer protection** (Taobao, official stores)
4. **Consider legitimate alternatives**: official Chinese AI platforms (阿里云百炼、火山方舟、百度千帆、DeepSeek 官方) provide transparent pricing for domestic models
5. **No platform can fully guarantee no model substitution** — it's a trust business

### Pitfalls

- Even a "pass" on all checks doesn't guarantee the platform won't substitute models later (bait-and-switch)
- New-API admins can change model routing at any time in the dashboard — this is invisible to end users
- Some platforms use a legitimate upstream (e.g., Azure OpenAI proxy) for high-tier customers and cheap models for free/low-tier — verify at the tier you'll actually use
- Beware of fake positive reviews — small platforms often manufacture them
