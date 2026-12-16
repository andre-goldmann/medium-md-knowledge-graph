---
title: Forget MCP. Freehand Harness Microsoft 10x Better
author: Gao Dalie (高達烈)
published: 2 days ago
published_raw: 2 days ago
original_url: https://medium.com/@GaoDalie_AI/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929
reading_time: 8 min read
medium_post_id: 1e0baf06b929
source: Forget MCP. Freehand Harness Microsoft 10x Better | Gao Dalie (高達烈) in Data Science Collective (Mon, 14 Dec 2026 05:10:00 +0000 (UTC))
source_file: articles/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929.md
content_sha256: b7f26abae01a6db822a77e06b24006e8c1f20830368d7d398821eed194e74aa5
type: article
concepts:
- AI
- Bash
- Microsoft
- Agent Harness
- API
- Claude Code
- Codex
- MCP
- Sandbox
- AI Agents
- Claude Opus
- Gemini CLI
- Prompt Engineering
- Python
- Subagents
tags:
- medium-article
processing_version: vault-corrected-v1
---
# Forget MCP. Freehand Harness Microsoft 10x Better


![Titelbild](https://miro.medium.com/v2/resize:fit:1400/1*eAhpdCvND-6ws1jWYwXuRg.jpeg)

When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.

Big tech companies have spent tens of thousands of hours setting rules and building predefined AI.

If you don’t have a Medium subscription, use this link to read the full article: [**Link**](https://medium.com/data-science-collective/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929?source=friends_link&sk=3818c478406b862d270fa12e244c9723)

Yet they were completely crushed by a bare-bones framework equipped with nothing more than a Bash terminal and a 200-word prompt.

On December 1, 2026, Microsoft open-sourced an agent harness called Freehand, written in Python under the MIT license.

Ten days later, I opened the [repository](https://github.com/microsoft/FreeHand): 9400 stars, 679 forks, 120 open issues, and three patches released

A newly born harness gaining nearly 9,000 stars is nothing unusual.

What is unusual is how it describes itself: **a roughly 200-word instruction prompt, a single**`bash`**tool, a context that the model edits itself, and a table displaying context, cost, and time taken.**

Nothing else — no 20 predefined tools, no plan mode, no sub-agents, and even automatic context compression is disabled by default.

It claims to achieve the highest score and lowest cost across 5 benchmarks, 3 model families, and 11 settings, averaging 5.1 percentage points higher and 49% cheaper than their respective official harnesses

If this were just a marketing claim, its value would end there.

But behind it is a 31-page paper with 15 tables. One of them is an ablation table: **when Codex’s prompt and 22 tools are added back into the same loop, scores drop by 2.5–3.8 percentage points, while costs increase by 53–68%.**

![](https://miro.medium.com/v2/resize:fit:1400/1*LXy0T_VtN_hJ54riaIMsdw.png)

That is where the real weight of this paper lies.

It is not saying, “My harness is better.”

It is saying, **“Those predefined components you build into your harness come at a cost.”**

## Before we start! 🦸🏻‍♀️

If you like this topic and you want to support me:

1. Clap my article 50 times; that will really help me out.👏
2. **Follow** me on Medium and subscribe to get my latest article for Free🫶
3. Follow me on **Twitter**

### The more you control something, the dumber it becomes

Today’s AI agent frameworks have fallen into a misconception: they treat the model as if it were stupid and needed to be guided step by step.

What do mainstream frameworks do? They give the model more than 20 predefined tools, hardcode timeouts, set fixed thresholds for context compression, and add lengthy behavioral instructions.

Freehand takes the opposite approach. Its core principle is simple: **Give the model a Shell, its own memory, and a meter. Let the model decide the rest.**

No workflows. No behavioral rules. No runtime reminders.

You have probably heard of the **Bitter Lesson** in AI. General-purpose methods eventually outperform all the knowledge that humans painstakingly build into systems.

Now, this lesson has finally reached AI agent frameworks.

**All the predefined decisions humans make before the model even sees the task serve as crutches for weaker models but become cages for powerful frontier models.**

For example, when processing a 78-page PDF financial report, OpenCode directly loads the entire PDF into the context and resends it with every call, costing $13.09.

![](https://miro.medium.com/v2/resize:fit:1400/1*ua6ScTO_tXzDMtK_KIADmA.png)

Freehand, on the other hand, converts the PDF into text, stores it on disk, and uses the `grep` command to extract only the key lines, reducing the cost to **$2.66** while achieving almost the same final score.

Even when dealing with tasks that require long waiting times, other frameworks have a hardcoded 30-second timeout, forcing the model to repeatedly poll like a fool, burning through more than $70.

Freehand sets its own timeout, quietly waits for 24 minutes in a single call, and spends only **$2.28**.

## How does it work?

![](https://miro.medium.com/v2/resize:fit:1400/1*u1T9WQueYwBkqrN1pcTXog.png)

The authors argue that widely used harnesses make decisions on behalf of the model before it even sees the problem: how to approach a task, which tools to use, how long to wait for a command, and what to forget.

For weaker models, these rules serve as crutches. For frontier models, they become cages.

Let’s look at the three decisions that Freehand returns to the model.

- Strategy. The prompt only describes how the loop works. There are no predefined workflows or reminders during the session.
- Execution. There is only one tool: bash(command, timeout_s). When the model needs to read a PDF, filter logs, or click something on the screen, it writes the necessary scripts itself.
- Memory. The conversation is stored in a file called transcript.json using the model provider's native format. The model can prune bulky outputs, summarize completed subtasks, and insert screenshots into its own history to view them.

The difference between Freehand and other harnesses lies in their initial overhead.

According to the paper’s estimates, the fixed components (prompts and tool descriptions) that official harnesses resend to the model at every turn consume **5,200–15,100 tokens, compared to only about 350 tokens for Freehand.**

For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.

## **What happens when we test the same AI with different harnesses?**

The researchers compared different harnesses across five types of tasks while using the same AI models.

The comparisons included official harnesses such as Codex, Claude Code, and Gemini CLI, as well as other publicly available tools.

Across all 11 settings using frontier AI models, including GPT-6-astra and Claude Opus 5.5, Freehand reportedly achieved an average score **5.1 percentage points higher and a cost 49% lower** than their respective official harnesses.

![](https://miro.medium.com/v2/resize:fit:1400/1*B9IzkJnZ7cSVN6QTdP-GVQ.png)

However, when the researchers tested three less capable AI models on a single task, their respective official harnesses scored 5–7 percentage points higher in all three cases.

The predefined rules that support weaker AI models become constraints for frontier AI models.

In the research team’s own words, **“Crutches become cages.”**

The developers also recommend using Freehand with frontier AI models.

When testing this approach for internal document processing, using the same documents and evaluation criteria makes it easier to compare the percentage of relevant information correctly identified and the amount of human correction required.

The key operational consideration is to decide separately how much freedom AI has to determine its own workflow and what information it is allowed to access or modify.

As of December 2026, the publicly available version is still in alpha, with no sandbox or confirmation before execution.

Commands executed by the AI run with the user’s permissions, giving it access to files, networks, and credentials.

The developers recommend running Freehand inside a container or virtual machine when working with untrusted code.

## MCP Bye: **AI still loves the Unix Shell**

This paper has caused quite a stir in the tech community.

---

Personally, I disagree with those who worry that models creating their own tools will create illusions. If you’re using a cutting-edge model, its accuracy in writing Bash scripts has already surpassed the cumbersome APIs expected by humans.

Instead of using a bunch of deterministic tools to limit a probabilistic model, it’s better to give it low-level access and implement proper sandbox isolation.

As model capabilities continue to evolve, the best framework will always be the one that makes the fewest decisions.

While we’re still racking our brains trying to teach AI how to do things, it might already be thinking, “Give me terminal access, and then shut up.”

Humans always love to use mediocre experience to guide geniuses, putting layers of shackles on AI, only to find in the end that AI that is unleashed is half the price of AI that has been disciplined and is also smarter.

## The Future of Agentic AI Architecture

Freehand highlights an emerging shift in artificial intelligence engineering.

Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.

As models become more capable, developers may increasingly focus on providing reliable tools, relevant information and secure execution environments while allowing the models greater flexibility in determining how problems should be solved.

The challenge will be identifying which decisions can safely be delegated to artificial intelligence and which must remain under independent human or system control.

The future of agentic AI may ultimately depend not on eliminating orchestration, but on designing systems that understand when to provide guidance, when to enforce boundaries and when to allow intelligence to operate independently.

Please, if you want full code for this article, check out [my Patreon](https://www.patreon.com/GaoDalie_AI)

### Installing the necessary libraries for operation

```typescript
pip install openai
```

### Complete implementation code (freehand_harness.py)

```python
import os
import sys
import json
import time
import subprocess
from typing import List, Dict, Any
from openai import OpenAI

# ===========================================================================
# 1. A simple and highly flexible system prompt of about 200 words (Freehand Style)
# ===========================================================================
FREEHAND_SYSTEM_PROMPT = """You are a self-directed AI agent equipped with a Linux bash environment.

System Capabilities &amp; Runtime Rules:
1. Tool Interface: You have a single tool `execute_bash`. Use it to inspect files, write code, run tests, and manipulate the environment.
2. Timeout Control: You specify the `timeout_seconds` for each bash command based on your task estimate.
3. Memory Management: Your conversation history is stored natively in `transcript.json`. You can inspect or prune `transcript.json` using standard command-line utilities if history grows too large.
4. Resource Awareness: After every turn, a status meter will report your current token usage, context size, and elapsed time.

Nothing else is decided for you. How you approach the task, how you use your context, and how you solve problems are entirely yours to manage."""

# ===========================================================================
# 2. Only one tool: execute_bash (with configurable timeout)
# ===========================================================================
BASH_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "execute_bash",
        "description": "Execute a bash command with a model-specified timeout.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The bash command to execute."
                },
                "timeout_seconds": {
                    "type": "integer",
                    "description": "Maximum seconds to wait before terminating command execution.",
                    "default": 60
                }
            },
            "required": ["command"]
        }
    }
}
```

## Reference

- https://github.com/microsoft/FreeHand

*📚Feel free to check out my other articles:*

[**Forget Agent Harnesses: Adapter Harness 10x Better**
*How Hugging Face’s harness adapters use reinforcement learning to improve AI agent performance and reduce token…*generativeai.pub](https://generativeai.pub/forget-agent-harnesses-adapter-harness-10x-better-f1bf450a10ea)

[**Forget Agent Harness: Recursive Harness Memory 10x Better**
*It’s been about 2 weeks since I started hearing terms like “Recursive Harness Agent” and “Harness 2.”*medium.com](https://medium.com/data-science-collective/forget-agent-harness-recursive-harness-memory-10x-better-b0d4c419277d)

[**Forget DeepSeek: Amazon Just Broke Local AI**
*Over the past two years, the global AI competition has taken an interesting direction.*pub.towardsai.net](https://pub.towardsai.net/forget-deepseek-amazon-just-broke-local-ai-0ffc19e40bfa)

%% Ab hier: automatisch erzeugt von vault-corrected-v1 – nicht Teil des Originalartikels %%

## Konzepte (MENTIONS)

Nur Fließtext gezählt: ohne Metadatenblock, Code, Bilder, Link-Karten, Autoren- und Werbeblöcke. „zentral“ = mindestens 2 Erwähnungen oder in einer Überschrift.

- [[concepts/ai|AI]] – 20× (zentral, generisch) – „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“
- [[concepts/bash|Bash]] – 4× (zentral) – „Yet they were completely crushed by a bare-bones framework equipped with nothing more than a Bash terminal and a 200-word prompt.“
- [[concepts/microsoft|Microsoft]] – 4× (zentral) – „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“
- [[concepts/agent-harness|Agent Harness]] – 3× (zentral) – „On December 1, 2026, Microsoft open-sourced an agent harness called Freehand, written in Python under the MIT license.“
- [[concepts/api|API]] – 2× (zentral, generisch) – „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“
- [[concepts/claude-code|Claude Code]] – 2× (zentral) – „For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.“
- [[concepts/codex|Codex]] – 2× (zentral) – „One of them is an ablation table: **when Codex’s prompt and 22 tools are added back into the same loop, scores drop by 2.5–3.8 percentage points, while costs increase by 53–68%.**“
- [[concepts/mcp|MCP]] – 2× (zentral) – „Forget MCP.“
- [[concepts/sandbox|Sandbox]] – 2× (zentral) – „As of December 2026, the publicly available version is still in alpha, with no sandbox or confirmation before execution.“
- [[concepts/ai-agents|AI Agents]] – 1× (beiläufig) – „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“
- [[concepts/claude-opus|Claude Opus]] – 1× (beiläufig) – „Across all 11 settings using frontier AI models, including GPT-6-astra and Claude Opus 5.5, Freehand reportedly achieved an average score **5.1 percentage points higher and a cost 49% lower** than their respective official harnesses.“
- [[concepts/gemini-cli|Gemini CLI]] – 1× (beiläufig) – „The comparisons included official harnesses such as Codex, Claude Code, and Gemini CLI, as well as other publicly available tools.“
- [[concepts/prompt-engineering|Prompt Engineering]] – 1× (beiläufig) – „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“
- [[concepts/python|Python]] – 1× (beiläufig) – „On December 1, 2026, Microsoft open-sourced an agent harness called Freehand, written in Python under the MIT license.“
- [[concepts/subagents|Subagents]] – 1× (beiläufig) – „Nothing else — no 20 predefined tools, no plan mode, no sub-agents, and even automatic context compression is disabled by default.“

## Verwandte Artikel

### Thematisch verwandt (RELATED_TO)

- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – Score 0.525 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: specific_concepts_plus_similarity (semantisch 0.565, IDF-Summe spezifischer Konzepte 2.79)
    - Konzept [[concepts/agent-harness|Agent Harness]] (IDF 1.95): hier „On December 1, 2026, Microsoft open-sourced an agent harness called Freehand, written in Python under the MIT license.“ / dort „This environment is typically called an *agent harness*.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.“ / dort „Imagine that you’ve been using Claude Code for a year.“
    - Ähnliche Passage (0.630): hier Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“ / dort Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“
    - Ähnliche Passage (0.537): hier Abschnitt „Einleitung“: „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“ / dort Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“

### Explizite Links (LINKS_TO)

- keine

### Semantisch ähnliche Passagen (SEMANTICALLY_SIMILAR)

- [[articles/10-mcp-servers-that-make-me-wonder-what-else-ai-can-do-b7d4b1d3dfcb|10 MCP Servers That Make Me Wonder What Else AI Can Do]] – Score 0.589 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.642): hier Abschnitt „MCP Bye: AI still loves the Unix Shell“: „Humans always love to use mediocre experience to guide geniuses, putting layers of shackles on AI, only to find in the end that AI that is unleashed is half the price of AI that has been disciplined and is also smarter.“ / dort Abschnitt „Final Thoughts“: „We already know that AI can write code, search the web, summarise documents and answer questions.“
    - Ähnliche Passage (0.589): hier Abschnitt „MCP Bye: AI still loves the Unix Shell“: „Humans always love to use mediocre experience to guide geniuses, putting layers of shackles on AI, only to find in the end that AI that is unleashed is half the price of AI that has been disciplined and is also smarter.“ / dort Abschnitt „Einleitung“: „Some are surprisingly practical, while others are the kind of projects that make you wonder what people will connect to AI next.“
    - Ähnliche Passage (0.535): hier Abschnitt „Einleitung“: „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“ / dort Abschnitt „Final Thoughts“: „What I like about these projects is that they show how much more an AI assistant can do when it has access to the right tools.“
- [[articles/12-wild-mcp-projects-that-show-where-ai-agents-are-heading-next-3d9418be7c2f|12 Wild MCP Projects That Show Where AI Agents Are Heading Next]] – Score 0.584 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.611): hier Abschnitt „MCP Bye: AI still loves the Unix Shell“: „While we’re still racking our brains trying to teach AI how to do things, it might already be thinking, “Give me terminal access, and then shut up.”“ / dort Abschnitt „Where MCP Is Heading Next“: „Instead of treating your terminal AI as a glorified chat box, these 12 open-source projects prove that your local agent can manage your entire development lifecycle from local hardware testing to production security verification.“
    - Ähnliche Passage (0.592): hier Abschnitt „MCP Bye: AI still loves the Unix Shell“: „While we’re still racking our brains trying to teach AI how to do things, it might already be thinking, “Give me terminal access, and then shut up.”“ / dort Abschnitt „Where MCP Is Heading Next“: „Instead of treating your terminal AI as a glorified chat box, these 12 open-source projects prove that your local agent can manage your entire development lifecycle from local hardware testing to production security verification.“
    - Ähnliche Passage (0.549): hier Abschnitt „Einleitung“: „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“ / dort Abschnitt „Einleitung“: „Here are **12 innovative open-source MCP projects** redefining what AI agents can actually do in 2026.“
- [[articles/15-ai-agents-every-software-engineer-should-build-in-2027-ef8a9aa33c5d|15 AI Agents Every Software Engineer Should Build in 2027]] – Score 0.575 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.590): hier Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“ / dort Abschnitt „Stop building chatbot demos. Build agents that can search, reason, write code, operate systems, and solve real engineering problems.“: „But there’s a significant difference between building an application that sends messages to an LLM and building an AI agent that can complete a task.“
    - Ähnliche Passage (0.579): hier Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“ / dort Abschnitt „Final thoughts“: „**Don’t just learn how to prompt an AI model.“
    - Ähnliche Passage (0.554): hier Abschnitt „The Future of Agentic AI Architecture“: „The future of agentic AI may ultimately depend not on eliminating orchestration, but on designing systems that understand when to provide guidance, when to enforce boundaries and when to allow intelligence to operate independently.“ / dort Abschnitt „The engineering challenge“: „**What you’ll learn:** Agent specialization, orchestration, shared state, coordination, and workflow evaluation.“
- [[articles/top-20-open-source-ai-projects-to-look-in-2027-ff9f1ef3fc09|Top 20 Open-Source AI Projects to look in 2027]] – Score 0.573 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.613): hier Abschnitt „Einleitung“: „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“ / dort Abschnitt „Einleitung“: „A review of the **top 20 open-source AI projects on GitHub** reveals that developer attention has moved past raw model capability.“
    - Ähnliche Passage (0.584): hier Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“ / dort Abschnitt „Einleitung“: „A review of the **top 20 open-source AI projects on GitHub** reveals that developer attention has moved past raw model capability.“
    - Ähnliche Passage (0.522): hier Abschnitt „The Future of Agentic AI Architecture“: „The future of agentic AI may ultimately depend not on eliminating orchestration, but on designing systems that understand when to provide guidance, when to enforce boundaries and when to allow intelligence to operate independently.“ / dort Abschnitt „The Four Core Pillars of Open-Source AI“: „Agentic Execution: Tools that allow autonomous agents to operate persistently across messaging gateways, operating systems, and developer terminals.“
- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – Score 0.565 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.630): hier Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“ / dort Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“
    - Ähnliche Passage (0.537): hier Abschnitt „Einleitung“: „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“ / dort Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“
    - Ähnliche Passage (0.528): hier Abschnitt „What happens when we test the same AI with different harnesses?“: „The researchers compared different harnesses across five types of tasks while using the same AI models.“ / dort Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“

### Gemeinsame spezifische Konzepte (SHARES_CONCEPT)

- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – Score 0.115 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/agent-harness|Agent Harness]] (IDF 1.95): hier „On December 1, 2026, Microsoft open-sourced an agent harness called Freehand, written in Python under the MIT license.“ / dort „This environment is typically called an *agent harness*.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.“ / dort „Imagine that you’ve been using Claude Code for a year.“
    - Ignorierte generische Konzepte: AI
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.078 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.“ / dort „From smarter code reviews and live documentation to browser testing and security checks, these plugins give Claude Code a more capable development workflow.“
    - Konzept [[concepts/mcp|MCP]] (IDF 0.69): hier „Forget MCP.“ / dort „MCP, or Model Context Protocol, is a way for AI applications to connect with external tools and services.“
    - Ignorierte generische Konzepte: AI, API
- [[articles/claude-2-0-5-new-features-you-should-try-a11263ad7453|Claude 2.0: 5 New Features You Should Try]] – Score 0.073 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.“ / dort „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“
    - Konzept [[concepts/mcp|MCP]] (IDF 0.69): hier „Forget MCP.“ / dort „MCP (Model Context Protocol) is a technology that powers connectors in Claude Code.“
    - Ignorierte generische Konzepte: AI
- [[articles/15-ai-agents-every-software-engineer-should-build-in-2027-ef8a9aa33c5d|15 AI Agents Every Software Engineer Should Build in 2027]] – Score 0.051 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/sandbox|Sandbox]] (IDF 1.54): hier „As of December 2026, the publicly available version is still in alpha, with no sandbox or confirmation before execution.“ / dort „Build a sandbox that allows an agent to execute tasks without giving it unrestricted access to the developer’s machine.“
    - Ignorierte generische Konzepte: AI, API
