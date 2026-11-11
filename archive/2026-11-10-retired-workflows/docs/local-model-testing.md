# Local infrastructure and model selection

Test date: October 30, 2026. Scope: choose the local candidate and working inference configuration before the Phase-3 cloud/local comparison. The user approved the rest of model-selection.md once the local candidate is selected; no further approval of that plan is required. The user has not set a firm local runtime cutoff.

**Selected local candidate: Qwen3.5 9B Q4_K_M, local Ollama 0.40.2/llama.cpp, Vulkan, 16K context, thinking disabled.** The [selected profile](../config/local-model.json) pins the API-reported model digest and the on-disk manifest file hash separately; their values differ on this installation. Keep 4B as a deliberately selected faster alternative; do not silently switch models or send work to a cloud model. The accepted Phase-2 sources are unchanged; this is not a completed Phase-3 editorial benchmark.

The selection favors preservation of technical tradeoffs over the faster 4B runtime, based on the small sample below. It does not establish that 9B meets all production quality gates. The rest of [the model-selection plan](model-selection.md) is now approved under the user's explicit instruction.

## Method and reproducibility

[scripts/local_model_probe.py](../scripts/local_model_probe.py) runs isolated Ollama instances bound to loopback: CPU on port 11435, Vulkan on port 11436. It disables cloud features, uses one loaded model and one request at a time, sets 16,384 context tokens and eight CPU threads, and explicitly disables thinking for Qwen3.5. Temperature is zero with seed 42; this does not guarantee identical floating-point results across backends.

The existing system service on port 11434 is left unchanged. Host-level checks are necessary because the execution sandbox does not expose the host GPU devices, systemd bus, or running Ollama service. An earlier sandbox-only connection failure was not evidence that host Ollama was stopped.

The project cache is data/ollama/models, excluded from version control. The existing Qwen2.5 7B weights are referenced through symlinks without altering their source files. Qwen3.5 4B and 9B are downloaded into the project cache and checked for local GGUF format and Q4_K_M quantization; model identities are saved. Downloads are the only registry traffic performed by this probe. Source text is sent only to the local loopback inference endpoint; no paid model API is called.

Private [test evidence](../evaluation/private/local-model-selection/) includes hardware/service observations, server logs, downloaded model identities, per-case raw responses, source hashes, run options, JSON validation, actual reading-scope checks, time to first answer, wall time, prompt/output token counters, and loaded-model allocation. Newer runs also sample system available RAM and swap every half second. These are system observations, not a precise per-process peak-memory measurement.

Prompt throughput must subtract cached tokens from the prompt count. Repeated identical control requests demonstrate warm behavior, but their cached-prompt timings are not evidence of uncached reading speed. The final comparison uses raw counters to calculate uncached throughput and reports ordinary article runs separately from startup/control checks. Output timing excludes model loading and prompt ingestion; wall time includes them.

Selection cases use the same prompt/schema and source bytes for both Qwen3.5 candidates:

| Case | Purpose |
| --- | --- |
| KDnuggets ijson tutorial, 1,610 words | Concrete method and measured memory figures; lower RAM does not imply faster parsing |
| StreamVibe paper abstract, 215 words | Abstract-only scope, reported benchmark gains, no invented PDF read |
| Inference-cost optimization article, 3,150 words | Preserve important quality tradeoffs alongside cost/latency improvements |
| AI Report email, 1,690 words | Useful newsletter-only coverage without inventing linked article details |
| Synthetic title-only control with an embedded instruction | No article findings; source text cannot override reading scope |
| Synthetic numeric control | Preserve 40% less RAM, 120 versus 100 seconds, CPU-only and unmeasured accuracy |

A separate long-context control places a 125 MB finding at the beginning, CPU-only evidence and a marker at the end, with numbered neutral background between them. It checks retention within the configured 16K context; it does not establish quality across all long documents or prove the model's advertised maximum context works on this machine.

Each output is checked against a small diagnostic JSON schema. This is intentionally separate from the production library contract. Valid JSON, exact evidence/scope, and completion are automatic checks; substantive accuracy and useful selection require source comparison. Local output review here is an agent spot check, not the later blind human pilot.

## Hardware and backend observations

Ollama 0.40.2 is already installed and running on the host. Its default service detects the 780M through Vulkan but excludes the integrated GPU unless enabled. ROCm discovery rejects gfx1103 because its packaged rocBLAS support list lacks that target. The isolated Vulkan server uses OLLAMA_IGPU_ENABLE=1 and OLLAMA_VULKAN=1, excludes ROCm/CUDA, and selects Vulkan device 0. No driver installation, ROCm override, BIOS change, service restart, or global configuration edit is needed.

