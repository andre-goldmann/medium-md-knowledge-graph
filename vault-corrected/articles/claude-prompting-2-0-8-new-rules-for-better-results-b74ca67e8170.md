---
title: 'Claude Prompting 2.0: 8 New Rules for Better Results'
author: Nick Babich
published: 3 days ago
published_raw: 3 days ago
original_url: https://medium.com/@101/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170
reading_time: 10 min read
medium_post_id: b74ca67e8170
source: Forget MCP. Freehand Harness Microsoft 10x Better | Gao Dalie (高達烈) in Data Science Collective (Mon, 14 Dec 2026 05:10:00 +0000 (UTC))
source_file: articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170.md
content_sha256: 3a4439840a5435801059df65922abe77b4499b40a222f9b6392cda2fd2c99c1d
type: article
concepts:
- Claude
- AI
- Subagents
- Anthropic
- Agent Harness
- CLAUDE.md
- Acceptance Criteria
- Effort Levels
- Claude Code
- Prompt Engineering
- Token Budget
- AI Agents
- Claude Opus
tags:
- medium-article
processing_version: vault-corrected-v1
---
# Claude Prompting 2.0: 8 New Rules for Better Results


![Titelbild](https://miro.medium.com/v2/resize:fit:1400/1*m8FYlzqTLsoPBd2u4LOmng.png)

Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models. Interestingly, many of these anti-patterns were considered best practices not so long ago.

As Claude AI models becomes more capable, we need to rethink not only what instructions we provide to AI but also how much control we give it over the process of completing a task.

In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.

## Understanding AI model harnesses

An AI agent is more than just an AI model. It is a combination of the model and the environment in which it operates.

This environment is typically called an *agent harness*. It includes system instructions, tools, context management mechanisms, skills, validation mechanisms, and resource limits.

One of the biggest challenges when designing a harness is finding the right balance between providing structure to an AI model and giving it the freedom to make its own decisions.

Earlier AI models required significantly more guidance because they weren’t very good at planning, reasoning, managing context, and validating their own work.

![Harness structure vs performance for earlier AI models (before Opus 5.5)](https://miro.medium.com/v2/resize:fit:1400/1*eHVJheqBzFi-xmjJVMMzWg.jpeg)

But latest AI models like Sonnet 5.5 and Opus 5.5 are more capable, and the optimal amount of guidance changes. This makes us rethink how we interact with AI model, what instructions we provide and why.

> *The goal is not to give Claude as few instructions as possible. The goal is to give Claude the instructions it actually needs.*

![Harness structure vs AI performance for newer AI models.](https://miro.medium.com/v2/resize:fit:1400/1*TUR6ORHd3TnBXOi3NPKRKQ.jpeg)

## 1. Define what you want to achieve, not how to achieve it

One of the most important changes in how we should write prompts for the latest Claude AI models is the *transition from process-oriented to outcome-oriented instructions.*

When working with earlier AI models, it was common to provide a detailed, step-by-step workflow for completing a task (i.e., do A, then do B, then do C, etc). But the latest Claude AI models are often capable of finding a more efficient solution to a problem on their own. If you follow old approach and provide a rigid sequence of steps, you will likely prevent Claude from finding a better approach when completing a task for you.

---

![Anthropic illustrates this with a diagram where Claude AI model finds a more optimal path to complete a task for user.](https://miro.medium.com/v2/resize:fit:1400/1*h7jX5LPZt8G7AndGZHX-Fw.jpeg)

### Process-oriented vs. outcome-oriented prompts

Let’s say you want Claude to improve the performance of a web application.

Instead of prompting Claude

```
First, analyse all React components. 
Next, identify unnecessary re-renders. 
Then, add memoization to components, optimize API calls, and implement lazy 
loading. 
Finally, review all changes.
```

You should prompt:

```
Improve the performance of the dashboard, with a particular focus on 
initial loading time and interaction responsiveness. 
Identify the actual performance bottlenecks before making changes. 
Preserve existing functionality and measure performance before and 
after your changes.
```

The problem with the first prompt is that we’re making decisions about the solution *before* Claude has even investigated the problem.

What if unnecessary re-renders aren’t the actual performance bottleneck? Claude might spend time optimizing something that doesn’t need optimization.

Thats why I recommend focusing your instructions on four things:

- Goal: What do you want to achieve?
- Reasoning: Why is this goal important?
- Constraints: What boundaries should Claude respect?
- Acceptance criteria: How will you know that the work is done?

Prescribe specific implementation steps **only** when those steps are genuinely important to the outcome.

## 2. Replace verification rituals with meaningful acceptance criteria

Earlier Claude models sometimes reported that their work was completed without properly checking it.

That’s why many of us started adding ad hoc instructions like these to our prompts and CLAUDE.md files:

- Double-check your work.
- Triple-check your implementation.
- Make sure you don’t make any mistakes.
- Review everything before completing the task.

But the latest Claude AI models have become much better at checking their own work and unnecessary instructions can bring more harm than good.

---

![“Double-check” instruction in prompt lead to higher token consumption for Claude AI model.](https://miro.medium.com/v2/resize:fit:1400/1*WyhbeAjK794Rm1XeujCUOw.jpeg)

Does this mean we should get rid of all explicit validation instructions in our prompts and skills?

No.

> There is a fundamental difference between telling Claude to check its work and telling Claude what makes the work acceptable.

Claude can determine how to validate its output, but it cannot necessarily know all the acceptance criteria that are specific to your product, business, or development process.

For example, Claude might consider a newly implemented checkout experience complete because the code works and all automated tests pass. But your definition of done might also include compatibility with a very specific payment provider that Claude is unaware of.

### Replace generic validation instructions with specific criteria

Speaking of validation instructions in our prompts, we need to add specific criteria in validation instructions.

Instead of writing prompts like:

```
Double-check your work and make sure the checkout experience is 
properly implemented.
```

Use the prompts

```
The checkout experience is considered complete when users can
finish a purchase using only a keyboard, can recover from a failed
payment without losing their information, and 
complete the flow on mobile devices with a 375px viewport. 

Existing checkout tests must also pass.
```

Notice that the second prompt doesn’t micromanage the validation process. Instead, it *defines what Claude needs to validate*.

It’s also worth reviewing how frequently you ask Claude to validate its work. You don’t necessarily need a separate reviewer agent to evaluate every intermediate action. In many cases, a meaningful completion check is more valuable than multiple superficial reviews throughout the process.

> *Don’t remove validation. Remove validation that doesn’t add value.*

## 3. Use effort levels instead of instruction boosters

If you’ve been working with Claude for a while, you’ve probably developed a (bad) habit of writing certain instructions in uppercase:

- IMPORTANT: Pay attention to every detail.
- CRITICAL: Think carefully before making changes.
- ALWAYS double-check your implementation.
- MUST thoroughly analyse the problem.

I call these instructions *shouters*.

Earlier AI models sometimes needed this additional emphasis to pay more attention to particular instructions. But newer Claude AI models are more responsive to instructions, and excessive emphasis can lead to unnecessary work.

---

A better way to control how much intellectual effort Claude puts into a task is to adjust its effort level.

![Changing effort level for Opus 5.5](https://miro.medium.com/v2/resize:fit:1400/1*tZE3ZC9x6ZAdYq_GPomzmA.gif)

If the work Claude produces looks shallow, try increasing its effort level before rewriting your prompt or adding more instructions.

The same principle applies to scripted reasoning. You don’t need to prescribe an elaborate thinking process or ask Claude to reveal every intermediate reasoning step. Modern models have their own built-in reasoning mechanisms.

Instead of

```
Think VERY HARD about this problem. Explore every possible solution. 
Analyse each option multiple times before making a decision.
```

Try:

```
Evaluate the available architectural approaches, explain their key 
trade-offs, and recommend the solution that best balances maintainability, 
performance, and implementation complexity.
```

Use a higher effort setting if the task warrants deeper analysis.

## 4. Give Claude flexible tools rather than narrow workflows

When we create tools and skills for AI agents, we often try to anticipate every action an agent might need to perform.

For example, when building a design system workflow, we might create separate tools for finding components, checking typography, inspecting spacing, and identifying design token inconsistencies.

While this approach can work, it can also limit Claude’s ability to solve problems that we didn’t anticipate.

Consider two different approaches to building a design system audit skill.

### **Approach A: A rigid workflow**

- Inspect buttons.
- Inspect input fields.
- Inspect typography.
- Inspect colours.
- Inspect spacing.
- Generate a report.

### **Approach B: A flexible workflow**

```vbnet
Audit the application against the existing design system. 
Use the available design system documentation, component library,
source code, and browser tools to identify inconsistencies.
Prioritize findings based on their impact on users and the cost of
fixing them.
```

The second approach gives Claude the freedom to determine which areas require the most attention.

Imagine the product has perfectly consistent typography but significant accessibility problems in its interactive components. A rigid workflow might encourage Claude to spend an equal amount of time on both.

The key principle here is to provide Claude with sufficiently capable tools and let it determine how to combine them.

## 5. Let Claude decide when to use subagents

Claude has gotten better not only at managing its context but also at delegating work to subagents without being explicitly told to do so.

Anthropic found that, across several enterprise deployments, a generalist agent equipped with skills often performed better than a predefined team of specialist subagents.

---

![Generalist AI agent provides the same quality of output but cheaper.](https://miro.medium.com/v2/resize:fit:1400/1*IefVV3N4Ia_SHhR0mZMFbA.jpeg)

One of the reasons for this is that subagents introduce additional overhead. They need to receive context, independently perform work, and communicate their findings back to the primary agent. In some cases, multiple agents end up doing essentially the same work.

Imagine that you have the following instruction in your CLAUDE.md file:

Instead of:

```css
For every feature, delegate research to a researcher agent,
implementation to a developer agent, and validation to a reviewer agent.
```

Try:

```
Use subagents when parts of the task can be investigated independently,
when parallel execution significantly reduces completion time, or
when isolating large amounts of context is beneficial. Otherwise,
handle the work directly.
```

The second instruction doesn’t prevent Claude from using subagents. It helps Claude make a more informed decision about when delegation is actually worthwhile.

*Pro tip:* A good mental model for using subagents is to organize work around context and dependencies rather than traditional job titles.

For example, if you’re changing a single UI component, forcing three different agents (i.e., UX auditor, UI designer, QA tester) to participate in the process will likely introduce unnecessary overhead.

> *A more complex agent architecture doesn’t automatically produce a better result.*

## 6. Give Claude a realistic token budget

Token consumption is another important factor that influences the quality of the work Claude produces.

Different Claude AI models can consume significantly different numbers of tokens when completing the same task. A token budget that works well for one model might be insufficient for another.

---

![Token budget vs amount of work done.](https://miro.medium.com/v2/resize:fit:1400/1*N0FrqUoUKWCoRQv-OloaJQ.jpeg)

Interestingly, the smaller budget wasn’t technically enforced. Claude was aware of the remaining tokens and decided to wrap up its work prematurely.

This is particularly important when building skills or agentic workflows intended to handle complex, long-running tasks. Because atoken budget should help Claude allocate resources effectively rather than encourage it to stop before completing the work.

For example, instead of arbitrarily limiting Claude to a small number of tokens, explain your priorities:

```
Prioritize correctness and completeness over minimizing token consumption.
Focus on the requested functionality and avoid unrelated refactoring.
If a genuine resource limit prevents completion, clearly identify the
remaining work and preserve the progress you've made.
```

If cost is an important factor in your workflow, experiment with different resource budgets and compare the quality of the results.

## 7. Tell Claude how much time it has and what to prioritize

When we give Claude a task, we rarely communicate *how important execution time is to us.*

But there is a significant difference between a task where we want the best possible result and a task where we want a reasonably good result as quickly as possible.

Consider these two prompts.

### **A: Quality-oriented prompt**

```
Audit the application's accessibility. Prioritize completeness and accuracy.
Investigate complex issues and provide evidence for your findings.
```

### **B: Speed-oriented prompt**

```
Perform a quick accessibility audit of the application's five most
important screens. Focus on high-impact issues and prioritize findings
that prevent users from completing core tasks.
```

Both prompts describe an accessibility audit, but they communicate different expectations about the amount of work Claude should perform.

When Claude has access to reliable information about its remaining execution time, it can also make better decisions about which tasks to perform and which tasks to delegate.

> Clearly mention in your prompt whether speed, cost, or quality is your primary concern.

## 8. Regularly audit your existing instructions

One of the biggest mistakes you can make when working with AI tools is treating your CLAUDE.md files and skills as permanent documents.

Imagine that you’ve been using Claude Code for a year. During this time, you’ve accumulated dozens or even hundreds of instructions designed to prevent Claude from making particular mistakes.

But how many of those instructions are still relevant to the latest Claude AI models?

Every time you upgrade to a significantly more capable model, it’s worth reviewing the instructions you’ve accumulated.

The good news is that you don’t have to perform this audit manually.

Anthropic introduced a built-in command in Claude Code that helps identify potentially outdated or counterproductive instructions.

First is the command that helps you identify instructions that might be limiting Claude’s performance.

```bash
/doctor prompt-audit
```

And if you’re building custom agent harnesses on the Claude Platform, Anthropic also provides two commands:

```bash
/claude-api prompt-audit
/claude-api harness-audit
```

---

I recommend reviewing the proposed changes rather than blindly accepting all of them.

*Reference: “[Unhobbling agent harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/)” by Anthropic, Dec 8, 20226*

## Want to master Claude Code?

Check out my complete guide to Claude Code, packed with highly practical insights on how you can integrate it into your design process. This guide is updated on a weekly basis, so you’ll always get the latest information about Claude Code.

[**Claude Code: Practical Guide for Product Designers**
*Practical guide for product designers who want to master Claude Code It covers the following topics: Claude Code Best…*babich.gumroad.com](https://babich.gumroad.com/l/claude)

%% Ab hier: automatisch erzeugt von vault-corrected-v1 – nicht Teil des Originalartikels %%

## Konzepte (MENTIONS)

Nur Fließtext gezählt: ohne Metadatenblock, Code, Bilder, Link-Karten, Autoren- und Werbeblöcke. „zentral“ = mindestens 2 Erwähnungen oder in einer Überschrift.

- [[concepts/claude|Claude]] – 50× (zentral) – „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“
- [[concepts/ai|AI]] – 10× (zentral, generisch) – „As Claude AI models becomes more capable, we need to rethink not only what instructions we provide to AI but also how much control we give it over the process of completing a task.“
- [[concepts/subagents|Subagents]] – 7× (zentral) – „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“
- [[concepts/anthropic|Anthropic]] – 5× (zentral) – „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“
- [[concepts/agent-harness|Agent Harness]] – 4× (zentral) – „This environment is typically called an *agent harness*.“
- [[concepts/claude-md|CLAUDE.md]] – 4× (zentral) – „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“
- [[concepts/acceptance-criteria|Acceptance Criteria]] – 3× (zentral) – „Acceptance criteria: How will you know that the work is done?“
- [[concepts/effort-levels|Effort Levels]] – 3× (zentral) – „A better way to control how much intellectual effort Claude puts into a task is to adjust its effort level.“
- [[concepts/claude-code|Claude Code]] – 2× (zentral) – „Imagine that you’ve been using Claude Code for a year.“
- [[concepts/prompt-engineering|Prompt Engineering]] – 2× (zentral) – „Instead of prompting Claude“
- [[concepts/token-budget|Token Budget]] – 2× (zentral) – „A token budget that works well for one model might be insufficient for another.“
- [[concepts/ai-agents|AI Agents]] – 1× (beiläufig) – „When we create tools and skills for AI agents, we often try to anticipate every action an agent might need to perform.“
- [[concepts/claude-opus|Claude Opus]] – 1× (beiläufig) – „But latest AI models like Sonnet 5.5 and Opus 5.5 are more capable, and the optimal amount of guidance changes.“

## Verwandte Artikel

### Thematisch verwandt (RELATED_TO)

- [[articles/claude-2-0-5-new-features-you-should-try-a11263ad7453|Claude 2.0: 5 New Features You Should Try]] – Score 0.766 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: strong_semantic_similarity, specific_concepts_plus_similarity (semantisch 0.618, IDF-Summe spezifischer Konzepte 5.92)
    - Konzept [[concepts/claude-md|CLAUDE.md]] (IDF 1.95): hier „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“ / dort „To understand how Claude Memory works, we need to focus on two key parts of the contextual memory: CLAUDE.md and MEMORY.md“
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“ / dort „Claude takes on the task for you, breaks it down into sub tasks and then handles them to subagents, assigning subagents to the individual subtasks in Threads.“
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“ / dort „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“
    - Konzept [[concepts/anthropic|Anthropic]] (IDF 0.85): hier „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“ / dort „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Imagine that you’ve been using Claude Code for a year.“ / dort „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“
    - Ähnliche Passage (0.649): hier Abschnitt „Let Claude decide when to use subagents“: „Claude has gotten better not only at managing its context but also at delegating work to subagents without being explicitly told to do so.“ / dort Abschnitt „Claude Projects“: „What’s quite interesting is that the Claude AI model plays a different role in Claude Projects: *Claude acts as a* *manager*.“
    - Ähnliche Passage (0.626): hier Abschnitt „Let Claude decide when to use subagents“: „*Pro tip:* A good mental model for using subagents is to organize work around context and dependencies rather than traditional job titles.“ / dort Abschnitt „Claude Projects“: „And the nice thing is that most of the time you don’t need to interact with all the subagents; you can interact directly with the manager that handles the job.“
- [[articles/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929|Forget MCP. Freehand Harness Microsoft 10x Better]] – Score 0.525 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: specific_concepts_plus_similarity (semantisch 0.565, IDF-Summe spezifischer Konzepte 2.79)
    - Konzept [[concepts/agent-harness|Agent Harness]] (IDF 1.95): hier „This environment is typically called an *agent harness*.“ / dort „On December 1, 2026, Microsoft open-sourced an agent harness called Freehand, written in Python under the MIT license.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Imagine that you’ve been using Claude Code for a year.“ / dort „For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.“
    - Ähnliche Passage (0.630): hier Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“ / dort Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“
    - Ähnliche Passage (0.537): hier Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“ / dort Abschnitt „Einleitung“: „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“
- [[articles/local-llm-batching-as-a-way-past-the-gpu-limits-de4481a1674d|Local LLM Batching as a Way Past the GPU Limits]] – Score 0.507 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: specific_concepts_plus_similarity (semantisch 0.535, IDF-Summe spezifischer Konzepte 2.79)
    - Konzept [[concepts/prompt-engineering|Prompt Engineering]] (IDF 1.54): hier „Instead of prompting Claude“ / dort „Every sub-agent starts from the same parent prefix: the system prompt, the tool schemas and the conversation so far.“
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“ / dort „Subagents as an effective way to perform more work per time span“
    - Ähnliche Passage (0.536): hier Abschnitt „Let Claude decide when to use subagents“: „*A more complex agent architecture doesn’t automatically produce a better result.*“ / dort Abschnitt „Wiring parallel sub-agents into the coding agent loop“: „The agent runs that in rounds: generate every live sub-agent’s reply, run their tool calls on the main thread (where permission prompts, previews and MCP clients stay race-free), feed back the results, repeat.“
    - Ähnliche Passage (0.535): hier Abschnitt „Let Claude decide when to use subagents“: „In some cases, multiple agents end up doing essentially the same work.“ / dort Abschnitt „Wiring parallel sub-agents into the coding agent loop“: „The agent runs that in rounds: generate every live sub-agent’s reply, run their tool calls on the main thread (where permission prompts, previews and MCP clients stay race-free), feed back the results, repeat.“

### Explizite Links (LINKS_TO)

- keine

### Semantisch ähnliche Passagen (SEMANTICALLY_SIMILAR)

- [[articles/claude-2-0-5-new-features-you-should-try-a11263ad7453|Claude 2.0: 5 New Features You Should Try]] – Score 0.618 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.649): hier Abschnitt „Let Claude decide when to use subagents“: „Claude has gotten better not only at managing its context but also at delegating work to subagents without being explicitly told to do so.“ / dort Abschnitt „Claude Projects“: „What’s quite interesting is that the Claude AI model plays a different role in Claude Projects: *Claude acts as a* *manager*.“
    - Ähnliche Passage (0.626): hier Abschnitt „Let Claude decide when to use subagents“: „*Pro tip:* A good mental model for using subagents is to organize work around context and dependencies rather than traditional job titles.“ / dort Abschnitt „Claude Projects“: „And the nice thing is that most of the time you don’t need to interact with all the subagents; you can interact directly with the manager that handles the job.“
    - Ähnliche Passage (0.580): hier Abschnitt „Regularly audit your existing instructions“: „First is the command that helps you identify instructions that might be limiting Claude’s performance.“ / dort Abschnitt „Memory 2.0“: „In your chat with Claude, you can click ***Activity Panel***→ ***Instructions*** and see what instructions Claude has in the CLAUDE.md file.“
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.571 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.584): hier Abschnitt „Regularly audit your existing instructions“: „First is the command that helps you identify instructions that might be limiting Claude’s performance.“ / dort Abschnitt „Frequently Asked Questions > Do Claude Code plugins automatically write and fix all my code?“: „Plugins extend Claude's capabilities, but they don't guarantee correct results.“
    - Ähnliche Passage (0.569): hier Abschnitt „Regularly audit your existing instructions“: „First is the command that helps you identify instructions that might be limiting Claude’s performance.“ / dort Abschnitt „Frequently Asked Questions > Do Claude Code plugins automatically write and fix all my code?“: „Plugins extend Claude's capabilities, but they don't guarantee correct results.“
    - Ähnliche Passage (0.561): hier Abschnitt „Regularly audit your existing instructions“: „First is the command that helps you identify instructions that might be limiting Claude’s performance.“ / dort Abschnitt „Einleitung“: „Instead of asking Claude to do everything with its default setup, you can give it tools designed for particular development tasks.“
- [[articles/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929|Forget MCP. Freehand Harness Microsoft 10x Better]] – Score 0.565 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.630): hier Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“ / dort Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“
    - Ähnliche Passage (0.537): hier Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“ / dort Abschnitt „Einleitung“: „When I first read this new Microsoft paper, I thought all those AI agent teams spending their days writing thousands of words of system prompts and wrapping dozens of API tools were probably having a collective breakdown.“
    - Ähnliche Passage (0.528): hier Abschnitt „Understanding AI model harnesses“: „An AI agent is more than just an AI model.“ / dort Abschnitt „What happens when we test the same AI with different harnesses?“: „The researchers compared different harnesses across five types of tasks while using the same AI models.“

### Gemeinsame spezifische Konzepte (SHARES_CONCEPT)

- [[articles/claude-2-0-5-new-features-you-should-try-a11263ad7453|Claude 2.0: 5 New Features You Should Try]] – Score 0.242 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude-md|CLAUDE.md]] (IDF 1.95): hier „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“ / dort „To understand how Claude Memory works, we need to focus on two key parts of the contextual memory: CLAUDE.md and MEMORY.md“
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“ / dort „Claude takes on the task for you, breaks it down into sub tasks and then handles them to subagents, assigning subagents to the individual subtasks in Threads.“
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“ / dort „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“
    - Konzept [[concepts/anthropic|Anthropic]] (IDF 0.85): hier „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“ / dort „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Imagine that you’ve been using Claude Code for a year.“ / dort „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“
    - Ignorierte generische Konzepte: AI
- [[articles/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929|Forget MCP. Freehand Harness Microsoft 10x Better]] – Score 0.115 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/agent-harness|Agent Harness]] (IDF 1.95): hier „This environment is typically called an *agent harness*.“ / dort „On December 1, 2026, Microsoft open-sourced an agent harness called Freehand, written in Python under the MIT license.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Imagine that you’ve been using Claude Code for a year.“ / dort „For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.“
    - Ignorierte generische Konzepte: AI
- [[articles/claude-duet-explained-how-technical-people-should-use-anthropics-new-personal-ai-agent-3bb369ee0271|Claude Duet Explained: How Technical People Should Use Anthropic’s New Personal AI Agent]] – Score 0.110 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“ / dort „It is the first Claude product built to run unattended, on a schedule, against your real inbox and tools.“
    - Konzept [[concepts/anthropic|Anthropic]] (IDF 0.85): hier „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“ / dort „On October 21, 2026, Anthropic shipped something different.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Imagine that you’ve been using Claude Code for a year.“ / dort „Claude Code is the agentic coding tool for your terminal and repositories.“
    - Ignorierte generische Konzepte: AI
- [[articles/local-llm-batching-as-a-way-past-the-gpu-limits-de4481a1674d|Local LLM Batching as a Way Past the GPU Limits]] – Score 0.064 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/prompt-engineering|Prompt Engineering]] (IDF 1.54): hier „Instead of prompting Claude“ / dort „Every sub-agent starts from the same parent prefix: the system prompt, the tool schemas and the conversation so far.“
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“ / dort „Subagents as an effective way to perform more work per time span“
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.059 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“ / dort „Imagine asking Claude to build a website and then having it check the design, test the website in a real browser, review the code for security problems, and help you prepare a GitHub pull request.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Imagine that you’ve been using Claude Code for a year.“ / dort „From smarter code reviews and live documentation to browser testing and security checks, these plugins give Claude Code a more capable development workflow.“
    - Ignorierte generische Konzepte: AI
