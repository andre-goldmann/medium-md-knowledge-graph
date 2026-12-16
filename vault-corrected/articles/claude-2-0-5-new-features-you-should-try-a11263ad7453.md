---
title: 'Claude 2.0: 5 New Features You Should Try'
author: Nick Babich
published: 2 days ago
published_raw: 2 days ago
original_url: https://medium.com/@101/claude-2-0-5-new-features-you-should-try-a11263ad7453
reading_time: 7 min read
medium_post_id: a11263ad7453
source: Forget MCP. Freehand Harness Microsoft 10x Better | Gao Dalie (高達烈) in Data Science Collective (Mon, 14 Dec 2026 05:10:00 +0000 (UTC))
source_file: articles/claude-2-0-5-new-features-you-should-try-a11263ad7453.md
content_sha256: 7b8dfb6e0a02b391f9da775027107c8118315f78dc8859fd06a70583937cc674
type: article
concepts:
- Claude
- MCP
- Claude Meetings
- Anthropic
- Claude Code
- Claude Apps
- CLAUDE.md
- Subagents
- AI
- Claude Projects
- Claude Opus
- Figma
- GitHub
- MCP Server
tags:
- medium-article
processing_version: vault-corrected-v1
---
# Claude 2.0: 5 New Features You Should Try


