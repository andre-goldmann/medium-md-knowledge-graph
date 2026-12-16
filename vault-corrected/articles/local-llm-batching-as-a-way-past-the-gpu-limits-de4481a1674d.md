---
title: Local LLM Batching as a Way Past the GPU Limits
author: Enzo Lombardi
published: 1 day ago
published_raw: 1 day ago
original_url: https://medium.com/@enzo-lombardi/local-llm-batching-as-a-way-past-the-gpu-limits-de4481a1674d
reading_time: 16 min read
medium_post_id: de4481a1674d
source: Forget MCP. Freehand Harness Microsoft 10x Better | Gao Dalie (高達烈) in Data Science Collective (Mon, 14 Dec 2026 05:10:00 +0000 (UTC))
source_file: articles/local-llm-batching-as-a-way-past-the-gpu-limits-de4481a1674d.md
content_sha256: 8f39098122a417dbbc6133587336283fa2f79e73ed90a6d79b1abded7187cf66
type: article
concepts:
- Subagents
- Batching
- Qwen
- GPU
- Inkling
- KV Cache
- Coding Agent
- Mixture of Experts
- Embeddings
- Metal
- Apple Silicon
- Memory Bandwidth
- Prompt Engineering
- Concurrency
- LLM
- Local LLM
- MCP
- Multi-Agent System
- Quantization
- Rust
tags:
- medium-article
processing_version: vault-corrected-v1
---
# Local LLM Batching as a Way Past the GPU Limits


> Subagents as an effective way to perform more work per time span

Ask a local coding agent to inspect four files at once and you quickly meet the quietest bottleneck in modern hardware. Your laptop has 128 GB of unified memory, 40 GPU cores, and enough compute to push 60 TFLOPS of FP16 matrix multiplication. Yet the moment you delegate four independent subtasks to four sub-agents, they line up single-file and crawl. One sub-agent generates at 60 tokens per second while the other three wait their turn.

The culprit is not compute. Autoregressive decoding is memory-bandwidth bound: generating a single token from a 28 GB Mixture-of-Experts checkpoint means streaming more than 5.4 GB of weights through the GPU, only to multiply them by a single vector of activations. Even on an Apple M5 Max with 552 GB/s of measured read bandwidth, that caps a single stream at about 102 tokens per second. If you want eight sub-agents working at once, you cannot run them as separate streams. You have to read the weights once and spend them across every active sub-agent in the same forward pass.

## A speed limit that physics sets

Every so often a benchmark circulates claiming single-stream speeds on a laptop that this arithmetic says are impossible. It helps to know how the ceiling is computed, because once you do, such a number either has an explanation or is wrong.

To produce one token, the GPU has to read every weight that token touches, at least once, from memory. Nothing it already holds in cache survives to the next token in any useful amount, because the working set is gigabytes and the on-chip caches are megabytes. So the fastest a single stream can possibly go is the memory bandwidth divided by the bytes read per token:

```
max tok/s = bandwidth / bytes read per token

 Inkling-2-Mini, Q8_0      552 GB/s / 5.41 GB  =  102 tok/s
 Inkling-2-Mini, IQ4_NL    552 GB/s / ~3.5 GB  =  ~158 tok/s
 Qwen4-35B-A3B             552 GB/s / 2.28 GB  =  243 tok/s
```

For a Mixture-of-Experts model, the bytes per token count only the experts the router actually picks, plus every dense layer and the output head, which is why the experts’ quantization moves the ceiling so much. The Qwen4 row comes straight from the tensor list of the checkpoint we ran: 19.5 GB of experts, of which a token reads 8 of 256 (0.61 GB), plus 1.67 GB of attention, linear-attention, hyper-connection and output weights that every token reads in full. Its two embedding tables are 14.4 GB on disk, but a token reads only its own row, so they barely count. The 552 GB/s is what we measured with a pure streaming read, the best case any kernel can hope for.

