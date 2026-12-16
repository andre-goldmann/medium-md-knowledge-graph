---
title: 15 AI Agents Every Software Engineer Should Build in 2027
author: Mayank Jain
published: 4 days ago
published_raw: 4 days ago
original_url: https://medium.com/@mayank2000jain/15-ai-agents-every-software-engineer-should-build-in-2027-ef8a9aa33c5d
reading_time: 18 min read
medium_post_id: ef8a9aa33c5d
source: So What Actually Is the Best Coding Harness? | Caspar - AI Engineer in Inside AI (Fri, 11 Dec 2026 05:10:00 +0000 (UTC))
source_file: articles/15-ai-agents-every-software-engineer-should-build-in-2027-ef8a9aa33c5d.md
content_sha256: 17c8116a898aee3a571d93e6d6e8fe94a09b53976d6272d9d630e0a4cf150032
type: article
concepts:
- LLM
- Python
- API
- Embeddings
- Tool Calling
- PostgreSQL
- AI
- Human Approval
- AI Agents
- Coding Agent
- Sandbox
- Multi-Agent System
- Pydantic
- Redis
- Agent Evaluation
- Code Review
- LangGraph
- Ollama
- RAG
- SQLite
- Vector Database
- Agent Memory
- Apache Kafka
- Docker
- Error Handling
- GitHub
- Hallucination
- LangChain
- Linux
- MongoDB
- Open Source
- OpenAI
- Playwright
- Workflow Automation
tags:
- medium-article
processing_version: vault-corrected-v1
---
# 15 AI Agents Every Software Engineer Should Build in 2027


## Stop building chatbot demos. Build agents that can search, reason, write code, operate systems, and solve real engineering problems.