![Titelbild](https://miro.medium.com/v2/resize:fit:1400/1*w-Fg1KmZj2pUHDdGWSQXfg.png)

Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.

In this article, I want to review each feature and explain how you can use them in product design.

## 1. Claude Apps

You can now turn pretty much any custom Claude Artifact that you built in a Claude chat into a desktop app. The app will be powered by a Claude AI model, which makes Claude Apps a very powerful way of building AI-first products (products that use AI to streamline daily routines), such as email inbox cleaners, task prioritizers, etc.

![Prompting Claude to build a new artifact.](https://miro.medium.com/v2/resize:fit:1400/0*Auw3Eor9BKEJETKn.png)

![Turning artifact into a deesktop app.](https://miro.medium.com/v2/resize:fit:1400/0*ioX1h4lLcoDuAy0R.gif)

![New app will be installed on your computer.](https://miro.medium.com/v2/resize:fit:1400/0*oMAo_5tAcBaWxMl3.gif)

But there are 3 important things worth mentioning.

- First, Claude Apps will need tokens to run, and they will use your account’s token quota to perform operations.
- Second, Claude Apps will need internet access to function. Because many operations will be processed in Anthropic’s cloud, you need to be online.
- Third, Claude Apps you create can be shared with other people. For example, your teammates can install a Claude app you’ve created in a single click, and it will run on their computers. But if your Claude App uses connectors (you connect to third-party services), your teammates will need to configure their own connectors.

I wrote a dedicated article about Claude Apps with key things you need to consider when building and using Claude app.

[**Claude Apps: The NEW Must-Try Claude Feature**
*Anthropic has just released a new feature that created a huge buzz in the tech industry.*uxplanet.org](https://uxplanet.org/claude-apps-the-new-must-try-claude-feature-cb3be1fd6ed0)

## 2. Memory 2.0

Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.

To understand how Claude Memory works, we need to focus on two key parts of the contextual memory: CLAUDE.md and MEMORY.md

Although the best practices for CLAUDE.md has changed over the time, it still plays a key role in creating context for Claude, and it’s the first file that it reads when it starts working on your project.

[**CLAUDE.md NEW Best Practices**
*CLAUDE.md is a Markdown file that Claude Code loads every time it works on a project. Before the release of Opus 5.5…*uxplanet.org](https://uxplanet.org/claude-md-new-best-practices-c48a1dbd5d5d)

Originally, this file, although it existed in the project directory, was not visible in the Claude interface. What Anthropic did was implement a very simple yet effective solution: *they put it in the right-side panel of the UI.*

In your chat with Claude, you can click ***Activity Panel***→ ***Instructions*** and see what instructions Claude has in the CLAUDE.md file.

![Activity panel for the Claude session.](https://miro.medium.com/v2/resize:fit:1400/1*zUZ-4N2-bbQta2K9RbyUdA.gif)

If your CLAUDE.md is empty, you will see a button called “*Draft for me*” that will make Claude analyze the project directory & your conversation with Claude, and, based on this analysis, create an initial draft of the file for your review and refinement.

![Click “Draft for me” to create a first draft of CLAUDE.md](https://miro.medium.com/v2/resize:fit:1400/1*uf3NT32hAVcuNDL_MVXbNg.png)

In Memory, Claude will save every note you make for Claude while working on a project.

![Empty Memory in Claude Code.](https://miro.medium.com/v2/resize:fit:1400/1*WffvdM5zGU-sMoSMMei0nw.png)

For example, if I want to add a timestamp in every code change, I can prompt Claude

```
Add information to MEMORY.md that I want to add a timestamp in every code change
```

And it will add this instruction to the Memory.

![Instructions added to Memory.](https://miro.medium.com/v2/resize:fit:1400/1*f08u1G2daM675j2pF1ClXg.png)

## 3. Claude Projects

Claude Projects is Anthropic’s attempt to give you a more controlled and comfortable environment while you’re working on a project.

Instead of starting a new chat every time you want Claude to do something with your product, you can create a dedicated project.

![Creating new project in Claude Code.](https://miro.medium.com/v2/resize:fit:1400/1*QLIRxeCbUUDcuwVGqRG7JQ.png)

This will make it easier for both you and Claude to complete tasks, as Claude will have access to the project’s contextual details (called project memory). So you don’t need to brief Claude over and over again with specific details it needs to know.

What’s quite interesting is that the Claude AI model plays a different role in Claude Projects: *Claude acts as a* *manager*.

Claude takes on the task for you, breaks it down into sub tasks and then handles them to subagents, assigning subagents to the individual subtasks in Threads. And the nice thing is that most of the time you don’t need to interact with all the subagents; you can interact directly with the manager that handles the job.

![Creating new project in Claude Code and completing task in threads.](https://miro.medium.com/v2/resize:fit:1400/1*DM2YEqkf5OhgvURMIhNmBQ.gif)

But if you want to steer subgent, you can easily do that. In the threads, you can see all the chats that the Claude project manager started, and you can click on the threads to see what’s going on there. The great thing is that if you see that you need to correct subagents in threads, you can do it directly by sending comments in that thread.

![You can steer Claude’s agent behaviour in Threads by providing a contextual comment.](https://miro.medium.com/v2/resize:fit:1400/1*JXm6cxGCpZOkUdNgSKBqBA.gif)

## 4. MCP 2.0 in Claude Code

MCP (Model Context Protocol) is a technology that powers connectors in Claude Code. Every time we connect to a third-party tool, like Figma or GitHub, in most cases, the connector that is used will use MCP.

Anthropic has made huge progress with MCP, and perhaps the most notable change for MCP is that we now have *skills over MCP.*

![Skills over MCP is one of the key features of new MCP 2.0.](https://miro.medium.com/v2/resize:fit:1400/0*3qjhbwTqMhRmciGF.png)

And here is why this is so important. MCP comes with methods that perform certain actions in the third-party tool, but Claude used to have very limited information on what each method did.

With MCP 1.0, Claude AI model had to analyze the purpose of each method on the fly. This could easily lead to suboptimal usage of methods. Sometimes, Claude can perform a few extra actions in order to find the right approach, and this typically leads to extra token usage.

Skills solve this problem by teaching Claude how to use methods more effectively. They come with explanations and best practices on how to use the methods that come with MCP more effectively.

MCP 2.0 also allows you to manually trigger a skill that comes with an MCP server. Simply type `/` in Claude Code, and you will see available skills in the `server:skill` format. For example:

```bash
/docs:pdf report.pdf
```

Learn more about MCP 2.0 in my other article:

[**MCP 2.0: The BIGGEST MCP Upgrade Yet Just Dropped**
*Model Context Protocol (MCP) just got a major upgrade, more than two years after its original release. The changes are…*uxplanet.org](https://uxplanet.org/mcp-2-0-the-biggest-mcp-upgrade-yet-just-dropped-e295e32b687a)

## 5. Claude Meetings

Creating proper context for AI is one of the biggest challenges when using Claude Code. The better the context we create for Claude, the more relevant the output it will generate for us.

But the problem with creating context is that, many times, very critical information is available *outside of the documentation layer*. Key information is discussed on team’s meetings. We talk about plans in meetings, discuss priorities and who will work on what, and share the ideas that we will work on in the future. Without this kind of information, Claude can easily miss important details about where our product design is headed.

Anthropic knows about this problem and has found a very elegant solution: Claude Meetings. And no, Claude Meetings is not a replacement for Google Meet or Zoom. In fact, Claude Meetings is a replacement for note-takers like Fireflies. This feature allows Claude to join the meeting as a participant, take notes, and answer contextual questions in context.

![Claude participants the meeting along with other team members.](https://miro.medium.com/v2/resize:fit:1400/0*dgsbP9whzmPcEh4o.png)

![You can Claude to do something right in the context of the meeting.](https://miro.medium.com/v2/resize:fit:1400/0*UsnfmXf5IWBqpc3T.png)

But the biggest benefit of using Claude Meetings is that Claude’s context will be enriched with information Claude captures during the meeting. So you will have a very nice way to keep Claude’s contextual information up to date without spending extra time refining it.

![Dedicated page with meeting notes that Claude creates for the team.](https://miro.medium.com/v2/resize:fit:1400/0*XfJ7nyCwbV50GI5Z.png)

Its important to mention 3 important limitations of Claude Meetings:

- First, Claude Meetings is currently available only for paid Claude Team or Enterprise plans (Claude Pro plan doesn’t have Claude Meetings yet).
- Second, Claude Meetings is currently available only for Google Meet (but I believe it will support Zoom and other video calling apps soon).
- Claude AI assistant can be very slow when it answers contextual questions during the meeting.

## Want to master Claude Code?

Check out my complete guide to Claude Code, packed with highly practical insights on how you can integrate it into your design process. This guide is updated on a weekly basis, so you’ll always get the latest information about Claude Code.

[**Claude Code: Practical Guide for Product Designers**
*Practical guide for product designers who want to master Claude Code It covers the following topics: Claude Code Best…*babich.gumroad.com](https://babich.gumroad.com/l/claude)

%% Ab hier: automatisch erzeugt von vault-corrected-v1 – nicht Teil des Originalartikels %%

## Konzepte (MENTIONS)

Nur Fließtext gezählt: ohne Metadatenblock, Code, Bilder, Link-Karten, Autoren- und Werbeblöcke. „zentral“ = mindestens 2 Erwähnungen oder in einer Überschrift.

- [[concepts/claude|Claude]] – 40× (zentral) – „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“
- [[concepts/mcp|MCP]] – 14× (zentral) – „MCP (Model Context Protocol) is a technology that powers connectors in Claude Code.“
- [[concepts/claude-meetings|Claude Meetings]] – 9× (zentral) – „Anthropic knows about this problem and has found a very elegant solution: Claude Meetings.“
- [[concepts/anthropic|Anthropic]] – 7× (zentral) – „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“
- [[concepts/claude-code|Claude Code]] – 7× (zentral) – „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“
- [[concepts/claude-apps|Claude Apps]] – 6× (zentral) – „The app will be powered by a Claude AI model, which makes Claude Apps a very powerful way of building AI-first products (products that use AI to streamline daily routines), such as email inbox cleaners, task prioritizers, etc.“
- [[concepts/claude-md|CLAUDE.md]] – 5× (zentral) – „To understand how Claude Memory works, we need to focus on two key parts of the contextual memory: CLAUDE.md and MEMORY.md“
- [[concepts/subagents|Subagents]] – 4× (zentral) – „Claude takes on the task for you, breaks it down into sub tasks and then handles them to subagents, assigning subagents to the individual subtasks in Threads.“
- [[concepts/ai|AI]] – 3× (zentral, generisch) – „The app will be powered by a Claude AI model, which makes Claude Apps a very powerful way of building AI-first products (products that use AI to streamline daily routines), such as email inbox cleaners, task prioritizers, etc.“
- [[concepts/claude-projects|Claude Projects]] – 3× (zentral) – „Claude Projects is Anthropic’s attempt to give you a more controlled and comfortable environment while you’re working on a project.“
- [[concepts/claude-opus|Claude Opus]] – 1× (beiläufig) – „Before the release of Opus 5.5…*uxplanet.org](https://uxplanet.org/claude-md-new-best-practices-c48a1dbd5d5d)“
- [[concepts/figma|Figma]] – 1× (beiläufig) – „Every time we connect to a third-party tool, like Figma or GitHub, in most cases, the connector that is used will use MCP.“
- [[concepts/github|GitHub]] – 1× (beiläufig) – „Every time we connect to a third-party tool, like Figma or GitHub, in most cases, the connector that is used will use MCP.“
- [[concepts/mcp-server|MCP Server]] – 1× (beiläufig) – „MCP 2.0 also allows you to manually trigger a skill that comes with an MCP server.“

## Verwandte Artikel

### Thematisch verwandt (RELATED_TO)

- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – Score 0.766 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: strong_semantic_similarity, specific_concepts_plus_similarity (semantisch 0.618, IDF-Summe spezifischer Konzepte 5.92)
    - Konzept [[concepts/claude-md|CLAUDE.md]] (IDF 1.95): hier „To understand how Claude Memory works, we need to focus on two key parts of the contextual memory: CLAUDE.md and MEMORY.md“ / dort „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „Claude takes on the task for you, breaks it down into sub tasks and then handles them to subagents, assigning subagents to the individual subtasks in Threads.“ / dort „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“
    - Konzept [[concepts/anthropic|Anthropic]] (IDF 0.85): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“ / dort „Imagine that you’ve been using Claude Code for a year.“
    - Ähnliche Passage (0.649): hier Abschnitt „Claude Projects“: „What’s quite interesting is that the Claude AI model plays a different role in Claude Projects: *Claude acts as a* *manager*.“ / dort Abschnitt „Let Claude decide when to use subagents“: „Claude has gotten better not only at managing its context but also at delegating work to subagents without being explicitly told to do so.“
    - Ähnliche Passage (0.626): hier Abschnitt „Claude Projects“: „And the nice thing is that most of the time you don’t need to interact with all the subagents; you can interact directly with the manager that handles the job.“ / dort Abschnitt „Let Claude decide when to use subagents“: „*Pro tip:* A good mental model for using subagents is to organize work around context and dependencies rather than traditional job titles.“
- [[articles/claude-duet-explained-how-technical-people-should-use-anthropics-new-personal-ai-agent-3bb369ee0271|Claude Duet Explained: How Technical People Should Use Anthropic’s New Personal AI Agent]] – Score 0.548 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: strong_semantic_similarity, specific_concepts_plus_similarity (semantisch 0.611, IDF-Summe spezifischer Konzepte 2.72)
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „It is the first Claude product built to run unattended, on a schedule, against your real inbox and tools.“
    - Konzept [[concepts/anthropic|Anthropic]] (IDF 0.85): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „On October 21, 2026, Anthropic shipped something different.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“ / dort „Claude Code is the agentic coding tool for your terminal and repositories.“
    - Ähnliche Passage (0.617): hier Abschnitt „Claude Apps“: „The app will be powered by a Claude AI model, which makes Claude Apps a very powerful way of building AI-first products (products that use AI to streamline daily routines), such as email inbox cleaners, task prioritizers, etc.“ / dort Abschnitt „Einleitung“: „It runs in the cloud, checks your apps every few hours, and messages you only when something needs your attention.“
    - Ähnliche Passage (0.610): hier Abschnitt „Claude Projects“: „This will make it easier for both you and Claude to complete tasks, as Claude will have access to the project’s contextual details (called project memory).“ / dort Abschnitt „How Duet differs from Claude chat, Cowork and Claude Code“: „It cannot see all of your Claude projects or files, and it cannot change your work in Claude.“
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.529 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: specific_concepts_plus_similarity (semantisch 0.596, IDF-Summe spezifischer Konzepte 2.57)
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „Imagine asking Claude to build a website and then having it check the design, test the website in a real browser, review the code for security problems, and help you prepare a GitHub pull request.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“ / dort „From smarter code reviews and live documentation to browser testing and security checks, these plugins give Claude Code a more capable development workflow.“
    - Konzept [[concepts/mcp|MCP]] (IDF 0.69): hier „MCP (Model Context Protocol) is a technology that powers connectors in Claude Code.“ / dort „MCP, or Model Context Protocol, is a way for AI applications to connect with external tools and services.“
    - Ähnliche Passage (0.603): hier Abschnitt „MCP 2.0 in Claude Code“: „MCP comes with methods that perform certain actions in the third-party tool, but Claude used to have very limited information on what each method did.“ / dort Abschnitt „Frequently Asked Questions > What is the difference between a Claude Code plugin and an MCP server?“: „An MCP server connects Claude to external tools or information sources.“
    - Ähnliche Passage (0.599): hier Abschnitt „Claude Apps“: „I wrote a dedicated article about Claude Apps with key things you need to consider when building and using Claude app.“ / dort Abschnitt „Einleitung“: „Instead of asking Claude to do everything with its default setup, you can give it tools designed for particular development tasks.“

### Explizite Links (LINKS_TO)

- keine

### Semantisch ähnliche Passagen (SEMANTICALLY_SIMILAR)

- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – Score 0.618 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.649): hier Abschnitt „Claude Projects“: „What’s quite interesting is that the Claude AI model plays a different role in Claude Projects: *Claude acts as a* *manager*.“ / dort Abschnitt „Let Claude decide when to use subagents“: „Claude has gotten better not only at managing its context but also at delegating work to subagents without being explicitly told to do so.“
    - Ähnliche Passage (0.626): hier Abschnitt „Claude Projects“: „And the nice thing is that most of the time you don’t need to interact with all the subagents; you can interact directly with the manager that handles the job.“ / dort Abschnitt „Let Claude decide when to use subagents“: „*Pro tip:* A good mental model for using subagents is to organize work around context and dependencies rather than traditional job titles.“
    - Ähnliche Passage (0.580): hier Abschnitt „Memory 2.0“: „In your chat with Claude, you can click ***Activity Panel***→ ***Instructions*** and see what instructions Claude has in the CLAUDE.md file.“ / dort Abschnitt „Regularly audit your existing instructions“: „First is the command that helps you identify instructions that might be limiting Claude’s performance.“
- [[articles/claude-duet-explained-how-technical-people-should-use-anthropics-new-personal-ai-agent-3bb369ee0271|Claude Duet Explained: How Technical People Should Use Anthropic’s New Personal AI Agent]] – Score 0.611 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.617): hier Abschnitt „Claude Apps“: „The app will be powered by a Claude AI model, which makes Claude Apps a very powerful way of building AI-first products (products that use AI to streamline daily routines), such as email inbox cleaners, task prioritizers, etc.“ / dort Abschnitt „Einleitung“: „It runs in the cloud, checks your apps every few hours, and messages you only when something needs your attention.“
    - Ähnliche Passage (0.610): hier Abschnitt „Claude Projects“: „This will make it easier for both you and Claude to complete tasks, as Claude will have access to the project’s contextual details (called project memory).“ / dort Abschnitt „How Duet differs from Claude chat, Cowork and Claude Code“: „It cannot see all of your Claude projects or files, and it cannot change your work in Claude.“
    - Ähnliche Passage (0.606): hier Abschnitt „Claude Apps“: „You can now turn pretty much any custom Claude Artifact that you built in a Claude chat into a desktop app.“ / dort Abschnitt „What is Claude Duet?“: „It is not a new mode inside the regular Claude chat.“
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.596 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.603): hier Abschnitt „MCP 2.0 in Claude Code“: „MCP comes with methods that perform certain actions in the third-party tool, but Claude used to have very limited information on what each method did.“ / dort Abschnitt „Frequently Asked Questions > What is the difference between a Claude Code plugin and an MCP server?“: „An MCP server connects Claude to external tools or information sources.“
    - Ähnliche Passage (0.599): hier Abschnitt „Claude Apps“: „I wrote a dedicated article about Claude Apps with key things you need to consider when building and using Claude app.“ / dort Abschnitt „Einleitung“: „Instead of asking Claude to do everything with its default setup, you can give it tools designed for particular development tasks.“
    - Ähnliche Passage (0.586): hier Abschnitt „Claude Apps“: „Third, Claude Apps you create can be shared with other people.“ / dort Abschnitt „Einleitung“: „That's where Claude Code plugins become interesting.“
- [[articles/12-wild-mcp-projects-that-show-where-ai-agents-are-heading-next-3d9418be7c2f|12 Wild MCP Projects That Show Where AI Agents Are Heading Next]] – Score 0.578 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.583): hier Abschnitt „MCP 2.0 in Claude Code“: „MCP (Model Context Protocol) is a technology that powers connectors in Claude Code.“ / dort Abschnitt „Where MCP Is Heading Next“: „The Model Context Protocol is evolving far beyond simple API integrations.“
    - Ähnliche Passage (0.575): hier Abschnitt „MCP 2.0 in Claude Code“: „Every time we connect to a third-party tool, like Figma or GitHub, in most cases, the connector that is used will use MCP.“ / dort Abschnitt „Einleitung“: „Beyond SQL and GitHub connectors, developers are wiring MCP to mobile simulators, FFmpeg timelines, local audio models, and AST graphs.“
    - Ähnliche Passage (0.574): hier Abschnitt „MCP 2.0 in Claude Code“: „*Model Context Protocol (MCP) just got a major upgrade, more than two years after its original release.“ / dort Abschnitt „Where MCP Is Heading Next“: „The Model Context Protocol is evolving far beyond simple API integrations.“
- [[articles/10-mcp-servers-that-make-me-wonder-what-else-ai-can-do-b7d4b1d3dfcb|10 MCP Servers That Make Me Wonder What Else AI Can Do]] – Score 0.566 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.576): hier Abschnitt „MCP 2.0 in Claude Code“: „MCP 2.0 also allows you to manually trigger a skill that comes with an MCP server.“ / dort Abschnitt „Einleitung“: „I’ve spent quite a bit of time looking through MCP servers, and one thing I’ve noticed is that most of them do roughly what you’d expect: connect an AI assistant to an API, retrieve some information, or help it work with another application.“
    - Ähnliche Passage (0.564): hier Abschnitt „MCP 2.0 in Claude Code“: „MCP (Model Context Protocol) is a technology that powers connectors in Claude Code.“ / dort Abschnitt „Final Thoughts“: „The interesting part is seeing people connect AI to systems that weren’t originally designed to be controlled through a conversation, and honestly, after finding projects like these, I’m starting to wonder what other things we’ll eventually be able to connect to MCP.“
    - Ähnliche Passage (0.559): hier Abschnitt „MCP 2.0 in Claude Code“: „MCP 2.0 also allows you to manually trigger a skill that comes with an MCP server.“ / dort Abschnitt „Final Thoughts“: „The interesting part is seeing people connect AI to systems that weren’t originally designed to be controlled through a conversation, and honestly, after finding projects like these, I’m starting to wonder what other things we’ll eventually be able to connect to MCP.“

### Gemeinsame spezifische Konzepte (SHARES_CONCEPT)

- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – Score 0.242 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude-md|CLAUDE.md]] (IDF 1.95): hier „To understand how Claude Memory works, we need to focus on two key parts of the contextual memory: CLAUDE.md and MEMORY.md“ / dort „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „Claude takes on the task for you, breaks it down into sub tasks and then handles them to subagents, assigning subagents to the individual subtasks in Threads.“ / dort „In this article, I want to discuss 8 practical rules that will help you write better instructions in your task prompts, CLAUDE.md files, Skills, and Subagents.“
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“
    - Konzept [[concepts/anthropic|Anthropic]] (IDF 0.85): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „Anthropic recently published an article covering common anti-patterns that negatively affect the performance of the latest Claude AI models.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“ / dort „Imagine that you’ve been using Claude Code for a year.“
    - Ignorierte generische Konzepte: AI
- [[articles/claude-duet-explained-how-technical-people-should-use-anthropics-new-personal-ai-agent-3bb369ee0271|Claude Duet Explained: How Technical People Should Use Anthropic’s New Personal AI Agent]] – Score 0.127 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „It is the first Claude product built to run unattended, on a schedule, against your real inbox and tools.“
    - Konzept [[concepts/anthropic|Anthropic]] (IDF 0.85): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „On October 21, 2026, Anthropic shipped something different.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“ / dort „Claude Code is the agentic coding tool for your terminal and repositories.“
    - Ignorierte generische Konzepte: AI
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.088 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude|Claude]] (IDF 1.03): hier „Anthropic keeps shipping new Claude features like crazy, and over the last few weeks, they have released 5 great new features.“ / dort „Imagine asking Claude to build a website and then having it check the design, test the website in a real browser, review the code for security problems, and help you prepare a GitHub pull request.“
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“ / dort „From smarter code reviews and live documentation to browser testing and security checks, these plugins give Claude Code a more capable development workflow.“
    - Konzept [[concepts/mcp|MCP]] (IDF 0.69): hier „MCP (Model Context Protocol) is a technology that powers connectors in Claude Code.“ / dort „MCP, or Model Context Protocol, is a way for AI applications to connect with external tools and services.“
    - Ignorierte generische Konzepte: AI
- [[articles/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929|Forget MCP. Freehand Harness Microsoft 10x Better]] – Score 0.073 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/claude-code|Claude Code]] (IDF 0.85): hier „Memory 2.0 is not a revamp of the contextual memory in Claude Code, but rather a very nice UI change in Claude Code for Desktop that makes it much easier to understand what Claude has in its context right now.“ / dort „For those who know that **98.4% of Claude Code consists of infrastructure surrounding the model**, Microsoft’s approach appears to be moving in the opposite direction.“
    - Konzept [[concepts/mcp|MCP]] (IDF 0.69): hier „MCP (Model Context Protocol) is a technology that powers connectors in Claude Code.“ / dort „Forget MCP.“
    - Ignorierte generische Konzepte: AI
- [[articles/local-llm-batching-as-a-way-past-the-gpu-limits-de4481a1674d|Local LLM Batching as a Way Past the GPU Limits]] – Score 0.030 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/subagents|Subagents]] (IDF 1.25): hier „Claude takes on the task for you, breaks it down into sub tasks and then handles them to subagents, assigning subagents to the individual subtasks in Threads.“ / dort „Subagents as an effective way to perform more work per time span“
