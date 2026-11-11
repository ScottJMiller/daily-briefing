> Selected October 31, 2026: **GPT-6 Luna**. The user completed Phase 3 and authorized [Phase 4](phase4.md). The research and measured estimates below remain the decision record.

# Model selection and workload costs

Research date: **October 30, 2026**. Initial cost research made no model calls or downloads. Subsequent [local infrastructure tests](local-model-testing.md) downloaded and compared local candidates and selected **Qwen3.5 9B Q4_K_M on Vulkan**; those infrastructure tests made no cloud calls. The [Phase-3 pilot](phase3.md) now runs the approved local/cloud candidates, with successful Luna API and signed-in Sol reference access. The accepted Phase-2 evidence remains unchanged, with no article refetches. The user approved everything else in this document once the local model was chosen, so that approval is active. The completed [Phase-3 measurements](phase3-results.md) recommend Luna for Phase 4, at approximately $2.12/month including measured inventory and synthesis allowances; the original estimates below remain planning history.

The user has **ChatGPT Plus and Google AI Pro**, and set an **additional cloud budget of at most $5/month**. Existing subscription fees are already paid and are not part of that incremental ceiling. Local inference remains a required test candidate, but has no preference over a cloud model that produces better results cheaply. The production default will follow the Phase-3 quality, repair-time, latency, and cost measurements.

## Measured delivery volume

A temporary, stable copy of the Thunderbird mailbox was read without changing the original or its index. Count messages from the eight configured sender addresses by their Date header in America/New_York, exclude deleted messages, and deduplicate Message-IDs. The window is **October 2–29, 2026**, 28 complete calendar days; October 30 is excluded as a partial day.

| Sender | Messages in 28 days |
| --- | ---: |
| AlphaSignal | 24 |
| The Code | 24 |
| TLDR + TLDR AI, combined sender | 39 |
| Superhuman | 28 |
| Towards Data Science | 15 |
| KDnuggets | 7 |
| Medium | 29 |
| The AI Report | 4 |
| **Total** | **170** |

That is **6.07 emails per calendar day**, with a median of 7, a nearest-rank 90th percentile of 8, and a maximum of 9 in this window. It describes the synchronized folder, not a guarantee of all messages delivered to the account. Other TLDR editions sharing the configured address could also affect the combined count.

Private measurement evidence and input hashes are in [workload.json](../evaluation/private/model-selection/workload.json). The temporary whole-mailbox copy was deleted. No newly selected emails or their bodies were retained by this count.

## From emails to model workload

Email count alone understates the work: KDnuggets, TDS, and Medium require article reading, and every useful library summary exists independently of its selection for the short daily briefing.

Use the accepted 16 fixtures' email-body and readable capture lengths, weighted by each sender's observed delivery frequency. Count identical captured text once per fixture, include reviewed supporting captures, exclude title-only/failed content and newsletter-only paywall article text, and retain email bodies. This is a planning reference: two hand-selected samples per sender are not a representative random survey. Cross-email duplication and selecting fewer links can reduce work; a new layout, more available Medium bodies, or unusually long articles can increase it. The two KDnuggets fixtures also represent different formats, a roundup and a webinar.

For The AI Report, the provisional calculation allows **25% of its previously captured linked-text volume** as selective reading. This is a volume assumption, not an implemented selection rule or a quota. Future selection follows editorial value. Its weekly frequency makes this assumption a small part of total daily cost: the source-plus-email proxy ranges from approximately **145,000 tokens/day** for email-only AI Report coverage to **152,000** if all its earlier captures are included; the 25% scenario is approximately **146,000**.

These token proxies are **character count divided by four**, not provider-tokenizer measurements. Technical text and code can vary substantially. Actual token usage must be recorded during the pilot. Full-text/excerpt captures contain 182 unique readable text hashes with a median length of about 918 words and a 90th percentile of 3,374 words; do not interpret those as 182 independent complete articles.

Budget three end-to-end scenarios, including library records and briefing synthesis:

| Scenario | Input tokens/day | Billed output tokens/day |
| --- | ---: | ---: |
| Light day / tighter selection | 100,000 | 20,000 |
| Planning case | 250,000 | 50,000 |
| Sustained heavy case | 500,000 | 100,000 |