![Titelbild](https://miro.medium.com/v2/resize:fit:1400/1*OJ2m87h2NvLUY0G8YFDvTQ.png)

Most developers have experimented with an LLM by now.

You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.

That’s a good starting point.

But there’s a significant difference between building an application that sends messages to an LLM and building an AI agent that can complete a task.

An ordinary LLM application typically follows a predictable flow:

```yaml
User Input
    |
    v
LLM API
    |
    v
Generated Response
    |
    v
  User
```

An agent has a different responsibility.

It needs to understand a goal, decide what to do, interact with external tools, observe the result, and decide what to do next.

```yaml
             User Goal
                 |
                 v
           Agent Runtime
                 |
                 v
           Language Model
                 |
                 v
           Choose an Action
                 |
                 v
          Execute a Tool
                 |
                 v
          Observe Result
                 |
                 v
          Decide Next Step
                 |
           +-----+-----+
           |           |
        Continue     Complete
```

This introduces an entirely different set of engineering problems:

- How does an agent decide which tool to use?
- How does it remember information between steps?
- How do multiple agents coordinate?
- How do we prevent an agent from executing dangerous operations?
- How do we know whether its output is correct?
- How do we recover when a tool fails?

These are the kinds of problems worth learning to solve.

I put together 15 AI agent projects that cover these engineering challenges, from basic tool calling to production-grade agent infrastructure.

You don’t need to build all 15 at once. Each project teaches a different part of the agent architecture, and the later projects build on the earlier ones.

Let’s get into it.

## Level 1: Understand the fundamentals

## 1. The Tool-Calling Agent

**Difficulty:** Beginner
**Estimated build time:** 3–5 hours
**Stack:** Python, OpenAI-compatible API, Ollama

The first agent you should build is a tool-calling agent.

A language model can explain how to perform an operation, but it cannot automatically execute that operation on your machine.

For example, ask an ordinary chatbot:

“List all Python files in my project.”

It can explain how to use `os.walk()`.

An agent with a file-system tool can actually inspect the directory and return the results.

That’s the difference.

## Architecture

```sql
User Request
     |
     v
  LLM Model
     |
     v
Tool Selection
     |
     v
Python Tool Router
     |
     +------ list_files()
     |
     +------ read_file()
     |
     +------ search_code()
     |
     v
Tool Result
     |
     v
  LLM Model
     |
     v
Final Answer
```

## What to build

Start with three tools:

```cpp
import os
```

```
def list_files(directory):
    results = []
```

```
    for root, dirs, files in os.walk(directory):
        for filename in files:
            results.append(
                os.path.join(root, filename)
            )
```

```
    return results
```

```
def read_file(path):
    with open(path, "r", encoding="utf-8") as file:
        return file.read()
```

```
def search_code(directory, keyword):
    matches = []
```

```
    for root, dirs, files in os.walk(directory):
        for filename in files:
            if not filename.endswith(".py"):
                continue
```

```
            path = os.path.join(root, filename)
```

```
            with open(path, "r", encoding="utf-8") as file:
                content = file.read()
```

```
            if keyword in content:
                matches.append(path)
```

```
    return matches
```

The model receives descriptions of these tools and decides when to call them.

Your Python application executes the selected function and sends the result back to the model.

The important part is the agent loop:

```markdown
1. Receive user request.
2. Send request and tool definitions to model.
3. Check whether the model requested a tool.
4. Execute the requested tool.
5. Append the result to conversation history.
6. Ask the model to continue.
7. Stop when the model returns a final answer.
```

## The engineering challenge

Don’t let the model execute arbitrary Python code.

It should only be able to request explicitly registered tools. Validate their arguments, restrict their access, and handle execution errors.

## Take it further

Add `write_file()`, but require approval before modifying existing files.

Then introduce path restrictions and a maximum number of agent iterations.

**What you’ll learn:** Tool calling, function schemas, model orchestration, execution loops, and the distinction between an LLM and an agent.

**Want to build this yourself?**

If you’re new to AI agents, start with these two practical guides:

- [Build Your Own AI Agent From Scratch] — Learn how to build an agent step by step, connect tools, and understand its execution loop.
- [How to Run an LLM Locally] — Learn how to run an open-source LLM on your own machine and use it without relying on a hosted API.

## 2. The Research Agent

**Difficulty:** Beginner
**Estimated build time:** 5–7 hours
**Stack:** Python, search API, LLM

A chatbot can summarize information you provide.

A research agent should be able to find information, collect evidence, compare sources, and produce a structured report.

Imagine asking:

“Research the differences between PostgreSQL and MongoDB for a high-throughput transactional application.”

Instead of generating an answer from its existing knowledge, the agent should:

1. Identify the research questions.
2. Search for relevant sources.
3. Open useful results.
4. Extract relevant information.
5. Compare the evidence.
6. Produce a report with references.

## Architecture

```yaml
         Research Request
                 |
                 v
          Research Planner
                 |
                 v
           Search Agent
                 |
                 v
          Source Collector
                 |
                 v
          Evidence Extractor
                 |
                 v
           Report Writer
                 |
                 v
           Cited Research
```

## What to build

Start with two tools:

```python
def search_web(query):
    """
    Search the web and return relevant results.
    """
    pass
```

```
def extract_page(url):
    """
    Extract readable content from a webpage.
    """
    pass
```

The planner can generate a list of questions:

```json
{
  "questions": [
    "How does PostgreSQL handle transactions?",
    "How does MongoDB handle transactions?",
    "What are the indexing differences?",
    "What are the scaling trade-offs?"
  ]
}
```

Each question is researched separately.

The final report should link claims to the sources that support them.

## The engineering challenge

Search results are not necessarily trustworthy.

An agent can find outdated information, duplicate sources, or pages that make unsupported claims.

Store source metadata, preserve URLs, and distinguish verified evidence from model-generated interpretation.

**What you’ll learn:** Planning, retrieval, source extraction, evidence management, and grounded generation.

## 3. The Memory-Augmented Agent

**Difficulty:** Beginner to intermediate
**Estimated build time:** 5–8 hours
**Stack:** Python, SQLite, embeddings, vector database

Most basic agents are stateless.

They receive a request, execute a task, and forget everything when the interaction ends.

But useful assistants often need to remember previous decisions.

For example:

- A developer prefers Go for backend services.
- A project uses PostgreSQL.
- A previous implementation decision rejected Redis.
- A deployment workflow requires manual approval.

A memory-augmented agent can retrieve these facts when relevant.

## Architecture

```yaml
          User Interaction
                 |
                 v
           Memory Manager
                 |
          +------+------+
          |             |
          v             v
      Store Memory   Retrieve Memory
          |             |
          v             v
        Database     Relevant Context
          |             |
          +------+------+
                 |
                 v
            LLM Model
                 |
                 v
             Response
```

## What to build

Use two kinds of memory.

**Short-term memory:** Recent messages and current task state.

**Long-term memory:** Important facts stored beyond the current conversation.

A simple starting point is SQLite:

```sql
CREATE TABLE memories (
    id INTEGER PRIMARY KEY,
    content TEXT NOT NULL,
    category TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

Add embedding-based retrieval later.

When a new request arrives, retrieve relevant memories and include them in the model’s context.

## The engineering challenge

More memory does not automatically improve an agent.

Old, irrelevant, or contradictory information can make its responses worse.

Implement memory expiration, importance scoring, deduplication, and a way to correct outdated information.

**What you’ll learn:** Persistent state, embeddings, semantic retrieval, context management, and memory lifecycle design.

## Level 2: Connect agents to real systems

## 4. The RAG Knowledge Agent

**Difficulty:** Intermediate
**Estimated build time:** 1–2 days
**Stack:** Python, PostgreSQL/pgvector, embeddings, LLM

Build an agent that can answer questions using a collection of documents.

For example, upload:

- Engineering documentation.
- API specifications.
- Product manuals.
- Internal architecture decisions.
- Technical design documents.

Then ask:

“Why did we choose Kafka instead of RabbitMQ for this service?”

The agent should find the relevant documents, retrieve the supporting passages, and generate an answer based on them.

## Architecture

```yaml
Documents
    |
    v
Document Parser
    |
    v
Text Chunking
    |
    v
Embedding Model
    |
    v
Vector Database
    |
    v
User Question
    |
    v
Semantic Retrieval
    |
    v
Relevant Passages
    |
    v
   LLM
    |
    v
Grounded Answer
```

## What to build

The ingestion pipeline:

1. Parse documents.
2. Split text into manageable chunks.
3. Generate embeddings.
4. Store embeddings and metadata.

The retrieval pipeline:

1. Convert the user’s question into an embedding.
2. Search for similar document chunks.
3. Retrieve the most relevant passages.
4. Send those passages to the model.
5. Generate an answer with references.

Example prompt:

```makefile
prompt = f"""
Answer the question using only the context below.
```

```
If the context does not contain the answer,
say that you do not have enough information.
```

```
Context:
{retrieved_documents}
```

```
Question:
{question}
"""
```

## The engineering challenge

Retrieval quality is often the limiting factor.

If the relevant passage is never retrieved, a stronger language model cannot reliably reconstruct the missing evidence.

Experiment with chunk size, overlap, metadata filtering, hybrid search, and reranking.

**What you’ll learn:** Embeddings, vector databases, document processing, retrieval pipelines, and grounded generation.

## 5. The SQL Database Agent

**Difficulty:** Intermediate
**Estimated build time:** 1–2 days
**Stack:** Python, PostgreSQL, SQLAlchemy, LLM

This is one of the most practical agent projects for backend developers.

Build an agent that accepts natural-language questions and translates them into SQL.

Example:

“Show me the five customers who generated the most revenue last month.”

The agent should inspect the database schema, generate a query, execute it, and explain the result.

## Architecture

```sql
       Natural Language
              |
              v
        Schema Inspector
              |
              v
         SQL Generator
              |
              v
         SQL Validator
              |
              v
       Read-only Executor
              |
              v
          Query Result
              |
              v
        Result Explainer
```

## What to build

First, expose a schema inspection tool:

```python
def get_schema(connection, table_name):
    query = """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = :table_name
    """
```

```
    return connection.execute(
        query,
        {"table_name": table_name}
    ).fetchall()
```

Then let the model generate SQL based on the schema.

Before execution, validate the query.

For the first version:

- Allow only SELECT.
- Use a read-only database account.
- Enforce query timeouts.
- Limit the number of returned rows.
- Reject multiple statements.
- Restrict accessible schemas and tables.

## The engineering challenge

Never trust generated SQL simply because it looks correct.

A model can produce expensive joins, reference nonexistent columns, or generate destructive statements.

Database-level permissions must enforce the actual security boundary.

**What you’ll learn:** SQL generation, schema introspection, query validation, database security, and structured tool execution.

## 6. The Document Intelligence Agent

**Difficulty:** Intermediate
**Estimated build time:** 1–2 days
**Stack:** Python, PyMuPDF, Pydantic, OCR, LLM

Build an agent that reads documents and extracts structured information.

A useful example is an invoice-processing agent.

Give it a folder containing invoices and ask it to extract:

- Invoice number.
- Vendor name.
- Invoice date.
- Due date.
- Total amount.
- Tax amount.
- Line items.

## Architecture

```yaml
        PDF / Image
            |
            v
      Document Parser
            |
            v
        OCR Layer
            |
            v
       LLM Extraction
            |
            v
     Structured Output
            |
            v
       Schema Validator
            |
            v
       Database / CSV
```

## What to build

Define a strict output schema:

```javascript
from pydantic import BaseModel
from decimal import Decimal
from datetime import date
```

```
class Invoice(BaseModel):
    invoice_number: str
    vendor_name: str
    invoice_date: date
    total_amount: Decimal
    tax_amount: Decimal
```

The model extracts the fields.

Pydantic validates the returned structure.

If the model returns an invalid date or missing amount, the system should flag the document instead of silently accepting the result.

## The engineering challenge

Structured output does not guarantee factual accuracy.

A model might return valid JSON containing an incorrect invoice amount.

Add confidence checks, arithmetic validation, and human review for low-confidence or high-value documents.

**What you’ll learn:** OCR, schema validation, structured extraction, data pipelines, and human-in-the-loop processing.

## Level 3: Build agents that plan and coordinate

## 7. The Planning Agent

**Difficulty:** Intermediate
**Estimated build time:** 1–2 days
**Stack:** Python, Pydantic, LLM

A basic tool-calling agent reacts to a request and selects an action.

A planning agent first breaks a larger goal into smaller tasks.

Imagine asking:

“Build a REST API for managing library books.”

The agent might produce this plan:

```markdown
1. Inspect the existing project.
2. Identify the current framework.
3. Design the book data model.
4. Implement CRUD endpoints.
5. Add input validation.
6. Write unit tests.
7. Run the test suite.
8. Summarize the changes.
```

Each task can be executed and verified separately.

## Architecture

```yaml
          User Goal
              |
              v
          Planner
              |
              v
        Task Breakdown
              |
              v
        Task Scheduler
              |
              v
       Task Execution
              |
              v
       Result Validation
              |
              v
       Update Task State
              |
              v
       Next Task / Finish
```

## What to build

Represent tasks as structured objects:

```javascript
from pydantic import BaseModel
from typing import List
```

```
class Task(BaseModel):
    id: str
    description: str
    dependencies: List[str]
    status: str = "pending"
```

Store the plan in a database so it survives application restarts.

The scheduler should execute tasks only after their dependencies are complete.

## The engineering challenge

A plan generated by an LLM is not necessarily executable.

Tasks may have missing dependencies, incorrect assumptions, or circular relationships.

Validate the task graph before execution and allow the planner to revise it when new information appears.

**What you’ll learn:** Task decomposition, dependency graphs, scheduling, persistent state, and plan execution.

## 8. The Multi-Agent Research System

**Difficulty:** Intermediate to advanced
**Estimated build time:** 2–3 days
**Stack:** Python, LangGraph or custom orchestration, LLM APIs

What if different agents had different responsibilities?

For example, a research workflow could have:

- A researcher that collects information.
- An analyst that compares findings.
- A fact-checker that verifies important claims.
- A writer that prepares the final report.

This is a multi-agent system.

## Architecture

```sql
              User Request
                  |
                  v
             Coordinator
                  |
          +-------+-------+
          |       |       |
          v       v       v
      Research Analyst Fact
       Agent    Agent   Checker
          |       |       |
          +-------+-------+
                  |
                  v
             Report Writer
                  |
                  v
              Final Report
```

## What to build

Start with specialized functions:

```python
def research_agent(topic):
    return collect_sources(topic)
```

```
def analyst_agent(research):
    return analyze_findings(research)
```

```
def fact_checker_agent(analysis, sources):
    return verify_claims(analysis, sources)
```

```
def writer_agent(verified_analysis):
    return create_report(verified_analysis)
```

The coordinator manages the sequence and passes structured results between agents.

## The engineering challenge

Multiple agents do not automatically produce better results.

They can repeat the same work, disagree, generate contradictory information, or increase cost and latency.

Give each agent a clearly defined responsibility. Compare the system against a single-agent baseline on the same tasks.

If a single model with a good prompt performs just as well, you may not need multiple agents.

**What you’ll learn:** Agent specialization, orchestration, shared state, coordination, and workflow evaluation.

## 9. The Workflow Automation Agent

**Difficulty:** Advanced
**Estimated build time:** 3–5 days
**Stack:** Python, Redis, PostgreSQL, worker queue, LLM

Build an agent that executes a business workflow across multiple systems.

Example:

“When a new customer signs up, verify their information, create an account, send a welcome email, and notify the sales team.”

This isn’t simply a sequence of API calls.

The system must handle failures.

What happens if the account is created but the email provider is unavailable?

What happens if the worker crashes halfway through?

What happens if the same event is delivered twice?

## Architecture

```yaml
          Incoming Event
                 |
                 v
          Workflow Engine
                 |
                 v
           Task Scheduler
                 |
       +---------+---------+
       |         |         |
       v         v         v
   Verify     Create     Send
  Customer   Account    Email
       |         |         |
       +---------+---------+
                 |
                 v
          Persist State
                 |
                 v
          Retry / Resume
```

## What to build

Represent each workflow as a persistent state machine.

For example:

```yaml
PENDING
   |
   v
VERIFICATION_COMPLETE
   |
   v
ACCOUNT_CREATED
   |
   v
EMAIL_SENT
   |
   v
COMPLETED
```

Persist the state after every successful step.

Use idempotency keys to avoid duplicate operations.

For transient failures, implement bounded retries with exponential backoff.

## The engineering challenge

A long-running agent workflow cannot depend on an in-memory Python loop.

Workers can restart. APIs can fail. Messages can be delivered more than once.

The workflow engine must know where it stopped and how to resume safely.

**What you’ll learn:** Distributed workflows, queues, idempotency, state persistence, retries, and failure recovery.

## Level 4: Build software engineering agents

## 10. The AI Coding Agent

**Difficulty:** Advanced
**Estimated build time:** 4–7 days
**Stack:** Python, Ollama, Qwen3, Git, filesystem tools

This is the project I would recommend every backend engineer build at least once.

Instead of asking an LLM to generate a code snippet, give it access to a real repository.

The agent should be able to:

- Explore the project structure.
- Read source files.
- Search for functions and classes.
- Understand dependencies.
- Propose code changes.
- Create new files.
- Run tests.
- Explain the final diff.

## Architecture

```yaml
          Developer Request
                  |
                  v
             Agent Loop
                  |
                  v
             LLM Model
                  |
                  v
            Tool Selection
                  |
         +--------+--------+
         |        |        |
         v        v        v
       Read     Search    Write
       File      Code     File
         |        |        |
         +--------+--------+
                  |
                  v
            Project Files
                  |
                  v
             Git Diff
                  |
                  v
             Validation
                  |
                  v
           Human Approval
```

## What to build

Start with these tools:

```python
def list_files(directory):
    pass
```

```
def read_file(path):
    pass
```

```
def search_code(directory, query):
    pass
```

```
def write_file(path, content):
    pass
```

The agent should first inspect the repository before changing anything.

For modifications, prefer a diff-based workflow over unrestricted file replacement.

## The engineering challenge

A model that can write code is not necessarily a model that can safely modify an existing codebase.

It might choose the wrong file, misunderstand a function’s responsibility, or change unrelated behavior.

Build the surrounding harness:

- Restrict filesystem access.
- Separate read and write permissions.
- Require approval for sensitive operations.
- Validate generated changes.
- Run tests.
- Keep an auditable diff.

**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.

## 11. The Automated Code Review Agent

**Difficulty:** Advanced
**Estimated build time:** 3–5 days
**Stack:** Python, GitHub API, LLM, static analysis tools

Build an agent that reviews pull requests.

Rather than asking a model to read an entire repository, provide it with a specific Git diff and the context required to understand the change.

The agent should identify:

- Potential bugs.
- Missing error handling.
- Security vulnerabilities.
- Performance regressions.
- Missing tests.
- Violations of project conventions.

## Architecture

```yaml
            Pull Request
                |
                v
           Diff Parser
                |
                v
        Context Collector
                |
                v
         Static Analysis
                |
                v
          Review Agent
                |
                v
        Finding Validator
                |
                v
        Review Comments
```

## What to build

Use Git to retrieve the changed files:

```css
git diff main...feature-branch
```

Pass the diff and relevant source context to the model.

Ask it to produce structured findings:

```json
{
  "file": "auth.py",
  "line": 42,
  "severity": "high",
  "category": "security",
  "description": "User input is not validated.",
  "suggestion": "Validate the input before processing."
}
```

Before publishing comments, verify that the line references exist in the current diff.

## The engineering challenge

Code review agents can produce false positives.

A comment that sounds technically sophisticated but is incorrect wastes developer time.

Measure precision, severity accuracy, and the percentage of findings accepted by human reviewers.

**What you’ll learn:** Git integration, static analysis, code understanding, structured outputs, and evaluation.

## 12. The Autonomous Testing Agent

**Difficulty:** Advanced
**Estimated build time:** 4–7 days
**Stack:** Python, pytest, Playwright, LLM

Writing tests is one of the most repetitive parts of software development.

Build an agent that reads existing code, identifies test scenarios, generates tests, executes them, and investigates failures.

For example, give it a function:

```python
def calculate_discount(price, percentage):
    return price - (price * percentage / 100)
```

The agent should identify:

- Normal inputs.
- Zero discount.
- Full discount.
- Negative prices.
- Negative percentages.
- Percentages greater than 100.
- Invalid input types.

It should then generate appropriate tests.

## Architecture

```yaml
         Source Code
              |
              v
       Behavior Analyzer
              |
              v
        Test Generator
              |
              v
        Test Executor
              |
              v
       Failure Analyzer
              |
              v
       Revised Test Suite
              |
              v
        Human Review
```

## What to build

Start with a tool that runs tests:

```cpp
import subprocess
```

```
def run_tests(test_path):
    result = subprocess.run(
        ["pytest", test_path, "-q"],
        capture_output=True,
        text=True,
        timeout=60
    )
```

```
    return {
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr
    }
```

Run this inside a restricted environment. Generated tests and application code should not receive unrestricted access to the host machine.

The model should use test results to refine its proposed tests or investigate failures.

## The engineering challenge

A test suite can achieve high coverage while still being ineffective.

Generated tests may simply repeat the implementation’s assumptions.

Add mutation testing or manually designed edge cases to determine whether the tests catch meaningful defects.

**What you’ll learn:** Test generation, test execution, edge-case discovery, feedback loops, and software verification.

## Level 5: Build production-grade agent infrastructure

## 13. The Agent Evaluation Platform

**Difficulty:** Advanced
**Estimated build time:** 5–7 days
**Stack:** Python, PostgreSQL, Redis, observability tools

How do you know whether an agent is actually improving?

A model upgrade might increase task completion but also double the cost.

A new prompt might reduce hallucinations but increase latency.

A new tool might make the agent more capable while introducing additional failure modes.

Without evaluation, these changes are difficult to measure.

Build a platform that runs a collection of predefined tasks against different agent configurations.

## Architecture

```yaml
          Evaluation Dataset
                  |
                  v
           Experiment Runner
                  |
         +--------+--------+
         |                 |
         v                 v
      Agent A            Agent B
         |                 |
         v                 v
      Results            Results
         |                 |
         +--------+--------+
                  |
                  v
          Evaluation Engine
                  |
                  v
          Metrics Database
                  |
                  v
          Comparison Report
```

## What to measure

MetricMeaningTask successDid the agent satisfy the requirements?Tool accuracyDid it call the correct tool?LatencyHow long did the task take?Token usageHow many tokens were consumed?CostWhat did each task cost?Retry countHow often did it recover from failure?Intervention rateHow often did a human need to step in?

## What to build

Create a dataset of tasks with expected outcomes.

For a coding agent, examples might include:

- Find a specific function.
- Explain an authentication flow.
- Create a new utility.
- Modify an existing function.
- Reject an unauthorized file operation.

Run the same dataset against two configurations.

For example:

- Basic agent with direct tool calling.
- Agent with repository context, validation, and bounded retries.

Compare the results.

## The engineering challenge

LLM outputs are not always deterministic.

Run repeated trials, separate objective checks from model-based judgments, and track the model version, prompt version, and tool configuration for every experiment.

**What you’ll learn:** Evaluation datasets, benchmarking, observability, experiment design, and model comparison.

## 14. The Secure Agent Sandbox

**Difficulty:** Advanced
**Estimated build time:** 5–7 days
**Stack:** Python, Docker, Git worktrees, Linux permissions

An agent with filesystem and terminal access can do more than generate code.

It can modify files, install packages, run commands, and potentially access information it should never see.

This makes security a core part of agent engineering.

Build a sandbox that allows an agent to execute tasks without giving it unrestricted access to the developer’s machine.

## Architecture

```yaml
           Agent Request
                 |
                 v
          Permission Layer
                 |
                 v
          Sandbox Manager
                 |
                 v
          Isolated Workspace
                 |
        +--------+--------+
        |        |        |
        v        v        v
     Files    Terminal   Tests
        |        |        |
        +--------+--------+
                 |
                 v
          Execution Results
                 |
                 v
          Audit / Validation
```

## What to build

Start by creating a dedicated workspace for every task.

Then enforce:

- Filesystem boundaries.
- Restricted network access.
- CPU and memory limits.
- Execution timeouts.
- No production credentials.
- Controlled package installation.
- Explicit approval for sensitive actions.

A temporary Git worktree is a useful first step because the agent can work independently of the developer’s current branch.

For stronger isolation, use a container configured with only the required directories and capabilities.

## The engineering challenge

A container is not automatically a complete security solution.

Its safety depends on configuration, mounted volumes, privileges, network access, and the host environment.

The goal is to minimize the agent’s permissions and limit the consequences of unexpected behavior.

**What you’ll learn:** Sandboxing, least privilege, process isolation, filesystem security, and execution governance.

## 15. The Self-Correcting Agent

**Difficulty:** Advanced
**Estimated build time:** 5–7 days
**Stack:** Python, LangGraph or custom orchestration, PostgreSQL, testing tools

This is where several earlier projects come together.

A self-correcting agent doesn’t simply execute a plan and return whatever it generated.

It checks whether its work meets the requirements.

If validation fails, it uses the error information to attempt a correction.

Consider an agent asked to implement an API endpoint.

It might:

1. Inspect the existing application.
2. Identify the relevant service and route.
3. Generate an implementation.
4. Add tests.
5. Run the tests.
6. Inspect failures.
7. Propose corrections.
8. Run validation again.
9. Return a final report.

## Architecture

```yaml
             User Goal
                 |
                 v
              Planner
                 |
                 v
           Implementation
                 |
                 v
             Validator
                 |
            +----+----+
            |         |
          Pass       Fail
            |         |
            v         v
        Complete   Error Context
                      |
                      v
                 Agent Memory
                      |
                      v
                  Correction
                      |
                      v
                  Validator
```

## What to build

Start with a bounded execution loop:

```ini
MAX_ATTEMPTS = 3
```

```
for attempt in range(MAX_ATTEMPTS):
    result = execute_agent_task()
```

```
    validation = validate_result(result)
```

```
    if validation["success"]:
        print("Task completed successfully.")
        break
```

```
    if attempt == MAX_ATTEMPTS - 1:
        print("Maximum attempts reached.")
        break
```

```
    provide_feedback_to_agent(
        validation["errors"]
    )
```

The functions here represent separate components you need to implement.

In a real system, the agent should receive structured validation errors, not just a generic message saying something failed.

Each attempt should produce a trace that records what the agent did and why.

## The engineering challenge

A retry is not automatically a correction.

An agent can repeatedly make the same mistake, introduce new defects while fixing old ones, or modify unrelated code.

Use bounded retries, preserve previous diffs, validate after every change, and require human review before high-impact operations.

**What you’ll learn:** Agent loops, validation-driven execution, recovery strategies, persistent task state, and reliable orchestration.

## How these 15 projects fit together

These projects are not 15 unrelated demos.

They represent the components of a larger agent engineering skill set.

![](https://miro.medium.com/v2/resize:fit:1400/1*DoWC4zQA0SeTu4g32M70MA.png)

Notice something important.

The first few projects teach you how to give a model capabilities.

The later projects teach you how to make those capabilities dependable.

That’s the transition from experimenting with LLMs to engineering AI systems.

## What should you build first?

If you are new to AI agents, don’t jump straight into multi-agent systems.

Build the projects in an order that gives you reusable foundations.

My suggested roadmap:

![](https://miro.medium.com/v2/resize:fit:1400/1*DeUSCT9JiJxFEBSP3Ep2Bg.png)

Treat this as a learning roadmap, not a promise that every project can be completed in exactly one week. Your implementation depth and prior experience will affect the timeline.

## The technology stack I would learn

You don’t need ten frameworks to become an AI engineer.

Start with a small set of technologies and understand what each component does.

![](https://miro.medium.com/v2/resize:fit:1400/1*e_MSNU34oOjkinNcVD9gxA.png)

Learn the underlying concepts before adopting frameworks.

For example, build one tool-calling agent without LangChain. Understand how the model requests a tool, how your application executes it, and how the result returns to the model.

Then use an orchestration framework and compare what it simplifies.

The framework should make the engineering easier, not hide the architecture from you.

## Final thoughts

There is a difference between knowing how to use an LLM API and knowing how to engineer a system around one.

The first gets you a working demo.

The second teaches you about state management, tool execution, distributed workflows, retrieval, permissions, evaluation, observability, and failure recovery.

Those are software engineering problems.

And they are exactly why building AI agents can be such a valuable learning exercise for backend and platform engineers.

If I had to pick only three projects from this list, I would choose:

1. AI Coding Agent: Because it combines tools, context, filesystem access, and orchestration.
2. Agent Evaluation Platform: Because you need a way to measure whether your agent actually works.
3. Secure Agent Sandbox: Because giving an agent capabilities without controlling its execution environment is a dangerous design.

Build these three well, and you’ll understand far more about real-world agent engineering than you would from building ten chatbot interfaces.

**Don’t just learn how to prompt an AI model. Learn how to build the systems that let it do useful work.**

%% Ab hier: automatisch erzeugt von vault-corrected-v1 – nicht Teil des Originalartikels %%

## Konzepte (MENTIONS)

Nur Fließtext gezählt: ohne Metadatenblock, Code, Bilder, Link-Karten, Autoren- und Werbeblöcke. „zentral“ = mindestens 2 Erwähnungen oder in einer Überschrift.

- [[concepts/llm|LLM]] – 20× (zentral) – „Most developers have experimented with an LLM by now.“
- [[concepts/python|Python]] – 20× (zentral) – „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“
- [[concepts/api|API]] – 12× (zentral, generisch) – „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“
- [[concepts/embeddings|Embeddings]] – 8× (zentral) – „**Stack:** Python, SQLite, embeddings, vector database“
- [[concepts/tool-calling|Tool Calling]] – 8× (zentral) – „I put together 15 AI agent projects that cover these engineering challenges, from basic tool calling to production-grade agent infrastructure.“
- [[concepts/postgresql|PostgreSQL]] – 7× (zentral) – „“Research the differences between PostgreSQL and MongoDB for a high-throughput transactional application.”“
- [[concepts/ai|AI]] – 6× (zentral, generisch) – „But there’s a significant difference between building an application that sends messages to an LLM and building an AI agent that can complete a task.“
- [[concepts/human-approval|Human Approval]] – 5× (zentral) – „Add `write_file()`, but require approval before modifying existing files.“
- [[concepts/ai-agents|AI Agents]] – 4× (zentral) – „If you’re new to AI agents, start with these two practical guides:“
- [[concepts/coding-agent|Coding Agent]] – 4× (zentral) – „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“
- [[concepts/sandbox|Sandbox]] – 4× (zentral) – „Build a sandbox that allows an agent to execute tasks without giving it unrestricted access to the developer’s machine.“
- [[concepts/multi-agent-system|Multi-Agent System]] – 3× (zentral) – „This is a multi-agent system.“
- [[concepts/pydantic|Pydantic]] – 3× (zentral) – „**Stack:** Python, PyMuPDF, Pydantic, OCR, LLM“
- [[concepts/redis|Redis]] – 3× (zentral) – „A previous implementation decision rejected Redis.“
- [[concepts/agent-evaluation|Agent Evaluation]] – 2× (zentral) – „Agent Evaluation Platform: Because you need a way to measure whether your agent actually works.“
- [[concepts/code-review|Code Review]] – 2× (zentral) – „Code review agents can produce false positives.“
- [[concepts/langgraph|LangGraph]] – 2× (zentral) – „**Stack:** Python, LangGraph or custom orchestration, LLM APIs“
- [[concepts/ollama|Ollama]] – 2× (zentral) – „**Stack:** Python, OpenAI-compatible API, Ollama“
- [[concepts/rag|RAG]] – 2× (zentral) – „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“
- [[concepts/sqlite|SQLite]] – 2× (zentral) – „**Stack:** Python, SQLite, embeddings, vector database“
- [[concepts/vector-database|Vector Database]] – 2× (zentral) – „**Stack:** Python, SQLite, embeddings, vector database“
- [[concepts/agent-memory|Agent Memory]] – 1× (beiläufig) – „**Long-term memory:** Important facts stored beyond the current conversation.“
- [[concepts/apache-kafka|Apache Kafka]] – 1× (beiläufig) – „“Why did we choose Kafka instead of RabbitMQ for this service?”“
- [[concepts/docker|Docker]] – 1× (beiläufig) – „**Stack:** Python, Docker, Git worktrees, Linux permissions“
- [[concepts/error-handling|Error Handling]] – 1× (beiläufig) – „Missing error handling.“
- [[concepts/github|GitHub]] – 1× (beiläufig) – „**Stack:** Python, GitHub API, LLM, static analysis tools“
- [[concepts/hallucination|Hallucination]] – 1× (beiläufig) – „A new prompt might reduce hallucinations but increase latency.“
- [[concepts/langchain|LangChain]] – 1× (beiläufig) – „For example, build one tool-calling agent without LangChain.“
- [[concepts/linux|Linux]] – 1× (beiläufig) – „**Stack:** Python, Docker, Git worktrees, Linux permissions“
- [[concepts/mongodb|MongoDB]] – 1× (beiläufig) – „“Research the differences between PostgreSQL and MongoDB for a high-throughput transactional application.”“
- [[concepts/open-source|Open Source]] – 1× (beiläufig) – „[How to Run an LLM Locally] — Learn how to run an open-source LLM on your own machine and use it without relying on a hosted API.“
- [[concepts/openai|OpenAI]] – 1× (beiläufig) – „**Stack:** Python, OpenAI-compatible API, Ollama“
- [[concepts/playwright|Playwright]] – 1× (beiläufig) – „**Stack:** Python, pytest, Playwright, LLM“
- [[concepts/workflow-automation|Workflow Automation]] – 1× (zentral) – „The Workflow Automation Agent“

## Verwandte Artikel

### Thematisch verwandt (RELATED_TO)

- [[articles/top-20-open-source-ai-projects-to-look-in-2027-ff9f1ef3fc09|Top 20 Open-Source AI Projects to look in 2027]] – Score 0.691 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: specific_concepts_plus_similarity (semantisch 0.581, IDF-Summe spezifischer Konzepte 5.14)
    - Konzept [[concepts/rag|RAG]] (IDF 1.95): hier „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“ / dort „What it is: An open-source LLM application development platform that unifies workflow design, RAG management, and agent orchestration.“
    - Konzept [[concepts/workflow-automation|Workflow Automation]] (IDF 1.95): hier „The Workflow Automation Agent“ / dort „Here is a curated breakdown of the most-starred GitHub repositories shaping agentic execution, workflow orchestration, context engineering, and multimodal pipelines.“
    - Konzept [[concepts/llm|LLM]] (IDF 1.25): hier „Most developers have experimented with an LLM by now.“ / dort „Workflow Orchestration: Platforms that combine visual canvas builders, code extensibility, and LLMs to automate end-to-end business logic.“
    - Ähnliche Passage (0.588): hier Abschnitt „Stop building chatbot demos. Build agents that can search, reason, write code, operate systems, and solve real engineering problems.“: „But there’s a significant difference between building an application that sends messages to an LLM and building an AI agent that can complete a task.“ / dort Abschnitt „Einleitung“: „The focus is squarely on **practical application layers**: agentic execution, workflow orchestration, high-reliability context retrieval, and modular multimodal generation.“
    - Ähnliche Passage (0.578): hier Abschnitt „Final thoughts“: „Agent Evaluation Platform: Because you need a way to measure whether your agent actually works.“ / dort Abschnitt „The Four Core Pillars of Open-Source AI“: „Agentic Execution: Tools that allow autonomous agents to operate persistently across messaging gateways, operating systems, and developer terminals.“
- [[articles/i-replaced-my-paid-ai-coding-tools-with-free-ones-heres-what-actually-held-up-128f044a93a5|I Replaced My Paid AI Coding Tools With Free Ones. Here’s What Actually Held Up]] – Score 0.650 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: strong_semantic_similarity, specific_concepts_plus_similarity (semantisch 0.620, IDF-Summe spezifischer Konzepte 4.18)
    - Konzept [[concepts/ollama|Ollama]] (IDF 1.54): hier „**Stack:** Python, OpenAI-compatible API, Ollama“ / dort „Cline, pointed at a local model through Ollama.“
    - Konzept [[concepts/human-approval|Human Approval]] (IDF 1.25): hier „Add `write_file()`, but require approval before modifying existing files.“ / dort „That approval step sounds small until an agent is about to nuke a file and you get to say “no thanks.”“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“ / dort „And [Ollama](https://ollama.com/) isn’t a coding assistant at all — it’s the engine that runs the model the other tools talk to.“
    - Konzept [[concepts/python|Python]] (IDF 0.69): hier „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“ / dort „is genuinely impressive — dozens of languages with both repo-map and linter support, including Python, TypeScript, Go, Rust, Java, C, C++, Ruby, Kotlin, Swift, Scala, Dart and many more.“
    - Ähnliche Passage (0.644): hier Abschnitt „The engineering challenge“: „Code review agents can produce false positives.“ / dort Abschnitt „How to Not Get Burned by Free Coding Agents“: „Tests, linters, type checkers catch the confident-but-wrong stuff.“
    - Ähnliche Passage (0.618): hier Abschnitt „The Automated Code Review Agent“: „Rather than asking a model to read an entire repository, provide it with a specific Git diff and the context required to understand the change.“ / dort Abschnitt „How to Not Get Burned by Free Coding Agents“: „Make sure it actually read the repo.“
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.564 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: strong_semantic_similarity, specific_concepts_plus_similarity (semantisch 0.616, IDF-Summe spezifischer Konzepte 2.93)
    - Konzept [[concepts/code-review|Code Review]] (IDF 1.54): hier „Code review agents can produce false positives.“ / dort „From smarter code reviews and live documentation to browser testing and security checks, these plugins give Claude Code a more capable development workflow.“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“ / dort „Claude Code is already a powerful coding assistant.“
    - Konzept [[concepts/python|Python]] (IDF 0.69): hier „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“ / dort „**Best for:** Developers using Python, JavaScript, React, and other libraries.“
    - Ähnliche Passage (0.638): hier Abschnitt „The engineering challenge“: „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“ / dort Abschnitt „Code Review — Find Problems Before They Reach Production“: „**Best for:** Developers working with GitHub and collaborative projects.“
    - Ähnliche Passage (0.617): hier Abschnitt „The Automated Code Review Agent“: „Build an agent that reviews pull requests.“ / dort Abschnitt „Code Review — Find Problems Before They Reach Production“: „According to its marketplace description, it uses multiple specialized agents and confidence-based scoring for pull request reviews.“
- [[articles/12-wild-mcp-projects-that-show-where-ai-agents-are-heading-next-3d9418be7c2f|12 Wild MCP Projects That Show Where AI Agents Are Heading Next]] – Score 0.547 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: specific_concepts_plus_similarity (semantisch 0.581, IDF-Summe spezifischer Konzepte 2.98)
    - Konzept [[concepts/llm|LLM]] (IDF 1.25): hier „Most developers have experimented with an LLM by now.“ / dort „Developers are building specialized MCP servers that allow LLM agents to cross the digital-physical divide: running end-to-end mobile app testing on physical devices, analyzing local video timelines with FFmpeg, executing local AI music“
    - Konzept [[concepts/ai-agents|AI Agents]] (IDF 1.03): hier „If you’re new to AI agents, start with these two practical guides:“ / dort „That initial phase of MCP was about giving AI agents access to standard SaaS platforms.“
    - Konzept [[concepts/python|Python]] (IDF 0.69): hier „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“ / dort „`Scrapling` is an advanced Python-based web extraction engine designed specifically for automated agents.“
    - Ähnliche Passage (0.600): hier Abschnitt „Final thoughts“: „Build these three well, and you’ll understand far more about real-world agent engineering than you would from building ten chatbot interfaces.“ / dort Abschnitt „Where MCP Is Heading Next“: „Instead of treating your terminal AI as a glorified chat box, these 12 open-source projects prove that your local agent can manage your entire development lifecycle from local hardware testing to production security verification.“
    - Ähnliche Passage (0.583): hier Abschnitt „Stop building chatbot demos. Build agents that can search, reason, write code, operate systems, and solve real engineering problems.“: „But there’s a significant difference between building an application that sends messages to an LLM and building an AI agent that can complete a task.“ / dort Abschnitt „Where MCP Is Heading Next“: „By giving AI agents the ability to interface with local binary editors, mobile emulators, screen recorders, and structural AST tools, developers are building true **autonomous software engineering partners**.“
- [[articles/claude-duet-explained-how-technical-people-should-use-anthropics-new-personal-ai-agent-3bb369ee0271|Claude Duet Explained: How Technical People Should Use Anthropic’s New Personal AI Agent]] – Score 0.487 – Methode `rule_v1(semantic+idf_concepts+links)`
    - Regel: specific_concepts_plus_similarity (semantisch 0.502, IDF-Summe spezifischer Konzepte 2.79)
    - Konzept [[concepts/code-review|Code Review]] (IDF 1.54): hier „Code review agents can produce false positives.“ / dort „Treat every approval as a code review“
    - Konzept [[concepts/human-approval|Human Approval]] (IDF 1.25): hier „Add `write_file()`, but require approval before modifying existing files.“ / dort „Each one needs your approval and uses a single-use card.“
    - Ähnliche Passage (0.527): hier Abschnitt „The Memory-Augmented Agent“: „But useful assistants often need to remember previous decisions.“ / dort Abschnitt „Einleitung“: „For two years, every AI assistant has worked the same way: you open a chat, you ask, it answers, and it waits.“

### Explizite Links (LINKS_TO)

- keine

### Semantisch ähnliche Passagen (SEMANTICALLY_SIMILAR)

- [[articles/i-replaced-my-paid-ai-coding-tools-with-free-ones-heres-what-actually-held-up-128f044a93a5|I Replaced My Paid AI Coding Tools With Free Ones. Here’s What Actually Held Up]] – Score 0.620 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.644): hier Abschnitt „The engineering challenge“: „Code review agents can produce false positives.“ / dort Abschnitt „How to Not Get Burned by Free Coding Agents“: „Tests, linters, type checkers catch the confident-but-wrong stuff.“
    - Ähnliche Passage (0.618): hier Abschnitt „The Automated Code Review Agent“: „Rather than asking a model to read an entire repository, provide it with a specific Git diff and the context required to understand the change.“ / dort Abschnitt „How to Not Get Burned by Free Coding Agents“: „Make sure it actually read the repo.“
    - Ähnliche Passage (0.597): hier Abschnitt „The Tool-Calling Agent“: „The first agent you should build is a tool-calling agent.“ / dort Abschnitt „Ollama: The Quiet Hero of the Whole “Free” Story“: „It runs models locally and hands them to whatever agent you’re using.“
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.616 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.638): hier Abschnitt „The engineering challenge“: „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“ / dort Abschnitt „Code Review — Find Problems Before They Reach Production“: „**Best for:** Developers working with GitHub and collaborative projects.“
    - Ähnliche Passage (0.617): hier Abschnitt „The Automated Code Review Agent“: „Build an agent that reviews pull requests.“ / dort Abschnitt „Code Review — Find Problems Before They Reach Production“: „According to its marketplace description, it uses multiple specialized agents and confidence-based scoring for pull request reviews.“
    - Ähnliche Passage (0.592): hier Abschnitt „The Automated Code Review Agent“: „**Stack:** Python, GitHub API, LLM, static analysis tools“ / dort Abschnitt „GitHub — Connect Claude to Your Development Workflow“: „Interacting with GitHub’s API.“
- [[articles/12-wild-mcp-projects-that-show-where-ai-agents-are-heading-next-3d9418be7c2f|12 Wild MCP Projects That Show Where AI Agents Are Heading Next]] – Score 0.581 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.600): hier Abschnitt „Final thoughts“: „Build these three well, and you’ll understand far more about real-world agent engineering than you would from building ten chatbot interfaces.“ / dort Abschnitt „Where MCP Is Heading Next“: „Instead of treating your terminal AI as a glorified chat box, these 12 open-source projects prove that your local agent can manage your entire development lifecycle from local hardware testing to production security verification.“
    - Ähnliche Passage (0.583): hier Abschnitt „Stop building chatbot demos. Build agents that can search, reason, write code, operate systems, and solve real engineering problems.“: „But there’s a significant difference between building an application that sends messages to an LLM and building an AI agent that can complete a task.“ / dort Abschnitt „Where MCP Is Heading Next“: „By giving AI agents the ability to interface with local binary editors, mobile emulators, screen recorders, and structural AST tools, developers are building true **autonomous software engineering partners**.“
    - Ähnliche Passage (0.560): hier Abschnitt „What should you build first?“: „If you are new to AI agents, don’t jump straight into multi-agent systems.“ / dort Abschnitt „Einleitung“: „Here are **12 innovative open-source MCP projects** redefining what AI agents can actually do in 2026.“
- [[articles/top-20-open-source-ai-projects-to-look-in-2027-ff9f1ef3fc09|Top 20 Open-Source AI Projects to look in 2027]] – Score 0.581 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.588): hier Abschnitt „Stop building chatbot demos. Build agents that can search, reason, write code, operate systems, and solve real engineering problems.“: „But there’s a significant difference between building an application that sends messages to an LLM and building an AI agent that can complete a task.“ / dort Abschnitt „Einleitung“: „The focus is squarely on **practical application layers**: agentic execution, workflow orchestration, high-reliability context retrieval, and modular multimodal generation.“
    - Ähnliche Passage (0.578): hier Abschnitt „Final thoughts“: „Agent Evaluation Platform: Because you need a way to measure whether your agent actually works.“ / dort Abschnitt „The Four Core Pillars of Open-Source AI“: „Agentic Execution: Tools that allow autonomous agents to operate persistently across messaging gateways, operating systems, and developer terminals.“
    - Ähnliche Passage (0.575): hier Abschnitt „The AI Coding Agent“: „**Stack:** Python, Ollama, Qwen3, Git, filesystem tools“ / dort Abschnitt „Einleitung“: „Here is a curated breakdown of the most-starred GitHub repositories shaping agentic execution, workflow orchestration, context engineering, and multimodal pipelines.“
- [[articles/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929|Forget MCP. Freehand Harness Microsoft 10x Better]] – Score 0.575 – Methode `minilm_chunk_cosine_top3_mean`
    - Ähnliche Passage (0.590): hier Abschnitt „Stop building chatbot demos. Build agents that can search, reason, write code, operate systems, and solve real engineering problems.“: „But there’s a significant difference between building an application that sends messages to an LLM and building an AI agent that can complete a task.“ / dort Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“
    - Ähnliche Passage (0.579): hier Abschnitt „Final thoughts“: „**Don’t just learn how to prompt an AI model.“ / dort Abschnitt „The Future of Agentic AI Architecture“: „Until recently, much of the work surrounding AI agents involved compensating for the limitations of language models through carefully designed instructions and workflows.“
    - Ähnliche Passage (0.554): hier Abschnitt „The engineering challenge“: „**What you’ll learn:** Agent specialization, orchestration, shared state, coordination, and workflow evaluation.“ / dort Abschnitt „The Future of Agentic AI Architecture“: „The future of agentic AI may ultimately depend not on eliminating orchestration, but on designing systems that understand when to provide guidance, when to enforce boundaries and when to allow intelligence to operate independently.“

### Gemeinsame spezifische Konzepte (SHARES_CONCEPT)

- [[articles/top-20-open-source-ai-projects-to-look-in-2027-ff9f1ef3fc09|Top 20 Open-Source AI Projects to look in 2027]] – Score 0.083 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/rag|RAG]] (IDF 1.95): hier „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“ / dort „What it is: An open-source LLM application development platform that unifies workflow design, RAG management, and agent orchestration.“
    - Konzept [[concepts/workflow-automation|Workflow Automation]] (IDF 1.95): hier „The Workflow Automation Agent“ / dort „Here is a curated breakdown of the most-starred GitHub repositories shaping agentic execution, workflow orchestration, context engineering, and multimodal pipelines.“
    - Konzept [[concepts/llm|LLM]] (IDF 1.25): hier „Most developers have experimented with an LLM by now.“ / dort „Workflow Orchestration: Platforms that combine visual canvas builders, code extensibility, and LLMs to automate end-to-end business logic.“
    - Ignorierte generische Konzepte: AI
- [[articles/i-replaced-my-paid-ai-coding-tools-with-free-ones-heres-what-actually-held-up-128f044a93a5|I Replaced My Paid AI Coding Tools With Free Ones. Here’s What Actually Held Up]] – Score 0.073 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/ollama|Ollama]] (IDF 1.54): hier „**Stack:** Python, OpenAI-compatible API, Ollama“ / dort „Cline, pointed at a local model through Ollama.“
    - Konzept [[concepts/human-approval|Human Approval]] (IDF 1.25): hier „Add `write_file()`, but require approval before modifying existing files.“ / dort „That approval step sounds small until an agent is about to nuke a file and you get to say “no thanks.”“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“ / dort „And [Ollama](https://ollama.com/) isn’t a coding assistant at all — it’s the engine that runs the model the other tools talk to.“
    - Konzept [[concepts/python|Python]] (IDF 0.69): hier „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“ / dort „is genuinely impressive — dozens of languages with both repo-map and linter support, including Python, TypeScript, Go, Rust, Java, C, C++, Ruby, Kotlin, Swift, Scala, Dart and many more.“
    - Ignorierte generische Konzepte: AI, API
- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – Score 0.071 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/code-review|Code Review]] (IDF 1.54): hier „Code review agents can produce false positives.“ / dort „From smarter code reviews and live documentation to browser testing and security checks, these plugins give Claude Code a more capable development workflow.“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“ / dort „Claude Code is already a powerful coding assistant.“
    - Konzept [[concepts/python|Python]] (IDF 0.69): hier „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“ / dort „**Best for:** Developers using Python, JavaScript, React, and other libraries.“
    - Ignorierte generische Konzepte: AI, API
- [[articles/claude-duet-explained-how-technical-people-should-use-anthropics-new-personal-ai-agent-3bb369ee0271|Claude Duet Explained: How Technical People Should Use Anthropic’s New Personal AI Agent]] – Score 0.067 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/code-review|Code Review]] (IDF 1.54): hier „Code review agents can produce false positives.“ / dort „Treat every approval as a code review“
    - Konzept [[concepts/human-approval|Human Approval]] (IDF 1.25): hier „Add `write_file()`, but require approval before modifying existing files.“ / dort „Each one needs your approval and uses a single-use card.“
    - Ignorierte generische Konzepte: AI
- [[articles/12-wild-mcp-projects-that-show-where-ai-agents-are-heading-next-3d9418be7c2f|12 Wild MCP Projects That Show Where AI Agents Are Heading Next]] – Score 0.063 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/llm|LLM]] (IDF 1.25): hier „Most developers have experimented with an LLM by now.“ / dort „Developers are building specialized MCP servers that allow LLM agents to cross the digital-physical divide: running end-to-end mobile app testing on physical devices, analyzing local video timelines with FFmpeg, executing local AI music“
    - Konzept [[concepts/ai-agents|AI Agents]] (IDF 1.03): hier „If you’re new to AI agents, start with these two practical guides:“ / dort „That initial phase of MCP was about giving AI agents access to standard SaaS platforms.“
    - Konzept [[concepts/python|Python]] (IDF 0.69): hier „You have probably built a chatbot, connected an API, tried a RAG tutorial, or asked a model to generate some Python code.“ / dort „`Scrapling` is an advanced Python-based web extraction engine designed specifically for automated agents.“
    - Ignorierte generische Konzepte: AI, API
- [[articles/10-free-developer-tools-that-feel-like-paid-software-77f84d3b52ca|10 Free Developer Tools That Feel Like Paid Software]] – Score 0.052 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/human-approval|Human Approval]] (IDF 1.25): hier „Add `write_file()`, but require approval before modifying existing files.“ / dort „**Cline** turns your existing editor into an agentic workspace where every file diff, terminal command, and browser check happens right in front of you with explicit approval steps.“
    - Konzept [[concepts/postgresql|PostgreSQL]] (IDF 1.25): hier „“Research the differences between PostgreSQL and MongoDB for a high-throughput transactional application.”“ / dort „Managed hosting is effortless until you deploy five side projects, two staging environments, a Postgres database, and a background worker — and watch monthly bills multiply.“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“ / dort „Open-source coding agents, API clients, and self-hosted utilities that cut monthly SaaS bills down to zero.“
    - Ignorierte generische Konzepte: API
- [[articles/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929|Forget MCP. Freehand Harness Microsoft 10x Better]] – Score 0.051 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/sandbox|Sandbox]] (IDF 1.54): hier „Build a sandbox that allows an agent to execute tasks without giving it unrestricted access to the developer’s machine.“ / dort „As of December 2026, the publicly available version is still in alpha, with no sandbox or confirmation before execution.“
    - Ignorierte generische Konzepte: AI, API
- [[articles/local-llm-batching-as-a-way-past-the-gpu-limits-de4481a1674d|Local LLM Batching as a Way Past the GPU Limits]] – Score 0.036 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/embeddings|Embeddings]] (IDF 1.54): hier „**Stack:** Python, SQLite, embeddings, vector database“ / dort „Its two embedding tables are 14.4 GB on disk, but a token reads only its own row, so they barely count.“
    - Konzept [[concepts/coding-agent|Coding Agent]] (IDF 0.69): hier „**What you’ll learn:** Coding-agent architecture, tool calling, repository context, Git integration, code validation, and harness engineering.“ / dort „Ask a local coding agent to inspect four files at once and you quickly meet the quietest bottleneck in modern hardware.“
