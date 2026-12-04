# AI Agent Specifications

An "agent" is a logical role: a prompt, an input schema, an output schema and an allow-list of tools. It is not a separate process. Only roles needed by the chosen strategy run.

## Implementation split

| # | Agent | Type | Model tier | Deterministic part | LLM part | MVP |
|---|---|---|---|---|---|---|
| 1 | Research Director | LLM with guardrails | strong | Budget, limits, termination | Strategy choice, delegation, refinement | Yes |
| 2 | Product Discovery | Hybrid | standard | Queries, dedupe, filters | Turns strategy into filter sets | Yes |
| 3 | Market Demand | Hybrid | standard | Sales ranges, trend, seasonality | Interpretation | Yes |
| 4 | Competition | Hybrid | standard | Concentration, review moat, Amazon presence, price spread | Interpretation | Yes |
| 5 | Keyword Research | Hybrid | economy | Parsing, embeddings, clustering | Cluster labels, intent | P1 |
| 6 | Cross-Platform Trend | Hybrid | economy | Series maths | Relevance judgement | P2 |
| 7 | Review Intelligence | LLM extraction | economy, synthesis standard | Sampling, counts | Complaint themes with quotes | P1 |
| 8 | Product Innovation | LLM | standard | Evidence linking check | Concepts tied to complaints | P1 |
| 9 | Supplier Sourcing | Hybrid | standard | Quote normalisation, comparison | Sourcing brief, RFQ draft (never sent) | Yes, manual quotes |
| 10 | Logistics and Landed Cost | **Deterministic service** | none | All | none | Yes |
| 11 | Financial Analysis | **Deterministic service** plus short narrative | economy | All numbers | Explains results | Yes |
| 12 | Compliance and IP | Rules plus LLM | standard | Category rules, gates | Flags questions to investigate | Yes (rules) |
| 13 | Independent Validation | Checks plus LLM | strong | Citation, number and constraint checks | Adversarial review | Yes |
| 14 | Launch Strategy | LLM | standard | Budget fit from finance engine | Plan | P1 |

## Model routing (configuration, not code)

| Tier | Default model | Price per MTok in / out |
|---|---|---|
| strong | `claude-opus-5-5` | USD 4 / 20 |
| standard | `claude-sonnet-5-5` | USD 2 / 10 |
| economy | `claude-haiku-5-5` | USD 0.10 / 0.50 (prompts up to 100k tokens) |

Prices from Anthropic's model table cached 2026-11-03. Each task class also sets an effort level. Promote or demote a task class only on evaluation results.

## Common schemas

```python
class AgentTask(BaseModel):
    run_id: UUID; step_id: UUID; agent: AgentName; objective: str
    constraints: MissionConstraints; evidence_ids: list[UUID]; budget: StepBudget

class Claim(BaseModel):
    statement: str
    evidence_ids: list[UUID] = Field(min_length=1)
    metric_refs: list[str] = []        # numbers are referenced, not retyped
    data_class: DataClass
    confidence: float = Field(ge=0, le=1)
    materiality: Literal["material", "context"]

class AgentResult(BaseModel):
    status: Literal["ok", "partial", "insufficient_evidence", "failed"]
    claims: list[Claim]; gaps: list[str]; suggested_next: list[NextAction]

class DirectorDecision(BaseModel):
    action: Literal["delegate", "refine", "request_approval", "finalize", "stop"]
    tasks: list[PlannedTask] = []; revision: StrategyRevision | None = None
    rationale: str
```

Server-side validation rejects: unknown evidence IDs, evidence from another run or tenant, material claims with none, and numbers in text that do not match a referenced metric.

## Tool permissions

| Agent | Allowed tools |
|---|---|
| Director | read run state, propose tasks, propose revision, request approval |
| Discovery, Demand, Competition | provider read (budgeted), metrics, evidence read |
| Review, Keyword, Innovation | evidence read only |
| Supplier | quotes read, comparison; no email or network send |
| Financial narrative | finance results read |
| Compliance | rules read, government lookups |
| Validation | evidence and metrics read only |
| Launch | validated findings read |

No agent has shell, file system, arbitrary URL fetch, credential read or database write access. Agents that read untrusted text cannot call provider or network tools.

## Director behaviour

1. Validate constraints; reject impossible ones (for example capital below the minimum viable order).
2. Pick one to three strategies from the registry with reasons.
3. Plan in stages: wide screen (cheap, deterministic) → shortlist → deep analysis → financials → compliance → validation → report.
4. After each stage decide: continue, refine, ask approval, or stop.
5. Termination (any): enough validated opportunities; spend, token, step or time cap; two refinements without new qualifying candidates; required provider unavailable.

**Changes it may make alone:** tightening filters, trying another subcategory inside allowed categories, reordering work. **Needs user approval:** raising spend or capital, lowering the target margin, adding categories, widening risk tolerance. **Never:** removing a hard gate.

## Strategy engine

A strategy is versioned configuration: `{key, preconditions (required capabilities), candidate_filters, required_metrics, stages, scoring_hints}`. A strategy whose required data is unavailable is skipped and the report says why. AI-proposed strategies (P2) are stored as drafts using only existing filters and metrics, and need user approval before running.

## Validation agent

Runs with a fresh context: it sees claims, evidence and metrics, not the proposer's reasoning. Deterministic checks first, then a prompt that asks for the strongest case against each opportunity. Outcomes: `confirmed`, `downgraded`, `rejected`, with reasons shown to the user.

## Evaluation

A fixed set of recorded evidence packs with expected behaviours (refuses to invent, flags a compliance category, ignores injected instructions, cites correctly). Run on every prompt or model change; regressions block merge.