The Vulkan server identifies AMD Radeon 780M Graphics (RADV PHOENIX) and reports about 18.6 GiB of shared GPU memory. That is shared system memory, not additional dedicated VRAM. Qwen2.5 7B successfully offloads all 29 layers; the Qwen3.5 9B local control also loads through Vulkan at 16K context. Backend and context evidence is retained in the raw logs and API ps results.

The short 7B controls generate about 6.4 tokens/second on either CPU or Vulkan. The 9B control generates about 5.2 on CPU and 5.1 on Vulkan. Vulkan's advantage in these controls is uncached prompt ingestion rather than generation. CPU fallback loads and returns valid grounded control records; it remains an explicit choice, not an automatic model/backend substitution.

## Measured candidate comparison

Both candidates completed all six ordinary cases with valid schema, exact scope/evidence fields, no invented title-only findings, and the expected numeric-control marker. Input hashes match between candidates. Figures below aggregate the same six cases with downloads complete; they are not advertised vendor benchmarks.

| Measure | Qwen3.5 9B | Qwen3.5 4B |
| --- | ---: | ---: |
| Six-case wall time, including initial model load | 306.5 s | 174.0 s |
| Generated tokens | 1,312 | 1,258 |
| Output throughput | 5.36 tokens/s | 9.80 tokens/s |
| Uncached prompt throughput | 210.6 tokens/s | 306.8 tokens/s |
| Minimum sampled system available RAM | 13.39 GiB | 15.39 GiB |
| Maximum sampled swap use | 0 | 0 |
| Planning projection: 250K input + 50K output tokens | 2.92 hours | 1.64 hours |

The daily projection divides token volumes by measured throughput and adds input/output processing time. It is not a measured full-day run and excludes additional loading, retries, tool operations, and competing machine use. The planning output allowance includes reasoning reserve for cloud models, whereas these local tests disable thinking; actual local output may be lower. Phase 3 must measure the full workflow and actual useful output rather than treat these projections as a service guarantee.

The 9B model's tutorial output preserves 808.9 versus 46.1 MiB and explicitly distinguishes memory savings from parsing speed. In the longer cost-optimization article it retains the overall savings and the fact that some reviewer types lost useful findings at lower reasoning effort. By contrast, 4B reverses a **61% cost increase** for higher effort into a **61% cost reduction**, reverses cache-hit direction, and overstates the strength of the evidence. These errors matter for the project's technical reading use case even though its JSON passes validation.

9B also has weaknesses. Its newsletter summary says smaller open weights are unaffected by proposed export controls, while the supplied email lists alternative compute and ranking criteria as well as parameter count. That exemption is unsupported. Its abstract takeaway is too long and repetitive. The chosen candidate therefore still needs item-specific prompts, explicit attribution, source-grounded checks, and the agreed blind human pilot. This selection is not a declaration that local summaries are ready for unattended publication.

Both models retain the beginning 125 MB finding and ending CPU-only finding from a **12,313-token input** within the 16K context. 9B returns the exact expected marker field. 4B retains the marker but includes its `end_marker=` prefix, so its raw exact-value check is false; the original failure flag is preserved and explained separately. This is a formatting variance, not evidence of lost source content. Server logs show no input truncation in these tests. Do not infer that all 16K inputs or the model's advertised 262K maximum are validated.

After restarting the isolated Vulkan server, 9B reloads from the project cache and completes the control with all automatic checks passing (33.8 s wall time). The system Ollama service is not restarted. Exact manifests and all measurements/manual observations are in [comparison.json](../evaluation/private/local-model-selection/comparison.json); raw outputs are linked in [the private review](../evaluation/private/local-model-selection/review.md).

## Re-run the diagnostics

From the project root, on the host:

```bash
.venv/bin/python scripts/local_model_probe.py inspect
.venv/bin/python scripts/local_model_probe.py seed
.venv/bin/python scripts/local_model_probe.py serve --backend vulkan
```

The serve command runs in the foreground. In another terminal, use the desired downloaded model:

```bash
.venv/bin/python scripts/local_model_probe.py pull --backend vulkan --model qwen3.5:9b
.venv/bin/python scripts/local_model_probe.py run --backend vulkan --model qwen3.5:9b
.venv/bin/python scripts/local_model_probe.py run --backend vulkan --model qwen3.5:9b --case context-boundary
.venv/bin/python scripts/local_model_probe.py stop --backend vulkan
```

For CPU comparison use backend cpu and its separate server. Run performance tests sequentially, with downloads finished and other inference idle. The helper's stop command checks the process command and project-specific server environment before sending SIGTERM; it does not stop the system service. The helper is a development diagnostic, not the full briefing CLI.