That ceiling is theoretical, and real engines stay well below it, for reasons that only add bytes or time. It assumes every read runs at peak bandwidth, while small matrix-vector kernels rarely do. It assumes zero gaps between kernels, while a token on Inkling runs hundreds of kernels across its 48 layer visits, each with its own synchronization. And it ignores the KV cache, which attention must also read on every step and which grows with the conversation. Our tuned IQ4_NL Inkling engine reaches 66.9 tok/s, under half of its ceiling, and Qwen4 decodes one stream at about 88 tok/s, a bit over a third of its own. That is typical rather than poor. The smaller the bytes per token, the more of each step goes to fixed costs that bandwidth does not explain: Qwen4 reads only 2.28 GB per token but still runs 40 layers of small kernels, one after another, for every one of them.

The only way past the ceiling is to get more than one token out of each read, and that is batching under another name. Speculative decoding batches along the sequence: a small drafter guesses several tokens and the big model verifies them all in one pass, which is how DSpark lifts Q8_0 decode from 60.8 to 94.7 tok/s on code, close to the 102 tok/s that plain decoding could never touch. Batching sub-agents does it across sequences, and it can go much further, because the combined speed of many streams has no such cap. So when a single-stream number beats bandwidth divided by bytes, look for what it is quietly batching, for weights smaller than the label says, or for a figure that counts several streams as one.

