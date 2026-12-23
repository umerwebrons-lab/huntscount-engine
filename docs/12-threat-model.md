# Security Threat Model

## Assets

Tenant research data; provider and model API keys; seller OAuth tokens (later); billing state; spend budgets; licensed data; audit trail.

## Trust boundaries

Browser ↔ API; API ↔ database; workers ↔ external providers and models; **external content → agent context**; billing webhooks → API.

## Threats and controls

| ID | Threat | Controls | Test |
|---|---|---|---|
| T1 | Cross-tenant access | Server-side membership check, PostgreSQL RLS, composite keys, 404 on foreign IDs, tenant-prefixed storage and cache keys | Automated matrix over every endpoint |
| T2 | Privilege escalation | Central policy function, deny by default | Role tests |
| T3 | Stolen provider keys | Built: encrypted at rest with the server key `HS_SECRET_KEY` (Fernet), write-only API, never in the audit log or an error. Amazon access tokens are held in memory only and usable only by the workspace that stored the credentials. Not built: a KMS-held key and rotation, which free local hosting does not offer | Tests read the stored bytes and every response |
| T4 | Keys reaching the client | Provider calls only server-side | Bundle scan |
| T5 | Prompt injection from listings, reviews, supplier text, imports | Delimit as data; schema-only output; extraction agents have no action or network tools; citations validated server-side; no URL following from content | Injection corpus in evals |
| T6 | Data exfiltration through model output | Render as text or sanitised markdown; no remote images or auto links from model output; CSP | XSS tests |
| T7 | Budget exhaustion or runaway loops | Reservation before spend, per-run and per-org caps, step and round limits, rate limits | Fault tests |
| T8 | Forged or replayed billing webhooks | Signature and timestamp check, unique event ID, fetch authoritative state | Replay tests |
| T9 | Duplicate job side effects | Idempotency keys, leases | Double-delivery tests |
| T10 | Malicious uploads | Built for CSV import: read as text in the browser, limits of about 3 MB, 5,000 rows and 80 columns enforced by the API, parsed as delimited text only, every value typed or refused, text cut to length and rendered as plain text. Nothing in a file is evaluated or followed, and the file itself is not stored. Not built: parsing in a worker; neutralising text that starts with `=`, `+`, `-` or `@` when an export to a spreadsheet is built (no export exists yet) | Tests feed markup, SQL text, formulas, oversized and malformed files; no fuzzing yet |
| T11 | SSRF | Built: connectors call fixed hosts only, follow no redirects, and place user text only in query parameters or one encoded path segment. No user-supplied URL is ever fetched. Not built: an egress allow-list | Tests assert the hosts called and that a title cannot change the path |
| T12 | Injection (SQL, command) | ORM and bound parameters; no shell calls with input | SAST |
| T13 | Session theft | Managed auth, short-lived tokens, secure cookies, MFA for owners and platform admins | Config review |
| T14 | Supply chain | Lockfiles, pinned actions, dependency and container scanning | CI |
| T15 | Licence breach through exports or API | Export policy per `license_policy`; no bulk raw data export; per-user rate limits | Policy tests |
| T16 | Unauthorised outreach or purchase | No tool exists for it; any future one requires per-action human approval and audit | Tool allow-list test |
| T17 | Platform admin abuse | Separate role, MFA, audited, no silent tenant impersonation | Audit review |
| T18 | Data loss | Point-in-time recovery, encrypted backups, quarterly restore drill | Drill record |
| T19 | Fee or tariff table tampering or staleness | Admin-only, versioned, source URL required, expiry warnings | Tests |

## Privacy and data rights

Collect minimal personal data. Organisation export (user-created data and reports, within provider licences) and deletion with a 30-day grace period; backups age out on the normal cycle. Do not store reviewer names or profile data from imports. Document subprocessors.

## SP-API readiness (before that integration)

Review the current Data Protection Policy; the August 2026 update adds, among others, a web application firewall, storage encryption on devices, credential encryption at rest, an incident contact, deletion within 30 days when required, and expanded scanning and penetration testing.

## Amazon automation rules

We do not automate access to Amazon websites. Any future browser extension needs a separate review against the Amazon Agent Policy (agents must identify themselves and stop on request).

## Release gate

No open critical or high findings; isolation matrix green; secrets scan clean; restore tested before first paying customer.
