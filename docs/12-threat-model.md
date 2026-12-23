# Security Threat Model

## Assets

Tenant research data; provider and model API keys; seller OAuth tokens (later); billing state; spend budgets; licensed data; audit trail.

## Trust boundaries

Browser ↔ API; API ↔ database; workers ↔ external providers and models; **external content → agent context**; billing webhooks → API.

## Threats and controls

| ID | Threat | Controls | Test |
|---|---|---|---|
| T1 | Cross-tenant access | Server-side membership check, PostgreSQL RLS, composite keys, 404 on foreign IDs, tenant-prefixed storage and cache keys. One table is outside RLS by design: `run_queue`, which a worker reads before it knows the workspace. It holds identifiers and times only; after claiming a run the worker sets the workspace and works under RLS, as the member who started the run and with their current role | Automated matrix over every endpoint; a test that every table with `org_id` has forced RLS except the listed one; a test that pins the queue's columns |
| T2 | Privilege escalation | Central policy function, deny by default | Role tests |
| T3 | Stolen provider keys | Built: encrypted at rest with the server key `HS_SECRET_KEY` (Fernet), write-only API, never in the audit log or an error. Amazon access tokens are held in memory only and usable only by the workspace that stored the credentials. Not built: a KMS-held key and rotation, which free local hosting does not offer | Tests read the stored bytes and every response |
| T4 | Keys reaching the client | Provider calls only server-side | Bundle scan |
| T5 | Prompt injection from listings, reviews, supplier text, imports | Delimit as data; schema-only output; extraction agents have no action or network tools; citations validated server-side; no URL following from content | Injection corpus in evals |
| T6 | Data exfiltration through model output | Render as text or sanitised markdown; no remote images or auto links from model output; CSP | XSS tests |
| T7 | Budget exhaustion or runaway loops | Built for missions: a step's share of the limits (steps, calls to data sources, rounds, working time) is reserved before it runs and settled after; a limit pauses the run; the step limit ends a planner that never finishes; one unfinished run per mission. Not built: caps per workspace, and spend caps, since nothing is charged for | Fault tests: pause at each limit, a planner loop, calls counted exactly |
| T8 | Forged or replayed billing webhooks | Signature and timestamp check, unique event ID, fetch authoritative state | Replay tests |
| T9 | Duplicate job side effects | Built: a unique key per step (run, kind, input); a lease on the run with a heartbeat; a worker that lost its lease has its result discarded; an optional `Idempotency-Key` on starting a mission | Tests: a worker that dies mid-step, a stale worker's late result, the same key twice |
| T10 | Malicious uploads | Built for CSV import: read as text in the browser, limits of about 3 MB, 5,000 rows and 80 columns enforced by the API, parsed as delimited text only, every value typed or refused, text cut to length and rendered as plain text. Nothing in a file is evaluated or followed, and the file itself is not stored. Built for the report file: a cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return is written with a leading apostrophe, so a spreadsheet shows it as text. Not built: parsing in a worker | Tests feed markup, SQL text, formulas, oversized and malformed files; a formula in a title is followed from import to the exported file; no fuzzing yet |
| T11 | SSRF | Built: connectors call fixed hosts only, follow no redirects, and place user text only in query parameters or one encoded path segment. No user-supplied URL is ever fetched. Not built: an egress allow-list | Tests assert the hosts called and that a title cannot change the path |
| T12 | Injection (SQL, command) | ORM and bound parameters; no shell calls with input | SAST |
| T13 | Session theft | Managed auth, short-lived tokens, secure cookies, MFA for owners and platform admins | Config review |
| T14 | Supply chain | Lockfiles, pinned actions, dependency and container scanning | CI |
| T15 | Licence breach through exports or API | Export policy per `license_policy`; no bulk raw data export; per-user rate limits | Policy tests |
| T16 | Unauthorised outreach or purchase | No tool exists for it; any future one requires per-action human approval and audit | Tool allow-list test |
| T17 | Platform admin abuse | Separate role, MFA, audited, no silent tenant impersonation | Audit review |
| T18 | Data loss | Point-in-time recovery, encrypted backups, quarterly restore drill | Drill record |
| T19 | Fee or tariff table tampering or staleness | Admin-only, versioned, source URL required, expiry warnings | Tests |

## Mission engine notes (milestone 3)

- A step's error is a fixed sentence chosen by the kind of failure. Exception text, a source's response body and stack traces go to the server log only.
- The event stream checks membership when it opens and closes after 10 minutes, so a removed member stops receiving events within that time.
- Events and constraint changes are insert-and-read only for the application role. Every decision on a question, and every start, cancel, resume, retry and delete, is in the audit log.
- The engine cannot change a constraint without an approved question. It has no tool for outreach, purchase or any other outside action (T16).
- A worker's lease name is a process number and a random suffix: no host or user name is stored.

## Opportunities and reports (milestone 4)

- Results, evidence, the report and the report file are readable by a viewer of the workspace and by nobody else: all five routes and both tables are in the isolation checks.
- Evidence cannot be updated by the application role. A step that is done again removes its own rows and writes new ones.
- A finding that cites evidence which does not exist is removed before it is stored as checked, and counted. Any future model output must pass the same check (T5).
- The report file's name is built by the server. The web proxy forwards `Content-Disposition` and passes the bytes through unchanged; it still refuses any path segment that contains a dot.
- Scores are labelled uncalibrated wherever they appear, and the report opens with what it is not: no supplier was asked, sales are estimates, and the rule check is words against a short list of rules.
- **Recalls in a mission.** The risk is a reader taking "none found" for a safety record. The words searched are shown, the result says they are a guess from the product's name, and a search that finds nothing is called that. What the source returns is third-party text: cut to length, shown as text, links kept only to the commission's own site.
- **Public interest in a mission.** The risk is a reader taking page views for demand, or an article about something else for the product. Views change no score and are called interest, not sales, wherever they appear. An article is read only when its title is exactly the words worked out from the name, never for one word, and the article is named and linked so a wrong one is visible. A title is third-party text from a public wiki: compared, stored and shown as text, and the link is built by the server on Wikipedia's own address.
- **Product rules.** The risk is a reader taking the check for a clearance. Every surface that shows it says a product that is not flagged is not cleared, and lists what the rule set has no rule for. A rule states only what the regulator's page said on the day it was read, and carries the page and the date; a page that could not be read has no rule.
- Product names and categories are untrusted text. They are compared with fixed word patterns built from the rule set's own words (escaped, no nesting or backtracking), on text already cut to length. The word that matched is a word of the rule set, never text from the product.
- A rule's link comes from the rule set in code, and the web app renders it only when it is a plain `https` address, with `rel="noreferrer noopener"`.
- The kinds a mission allows are validated against the rule set: only a rule that blocks can be named.

## Privacy and data rights

Collect minimal personal data. Organisation export (user-created data and reports, within provider licences) and deletion with a 30-day grace period; backups age out on the normal cycle. Do not store reviewer names or profile data from imports. Document subprocessors.

## SP-API readiness (before that integration)

Review the current Data Protection Policy; the August 2026 update adds, among others, a web application firewall, storage encryption on devices, credential encryption at rest, an incident contact, deletion within 30 days when required, and expanded scanning and penetration testing.

## Amazon automation rules

We do not automate access to Amazon websites. Any future browser extension needs a separate review against the Amazon Agent Policy (agents must identify themselves and stop on request).

## Release gate

No open critical or high findings; isolation matrix green; secrets scan clean; restore tested before first paying customer.