The planning input rounds the 146,000 source-text proxy upward to allow approximately 60,000 tokens of instructions, schemas, selection/tool exchanges and retries, plus approximately 30,000 tokens of library summaries reused for synthesis. The remaining margin accounts for estimation error. The fixture inventory projects roughly 91 candidate records/day before further topic/canonical deduplication; averaging 350 generated tokens per record gives about 32,000 output tokens, with the remaining allowance for coverage/briefing output and modest reasoning. Title-only and excluded records need far less text. These are explicit assumptions to replace with measured usage, not a promise of the final summary length.

Output includes charged reasoning, not just the visible Markdown. OpenAI documents that reasoning tokens are billed at output rates and can be bounded along with visible output using max_output_tokens. A high reasoning setting or repeated agent loops can exceed the planning allowance. [Reasoning documentation](https://developers.openai.com/api/docs/guides/reasoning).

## Current cloud prices and calculated costs

USD, standard synchronous text inference, ordinary bounded requests, all input treated as uncached. Monthly figures use **30 processing days**. They exclude tax, subscriptions, audio, separately requested deep dives, hosted search/storage/compute, and a historical backfill. This is a recurring-work estimate, not the cost of summarizing the entire existing mailbox.

| Model | Input / 1M | Output / 1M | Planning $/day | Light $/month | Planning $/month | Heavy $/month |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-6 Luna | $0.10 | $0.50 | $0.05 | $0.60 | **$1.50** | $3.00 |
| GPT-6.1 Terra | $1.00 | $5.00 | $0.50 | $6.00 | **$15.00** | $30.00 |
| GPT-6.1 Sol | $2.00 | $10.00 | $1.00 | $12.00 | **$30.00** | $60.00 |
| Gemini 3.8 Flash, current promotion | $0.75 | $3.75 | $0.375 | $4.50 | **$11.25** | $22.50 |
| Claude Haiku 5.5, prompts <=100K | $0.10 | $0.50 | $0.05 | $0.60 | **$1.50** | $3.00 |
| Claude Sonnet 5.5 | $2.00 | $10.00 | $1.00 | $12.00 | **$30.00** | $60.00 |

Prices verified from [OpenAI pricing](https://developers.openai.com/api/docs/pricing), [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), and [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing). Haiku's threshold is per request, not per day. Gemini 3.8 Flash's advertised rates double January 1, 2027: the same planning workload becomes **$22.50/month**, heavy $45.00. Do not select it based solely on the temporary price. Free-tier eligibility and model access in this user's accounts have not been verified.

Formula: daily cost = input_tokens / 1,000,000 * input_rate + billed_output_tokens / 1,000,000 * output_rate. A model can use more reasoning tokens or need more repair/retries than another; these equal-volume scenarios compare rates, not proven cost per successful task. For Sol in the planning case, input costs $0.50/day and output another $0.50/day.

GPT-6 Astra would cost approximately $150/month in the planning case at its current $10/$50 rates. It is not the starting candidate for this workload; reconsider only if cheaper candidates cannot meet the quality gates. [OpenAI pricing](https://developers.openai.com/api/docs/pricing).

Direct newsletter/article fetching continues through the project's local requests/curl_cffi reader. It does not require paid hosted search or a provider-managed browser. Model tool definitions, returned text, and repeated context still consume tokens. Summarize a confirmed article once, persist the result, and synthesize from those records instead of resending every full article during each agent turn.

Batch discounts are not included: OpenAI's Batch API offers 50% lower prices with a turnaround window up to 24 hours. It could suit evaluations or non-urgent reading, but should not be assumed suitable for a time-sensitive morning briefing. [Batch documentation](https://developers.openai.com/api/docs/guides/batch).

### Applying the user's existing subscriptions

**ChatGPT Plus:** signed-in Codex includes Sol/Luna access within a shared usage allowance. Use that route for a small Sol quality-reference pilot if available, with no additional purchase or API-key fallback when quota is exhausted. This consumes allowance the user also needs for other work; sufficient capacity for daily newsletter processing is unverified. API-key calls are separately billed. Plus is not eligible for the Pro/Business API-credit benefit. [Plan usage](https://learn.chatgpt.com/docs/pricing), [API credit eligibility](https://developers.openai.com/api/docs/guides/chatgpt-api-credits).

**Google AI Pro:** Google documents $10/month of Google Cloud credits through its linked Developer Program benefit. Eligible credits can offset Gemini API use, but benefit activation, billing-account linkage, credit eligibility/balance, and any other credit-consuming use have not been checked in this account. Prepay accounts must first have a positive prepaid balance; activation may therefore require an upfront payment separate from recurring net usage. These Cloud credits are distinct from Flow/AI generation credits and are not unlimited API access. [Pro benefits](https://support.google.com/googleone/answer/14534406?hl=en), [Gemini billing](https://ai.google.dev/gemini-api/docs/billing).

Assuming all $10 of applicable monthly Cloud credits are available to this project, Gemini 3.8 Flash's current planning estimate becomes **$1.25 additional/month**, but the heavy case becomes $12.50; from January 1, 2027, the planning case becomes $12.50. Thus the promotional price plus credits is not a durable guarantee of meeting the $5 ceiling. Gemini 3.5 Flash-Lite is another possible candidate: $0.30/$2.50 per million input/output gives $6/month planning or $12/month heavy, becoming $0/$2 after an applicable, unspent $10 credit. Neither net estimate assumes the account benefit is already active. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing).

Do not rely on the older Gemini CLI personal-login quota tables: Google's central deprecation notice says consumer Code Assist/Gemini CLI access ended June 18, 2026 and points users to Antigravity. Conflicting older CLI pages do not establish a currently working subscription route. No Google CLI or billing configuration was changed during this research. [Consumer access deprecation](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals).

## Local hardware fit

The supplied machine has a Ryzen 7 7840HS, eight cores/16 threads, integrated Radeon 780M graphics, and ample NVMe storage. During the read-only inspection, Linux reported approximately **25 GiB usable memory and 17 GiB available**, with no swap used. The iGPU shares system memory; it is not an additional pool of dedicated VRAM.

The installed Ollama client reports **0.40.2**. The initial sandbox inspection could not reach the host service, but host-level testing confirmed it is running and loads the existing **qwen2.5:7b**. The installed Vulkan backend detects the 780M; an isolated project instance enables it without changing the system service. Qwen3.5 9B and 4B are now downloaded in the project cache, and both run at 16K context without sampled swap use. See [the measured results](local-model-testing.md).

**Selected local candidate: Qwen3.5 9B, Q4_K_M, through local Ollama/Vulkan.** The downloaded package is about 6.55 GB, with API-reported model digest `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`, recorded separately from the local manifest file SHA-256 in [config/local-model.json](../config/local-model.json). Weight-file size is not total working memory: leave room for context, runtime buffers, the desktop, and shared graphics memory. [Model listing](https://ollama.com/library/qwen3.5:9b).

Start with text-only, one article/bounded batch at a time, one inference request in flight, and a **16,384-token context**. Split longer articles identically for all candidates rather than silently truncating. Inspect the installed model's thinking controls; start with thinking disabled if supported for routine extraction/summaries, then test bounded thinking separately if errors justify it. Ollama supports schema-constrained output, but schema validity is not factual accuracy. [Thinking controls](https://docs.ollama.com/capabilities/thinking), [structured outputs](https://docs.ollama.com/capabilities/structured-outputs).

Ollama's documented ROCm support list does not include the Radeon 780M/7840HS; the host logs confirm that packaged rocBLAS support excludes gfx1103. The installed Vulkan backend works when the iGPU is enabled in the isolated server. Both CPU and Vulkan load the model; Vulkan improves prompt ingestion in the controls while output generation is similar. No new ROCm stack, hardware override, or firmware change was needed. The system service remains unchanged. [Ollama hardware support](https://docs.ollama.com/gpu), [local measurements](local-model-testing.md).

Qwen3.5 4B Q4_K_M, about 3.3 GB in the llama.cpp listing, is a possible faster fallback if 9B latency is impractical. The 27B variant's approximately 17 GB llama.cpp package (20 GB for the other listed backend) leaves little/no memory headroom with the current desktop workload before context and buffers, so it is not the initial candidate. Larger models' quality on these newsletters is unmeasured. [4B listing](https://ollama.com/library/qwen3.5:4b), [27B listing](https://ollama.com/library/qwen3.5:27b).

Across the six shared diagnostic cases, 9B generates **5.36 tokens/second** and ingests uncached prompts at **210.6 tokens/second**, compared to 4B's **9.80/306.8**. The planning 250K-input/50K-output scenario projects about **2.92 hours for 9B** and **1.64 hours for 4B**, not measured full-day runtimes. Both retain beginning/end facts in a 12,313-token context control. The 4B summary reverses a significant effort/cost finding; 9B handles that article better but also has a newsletter overgeneralization that must be addressed in Phase 3. See [the full local test report](local-model-testing.md). The user has not selected a firm runtime cutoff.

## Recommended candidates and decision

| Role | Candidate | Reason to include |
| --- | --- | --- |
| Primary recurring cloud candidate | **GPT-6 Luna API**, none/low reasoning | Approximately $1.50/month planning or $3 heavy, without relying on subscription credits; fits the $5 ceiling |
| Cloud quality reference for pilot | **GPT-6.1 Sol through signed-in Codex/ChatGPT Plus**, low reasoning initially | Compare against a stronger cloud reference within existing allowance; its $30/month planning API route is outside budget |
| Local comparator, now selected | **Qwen3.5 9B Q4_K_M**, local Ollama/Vulkan, thinking off, 16K context | Demonstrated memory/backend fit; preferred over faster 4B for preserving technical tradeoffs in the diagnostic set |

Sol is documented as a balance of speed, cost, and intelligence; Luna targets focused, high-volume work. The roles above are hypotheses for this project, not a demonstrated quality ranking. Both support structured outputs and the Responses API. Keep the same source text and requested summary substance; record model-specific reasoning settings and actual usage. [Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol), [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna).

This extends the proposed pilot from two candidates to three to answer the user's cost question directly. For 12–16 pilot items it creates 36–48 outputs, including non-summary access records. Review blind pairs against the cloud reference and compare the two challengers on the same evidence. The Sol reference must use the same fixed packets and validated record contract through the supported CLI, not an improvised subscription-token-to-API proxy. CLI overhead and quota use are separate from API costs. Run the full comparison on Luna/local if worthwhile; a large Sol run is optional within remaining subscription allowance, not a required paid API benchmark. If the signed-in reference is unavailable, continue with Luna/local and record that the quality reference was not run. Gemini with confirmed benefits and Haiku are alternatives if results justify replacing a candidate; do not initially benchmark every provider.

If Luna passes the quality gates, it is the recommended recurring paid candidate within budget. If it fails, use the local results, the included Sol reference, and potentially a credit-backed Gemini trial to identify the next candidate. Sol's stronger output would not authorize $30/month of API use; a recurring subscription route would also need demonstrated spare allowance. A split between models is a later configuration to measure only if the single-engine results justify its complexity. A pure-local run never silently calls a cloud model.

Phase 3 should enforce the **$5/month incremental ceiling**, with a proposed **$1 API pilot allowance included within that $5**, not added to it. Keep a local usage ledger, reserve estimated maximum request cost before sending, bound retries/output, and stop before the remaining allowance is exhausted. Provider dashboards alone may have billing delays. No automatic subscription upgrade, paid Sol fallback, hosted tool charge, or credit top-up is implied. Account access, credit activation, and spare included quota remain preflight checks; they are not demonstrated by documentation alone.

Local installation and infrastructure/model-choice tests occurred as requested. Phase 3 subsequently tested all three candidates, recorded the user's qualitative usability approval, and expanded Luna to the full library. [Measured results](phase3-results.md) recommend Luna; local remains an explicitly selected option with no silent cloud fallback. API access and signed-in reference access worked. Production CLI/audio/scheduling remain later phases, and human numerical scoring has not been invented.