On a server, batching is a solved problem. Continuous batching, paged KV caches and a scheduler that rebuilds every pass from whoever is waiting are the default behavior of vLLM, as I described in [Parallelizing LLM Tasks](https://pub.towardsai.net/parallelizing-llm-tasks-4a12931832e1): you start the server and the batching comes for free. A local engine has none of that. It was written to serve one conversation as fast as possible, its KV cache is a single contiguous session, its kernels assume one row per decode step, and the agent driving it runs tools, permission prompts and edit previews on the same thread that waits for the next token. Batching there means adding it underneath all of that, without slowing down the single stream that most turns still use.

![Titelbild](https://miro.medium.com/v2/resize:fit:1400/1*ZT3kzFv8hcFubGczcrbqXw.png)

This is the story of how we did that in our local coding agent, `plank`, first for Inkling-2-Mini and then for a very different model, Qwen4. Those two are now the engines that matter in `plank`: their speed rose quickly enough that we removed DwarfStar support altogether and rewrote the inference engines in Rust, aimed squarely at getting the most out of Metal. The first model taught us how to share the read. The second taught us that the batch is only half of the job: the other half is never letting a sub-agent wait.

## Why separate processes and time-slicing hit a wall

Inkling-2-Mini runs 24 physical layers as 48 layer visits per token, looping its 12 core layers three times, and each visit holds a Mixture-of-Experts block with 128 routed experts and top-8 routing. Per generated token, the Q8_0 checkpoint reads this much:

```
 Component                         Bytes / tok   Share
 Dense projections + norms + convs    1,440 MB   26.6%
 Routed experts (8/128 x 48 visits)   3,249 MB   60.1%
 Loop controllers (24 visits, F32)      227 MB    4.2%
 LM head (2304 x 201024, Q8_0)          492 MB    9.1%
 Total weights (Q8_0, B=1)            5,409 MB  100.0%
```

With 4-bit experts (`IQ4_NL`) and a pile of fused Metal kernels, a single stream decodes at 66.9 tok/s. That solved single-agent speed. It did nothing for four sub-agents trying to work at the same time.

The first tempting shortcut is to spawn four copies of the engine. Because the GGUF file is mapped read-only, macOS shares the weight pages, so RAM does not quadruple. Bandwidth does not share, though: four processes issue four independent matrix-vector multiplies, each pulling its own gigabytes across the bus, and they simply split single-stream speed four ways. The second shortcut, time-slicing sessions on one engine, saves memory and prefills but still runs one token per forward pass.

The animation below plays both pipelines side by side for four sub-agents writing replies of 600, 450, 800 and 300 tokens, using the decode rates we measured on Inkling-2-Mini (the three-slot rate is interpolated from the two- and four-slot step times, and tool calls are left out). One at a time, each sub-agent waits for every one before it, and every token costs a full read of the weights: 2,150 tokens, 2,150 reads, 32.1 seconds. In one batch, each sub-agent decodes more slowly than it would alone, but all four move at once and every read serves every live sub-agent: the same 2,150 tokens take 800 reads and 25.6 seconds. The tail is where the batch loses ground, as the longest reply finishes alone.

![](https://miro.medium.com/v2/resize:fit:1400/1*aYkQaG9_V6nUa-NJGdt5sg.gif)

The only way out is to pack tokens from several sub-agents into one batched forward pass. For dense layers the math is trivial: read 2.16 GB once and multiply it against `B` vectors. For the experts it is subtler, because each sub-agent routes to its own 8 of 128. The fraction of experts that `N` independent tokens touch follows the coupon-collector union:

```
Union(N) = 1 - (1 - 8/128)^N = 1 - (15/16)^N
```

At `N = 4` the union is 22.8% of the experts, which is 3.65 times the expert bytes for 4 times the tokens. At `N = 8` it reaches 40.3%. Our prefill path already grouped routing assignments by expert so every unique expert is read once per step, so every overlap becomes free compute.

![](https://miro.medium.com/v2/resize:fit:1400/1*C7NdCIjLoN_VLJPwUm255w.gif)

At one sub-agent, each token costs 5.41 GB of weight reads. At eight, it costs 2.88 GB. You did not compress the model or buy a faster memory controller; you just stopped throwing away most of every weight load on a single vector.

## Limiting parallelism to one session

Copying vLLM into a laptop agent would mean paged KV caches, a radix prefix tree, eviction policies and admission control, all built for strangers whose requests have nothing in common. We asked a simpler question: what if parallelism is limited to one session’s sub-agents?

In `plank`, a parent agent fans out 2 to 8 independent subtasks through parallel `agent` calls and joins their reports in call order. Every sub-agent starts from the same parent prefix: the system prompt, the tool schemas and the conversation so far. When the fan-out finishes, all sub-agent state is discarded. That constraint removes almost all of the serving infrastructure. Instead of paged attention, you need only a **two-tier KV cache**:

![](https://miro.medium.com/v2/resize:fit:1400/1*dQJtfeuRdDe_2yV_i0EWBw.png)

The parent’s global-attention KV stays where it is, read-only. Each sub-agent, a *slot*, gets a small private suffix buffer, its own sliding-window ring seeded from the parent, and its own copy of the model’s short-convolution states. Eight slots add 2.66 GiB of temporary memory, all returned the instant the fan-out joins.

## The two Metal kernels that unlock multi-slot batching

The pleasant surprise was how little GPU code changed. Nearly 80% of the kernels (embeddings, norms, dense matmuls, routing, expert-grouped MoE, argmax) operate on a flat `[B, D]` matrix and do not care whether the `B` rows are one sequence being prefilled or `B` sub-agents decoding. Only two operations depend on which sequence a row belongs to: the short convolutions and attention.

During prefill, a convolution walks its tokens in order, because token `t` depends on token `t - 1`. During multi-slot decode, every row belongs to a different sub-agent, so there is no dependency at all. Each thread updates its own slot’s three-element history:

```lua
kernel void short_conv_static_slots(
    device const float* x       [[buffer(0)]], // [B, C]
    device const float* weight  [[buffer(1)]], // [C, 4]
    device float* states        [[buffer(2)]], // [n_slots, 3, C]
    device float* out           [[buffer(3)]], // [B, C]
    device const uint* slot_ids [[buffer(4)]], // [B]
    constant uint& C            [[buffer(5)]],
    uint2 gid                   [[thread_position_in_grid]]
) {
    uint c = gid.x;
    uint t = gid.y;
    if (c >= C) return;
    uint s = slot_ids[t];
    device float* st = states + (ulong)s * 3 * C;
    float s0 = st[0 * C + c];
    float s1 = st[1 * C + c];
    float s2 = st[2 * C + c];
    float xv = x[(ulong)t * C + c];
    device const float* w = weight + c * 4;
    float conv = s0 * w[0] + s1 * w[1] + s2 * w[2] + xv * w[3];
    out[(ulong)t * C + c] = (conv + xv) * 0.4472135955f;
    st[0 * C + c] = s1;
    st[1 * C + c] = s2;
    st[2 * C + c] = xv;
}
```

Attention reads two slices without a branch in the inner loop: the shared parent prefix, then the slot’s private suffix. That passed our bit-exact isolation tests on the first try, and then decoded at **5.7 tokens per second** in a real session with a 23,600-token system prompt. The launch grid had only 96 threadgroups at four slots, each walking all 23,600 prefix entries while most of the GPU sat idle. Splitting the KV range 16 ways per head and slot (16-way Split-K) launched 1,536 threadgroups and filled all 40 cores.

## Wiring parallel sub-agents into the coding agent loop

The engine exposes four calls: fork slots, prefill a slot, step a batch, drop the slots. Above it, one optional `Engine` method, `generate_batch`, finds the longest common token prefix of every sub-agent’s prompt, forks the slots there, prefills each suffix, and decodes them together until each emits a stop token. The agent runs that in rounds: generate every live sub-agent’s reply, run their tool calls on the main thread (where permission prompts, previews and MCP clients stay race-free), feed back the results, repeat.

![](https://miro.medium.com/v2/resize:fit:1400/1*YF9GxaS7SYiOWsxfXa4uNw.gif)

## What the numbers say on Apple M5 Max

Four slots decoded together matched each slot run alone token for token, including when two of them paused for a tool and rejoined. With correctness settled, we measured decode throughput on an idle GPU:

```
 Mode                 Aggregate   Per-slot   Step ms   GPU GiB
 Baseline B=1 (AR)    66.9 tok/s  66.9 t/s   14.9 ms   17.25
 Fanout N=1 (batch)   40.3 tok/s  40.3 t/s   23.8 ms   17.58
 Fanout N=2           65.9 tok/s  32.9 t/s   29.9 ms   17.92
 Fanout N=4          108.0 tok/s  27.0 t/s   36.6 ms   18.58
 Fanout N=8          181.8 tok/s  22.7 t/s   43.5 ms   19.91
 Fanout N=16         196.4 tok/s  12.3 t/s   80.8 ms   22.57
```

![](https://miro.medium.com/v2/resize:fit:1400/1*9s47FUvTIvEfH1l5S4RLYQ.png)

Going from four to eight sub-agents adds only 7 ms per step, and aggregate decode climbs to 181.8 tok/s, 2.72 times a single stream. The edges are visible too. A lone slot in the batch path is slower than a plain single stream (40.3 against 66.9 tok/s), which matters because every fan-out ends with one sub-agent still talking. And sixteen slots hit a cliff, because the expert kernels switch to matrix units only at larger batches.

## Carrying the fan-out to a second model

A technique proven on one model is an anecdote. So we carried the fan-out to Qwen4-35B-A3B and tested it on a real request: write sudoku generators in several languages, one sub-agent per language.

Qwen4 is built differently. Of its 40 layers, 30 are Gated DeltaNet layers, a linear attention that compresses everything seen so far into a fixed-size recurrent state. A recurrent state cannot be read in place by eight sub-agents, since each has to advance it, so a Qwen4 slot is a copy rather than a view of the parent’s state. The batched step splits the model the same way as before: everything row-independent runs once over all rows, and only the linear-attention scan, a per-layer embedding convolution and the attention core run per slot.

The first run produced no batch at all. Besides the missing engine path, the agent only batched calls naming a defined sub-agent type, and the model either named none or invented names such as `csharp-sudoku`. Treating those as the general-purpose sub-agent fixed that. Then the first honest measurement was sobering: two sub-agents decoded at 74 tok/s combined, against 91 tok/s for the parent’s single stream. The batch was slower than doing the work one after another.

## The batch is only half of it

The reason was the shape of the work, not the kernels. Lockstep rounds wait for the slowest reply, and replies differ wildly in length, so most tokens were decoded by the one or two sub-agents still talking. Every round also re-forked the slots and prefilled each sub-agent’s whole private transcript again.

Three changes followed, each aimed at the largest remaining wait. Slots now persist across rounds, so a sub-agent coming back from a tool prefills only the new turn. The last sub-agent decoding alone speculates with the model’s multi-token prediction head, as a single stream would, which answers the lone-slot penalty Inkling showed. And the rounds went away: a sub-agent whose reply ends runs its tools and rejoins the batch while the others keep decoding.

```
 Languages   Lockstep      + speculating    + rejoining
             rounds        last slot        at once
         2   74 (0.81x)    101 (0.92x)       99 (1.35x)
         4   77 (0.93x)     87 (1.03x)       92 (1.36x)
         8   90 (1.23x)     93 (1.24x)      104 (1.44x)
```

Each figure is the sub-agents’ combined decode speed in tok/s, and the ratio compares it with the parent’s single stream in the same run. Only the last change turned every width into a clear win.

The same effect is visible live in plank’s own generation-speed chart, the `/toks` pane. On the left, Qwen4 serves a single agent: the rate wanders between 78.0 and 105.2 tok/s and averages 90.3. On the right, four sub-agents share the batch: the combined rate starts near 86 tok/s, climbs in two steps to a peak of 135.8, holds between about 125 and 135 for most of the rest of the run, and dips once to the bottom of the scale before recovering. It averages 114.9 tok/s, 1.27 times the single agent. The two charts scale their vertical axes differently, so compare the numbers under them rather than the height of the dots.

![](https://miro.medium.com/v2/resize:fit:1400/1*ZHhXTGSYc983pHV2Jerg_w.png)

One wait remained. Tools ran on the agent’s thread, so while one sub-agent ran a build, the others stopped decoding. Tools cannot move to another thread, because they need the whole agent, so the decoding moved instead:

![](https://miro.medium.com/v2/resize:fit:1400/1*ZykAC6xv4hhTPj4130vBPg.png)

The animation below shows the difference on four sub-agents with made-up reply lengths and tool times, decoding at Inkling’s measured per-slot rates. In the top lane, every time a sub-agent finishes a reply, the agent thread runs its tools and everyone still writing stalls with it, so the GPU sits idle for every second of tool work. In the bottom lane the same tools run on the agent thread, one sub-agent’s tools after another, while the decoder thread keeps stepping the sub-agents that are still writing. Only two cases leave the GPU idle there: every live sub-agent is waiting on a tool, or the last sub-agent runs its tools alone.

![](https://miro.medium.com/v2/resize:fit:1400/1*6XzGliZHKFKz0RliirLPCw.gif)

The made-up timings flatter it. In the real 8-language run the gain was smaller: the time with nothing decoding fell from 61 seconds to 33. When one sub-agent is left, nothing can overlap its tools, since its next prompt is the tool’s output.

## Where a batched step spends its time

In isolation, on a cool GPU, eight Qwen4 slots step in 37 to 39 ms against 11.3 ms for one: 207 tok/s combined, about 2.3 times a single stream. That is still below the 243 tok/s single-stream ceiling, which says where Qwen4’s batching gain comes from: not from beating bandwidth, but from paying each step’s fixed cost of dispatches and synchronization once for eight tokens instead of once for one. Timing a step with one stage left out at a time shows why it is less than Inkling’s 2.72x:

```
 Stage left out              ms saved of a 44.7 ms step
 Mixture-of-Experts                   16.0
 Per-slot attention core               8.0
 Hyper-connection mixes                5.6
 Shared projections                    2.8
 Other stages                          3.5
```

The experts dominate, exactly as the coupon-collector arithmetic predicts. The per-slot attention looked like the next target, until a throwaway build with no ordering at all between the slots’ attention kernels saved only 3.5 ms of 54: the rest is each slot reading its own cache, which no fused kernel can avoid.

The same experiments taught a lesson about measuring. After half an hour of sustained load the same step took 47 to 70 ms, and sub-agents sampling with temperature wrote 49,894 tokens in one run and 72,838 in the next. One run per version measures the laptop’s temperature and the model’s mood as much as the engine. Warm up, take medians, and compare inside one process.

## Read the weights once, then never wait

On unified memory, multi-agent concurrency is a memory-read problem, not a scheduling one. Every decode step hauls gigabytes of read-only weights across the bus to do a tiny amount of arithmetic, and separate processes pay that toll once per stream. Batching a single session’s sub-agents skips the machinery of a multi-tenant server and turns a shared prefix plus two small kernels into 2.72x the throughput at eight sub-agents.

The second model added the half that kernels cannot fix. On Qwen4 the batch was ready long before it paid off, because sub-agents that wait for each other give back everything the shared read wins. Letting each one rejoin the moment its tools finish turned a fan-out that lost to a single stream into one that beats it by 1.35x to 1.44x on a real task. Same laptop, same memory bus, eight agents moving together.

**P.S.** Every Qwen4 number in this post comes from [LeanQwen](https://hf.co/headroomlabs/LeanQwen-35B-A3B-GGUF), a coding-agent fine-tune of Qwen4-35B-A3B from HeadroomLabs, rather than the stock `qwen4fast` build. We compared the two on plank’s own Bench30: five coding prompts, three runs each, a pass or fail per run, and a 360-second limit. LeanQwen passed 12 of 15 runs against 9 of 15 for `qwen4fast`, averaged 274.7 seconds per run against 285.0, and wrote less reasoning, 3,634 words against 4,290. It did better on the `mpsc`, `lru` and `json` prompts, matched `qwen4fast` on `rpn` while running faster, and lost one `sudoku` run to the time limit. Three runs per prompt is a small sample, and the two sides ran on consecutive plank versions (8.0.3 and 8.0.4), so read it as a direction rather than a verdict.

![](https://miro.medium.com/v2/resize:fit:1400/1*Hm2nP_CKX-PSFXsGnYVtrw.png)

## Want more like this?

I write regularly about how software really works: the algorithms inside everyday tools, AI inference and agents, retrocomputing, and Rust. Follow me here [on Medium](https://enzolombardi.net) to stay updated. If this post was worth your time, a clap or a reshare helps it reach more readers.

%% Ab hier: automatisch erzeugt von vault-corrected-v1 – nicht Teil des Originalartikels %%

## Konzepte (MENTIONS)

Nur Fließtext gezählt: ohne Metadatenblock, Code, Bilder, Link-Karten, Autoren- und Werbeblöcke. „zentral“ = mindestens 2 Erwähnungen oder in einer Überschrift.

- [[concepts/subagents|Subagents]] – 50× (zentral) – „Subagents as an effective way to perform more work per time span“
- [[concepts/batching|Batching]] – 15× (zentral) – „The only way past the ceiling is to get more than one token out of each read, and that is batching under another name.“
- [[concepts/qwen|Qwen]] – 13× (zentral) – „The Qwen4 row comes straight from the tensor list of the checkpoint we ran: 19.5 GB of experts, of which a token reads 8 of 256 (0.61 GB), plus 1.67 GB of attention, linear-attention, hyper-connection and output weights that every token“
- [[concepts/gpu|GPU]] – 10× (zentral) – „Your laptop has 128 GB of unified memory, 40 GPU cores, and enough compute to push 60 TFLOPS of FP16 matrix multiplication.“
- [[concepts/inkling|Inkling]] – 8× (zentral) – „It assumes zero gaps between kernels, while a token on Inkling runs hundreds of kernels across its 48 layer visits, each with its own synchronization.“
- [[concepts/kv-cache|KV Cache]] – 5× (zentral) – „And it ignores the KV cache, which attention must also read on every step and which grows with the conversation.“
- [[concepts/coding-agent|Coding Agent]] – 4× (zentral) – „Ask a local coding agent to inspect four files at once and you quickly meet the quietest bottleneck in modern hardware.“
- [[concepts/mixture-of-experts|Mixture of Experts]] – 4× (zentral) – „Autoregressive decoding is memory-bandwidth bound: generating a single token from a 28 GB Mixture-of-Experts checkpoint means streaming more than 5.4 GB of weights through the GPU, only to multiply them by a single vector of activations.“
- [[concepts/embeddings|Embeddings]] – 3× (zentral) – „Its two embedding tables are 14.4 GB on disk, but a token reads only its own row, so they barely count.“
- [[concepts/metal|Metal]] – 3× (zentral) – „Those two are now the engines that matter in `plank`: their speed rose quickly enough that we removed DwarfStar support altogether and rewrote the inference engines in Rust, aimed squarely at getting the most out of Metal.“
- [[concepts/apple-silicon|Apple Silicon]] – 2× (zentral) – „Even on an Apple M5 Max with 552 GB/s of measured read bandwidth, that caps a single stream at about 102 tokens per second.“
- [[concepts/memory-bandwidth|Memory Bandwidth]] – 2× (zentral) – „Autoregressive decoding is memory-bandwidth bound: generating a single token from a 28 GB Mixture-of-Experts checkpoint means streaming more than 5.4 GB of weights through the GPU, only to multiply them by a single vector of activations.“
- [[concepts/prompt-engineering|Prompt Engineering]] – 2× (zentral) – „Every sub-agent starts from the same parent prefix: the system prompt, the tool schemas and the conversation so far.“
- [[concepts/concurrency|Concurrency]] – 1× (beiläufig) – „On unified memory, multi-agent concurrency is a memory-read problem, not a scheduling one.“
- [[concepts/llm|LLM]] – 1× (beiläufig) – „that rebuilds every pass from whoever is waiting are the default behavior of vLLM, as I described in [Parallelizing LLM Tasks](https://pub.towardsai.net/parallelizing-llm-tasks-4a12931832e1): you start the server and the batching comes“
- [[concepts/local-llm|Local LLM]] – 1× (zentral) – „Local LLM Batching as a Way Past the GPU Limits“
- [[concepts/mcp|MCP]] – 1× (beiläufig) – „The agent runs that in rounds: generate every live sub-agent’s reply, run their tool calls on the main thread (where permission prompts, previews and MCP clients stay race-free), feed back the results, repeat.“
- [[concepts/multi-agent-system|Multi-Agent System]] – 1× (beiläufig) – „On unified memory, multi-agent concurrency is a memory-read problem, not a scheduling one.“
- [[concepts/quantization|Quantization]] – 1× (beiläufig) – „For a Mixture-of-Experts model, the bytes per token count only the experts the router actually picks, plus every dense layer and the output head, which is why the experts’ quantization moves the ceiling so much.“
- [[concepts/rust|Rust]] – 1× (beiläufig) – „Those two are now the engines that matter in `plank`: their speed rose quickly enough that we removed DwarfStar support altogether and rewrote the inference engines in Rust, aimed squarely at getting the most out of Metal.“

## Verwandte Artikel

### Thematisch verwandt (RELATED_TO)

- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – Score 0.507 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: specific_concepts_plus_similarity (semantisch 0.535, IDF-Summe spezifischer Konzepte 2.79)
    - Konzept [[concepts/prompt-engineering|Prompt Engineering]] (IDF 1.54): hier „Every sub-agent starts from the same parent prefix: the system prompt, the tool schemas and the conversation so far.“ / dort „Instead of prompting Claude“
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „Subagents as an effective way to perform more work per time span“ / dort „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“
    - Ähnliche Passage (0.536): hier Abschnitt „Wiring parallel sub-agents into the coding agent loop“: „The agent runs that in rounds: generate every live sub-agent’s reply, run their tool calls on the main thread (where permission prompts, previews and MCP clients stay race-free), feed back the results, repeat.“ / dort Abschnitt „Let Claude decide when to use subagents“: „*A more complex agent architecture doesn’t automatically produce a better result.*“
    - Ähnliche Passage (0.535): hier Abschnitt „Wiring parallel sub-agents into the coding agent loop“: „The agent runs that in rounds: generate every live sub-agent’s reply, run their tool calls on the main thread (where permission prompts, previews and MCP clients stay race-free), feed back the results, repeat.“ / dort Abschnitt „Let Claude decide when to use subagents“: „In some cases, multiple agents end up doing essentially the same work.“

### Explizite Links (LINKS_TO)

- keine

### Semantisch ähnliche Passagen (SEMANTICALLY_SIMILAR)

- keine

### Gemeinsame spezifische Konzepte (SHARES_CONCEPT)

- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – Score 0.064 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/prompt-engineering|Prompt Engineering]] (IDF 1.54): hier „Every sub-agent starts from the same parent prefix: the system prompt, the tool schemas and the conversation so far.“ / dort „Instead of prompting Claude“
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „Subagents as an effective way to perform more work per time span“ / dort „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“
- [[articles/i-replaced-my-paid-ai-coding-tools-with-free-ones-heres-what-actually-held-up-128f044a93a5|I Replaced My Paid AI Coding Tools With Free Ones. Here’s What Actually Held Up]] – Score 0.056 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/gpu|GPU]] (IDF 1.54): hier „Your laptop has 128 GB of unified memory, 40 GPU cores, and enough compute to push 60 TFLOPS of FP16 matrix multiplication.“ / dort „As of December 2026 the library includes coding-focused models at a range of sizes — small quantised models that fit on mainstream laptops, and larger ones for machines with strong GPUs.“
    - Konzept [[concepts/local-llm|Local LLM]] (IDF 1.25): hier „Local LLM Batching as a Way Past the GPU Limits“ / dort „Cline, pointed at a local model through Ollama.“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „Ask a local coding agent to inspect four files at once and you quickly meet the quietest bottleneck in modern hardware.“ / dort „And [Ollama](https://ollama.com/) isn’t a coding assistant at all — it’s the engine that runs the model the other tools talk to.“
- [[articles/15-ai-agents-every-software-engineer-should-build-in-2027-ef8a9aa33c5d|15 AI Agents Every Software Engineer Should Build in 2027]] – Score 0.036 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/embeddings|Embeddings]] (IDF 1.54): hier „Its two embedding tables are 14.4 GB on disk, but a token reads only its own row, so they barely count.“ / dort „**Stack:** Python, SQLite, embeddings, vector database“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „Ask a local coding agent to inspect four files at once and you quickly meet the quietest bottleneck in modern hardware.“ / dort „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“
- [[articles/claude-2-0-5-new-features-you-should-try-a11263ad7453|Claude 2.0: 5 New Features You Should Try]] – Score 0.030 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „Subagents as an effective way to perform more work per time span“ / dort „Claude takes on the task for you, breaks it down into sub tasks and then handles them to subagents, assigning subagents to the individual subtasks in Threads.“
- [[articles/10-mcp-servers-that-make-me-wonder-what-else-ai-can-do-b7d4b1d3dfcb|10 MCP Servers That Make Me Wonder What Else AI Can Do]] – Score 0.029 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/gpu|GPU]] (IDF 1.54): hier „Your laptop has 128 GB of unified memory, 40 GPU cores, and enough compute to push 60 TFLOPS of FP16 matrix multiplication.“ / dort „But there’s another feature that caught my attention: its optional GPU wind tunnel.“
- [[articles/10-free-developer-tools-that-feel-like-paid-software-77f84d3b52ca|10 Free Developer Tools That Feel Like Paid Software]] – Score 0.029 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/local-llm|Local LLM]] (IDF 1.25): hier „Local LLM Batching as a Way Past the GPU Limits“ / dort „Watch out for: Included free models can hit usage limits during heavy refactoring sessions, so keep a fallback API key or local model ready for long runs.“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „Ask a local coding agent to inspect four files at once and you quickly meet the quietest bottleneck in modern hardware.“ / dort „Open-source coding agents, API clients, and self-hosted utilities that cut monthly SaaS bills down to zero.“
- [[articles/12-wild-mcp-projects-that-show-where-ai-agents-are-heading-next-3d9418be7c2f|12 Wild MCP Projects That Show Where AI Agents Are Heading Next]] – Score 0.023 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/local-llm|Local LLM]] (IDF 1.25): hier „Local LLM Batching as a Way Past the GPU Limits“ / dort „running end-to-end mobile app testing on physical devices, analyzing local video timelines with FFmpeg, executing local AI music synthesis, and indexing entire operating system screen histories.“
