# Product Requirements Document: Gmail Customer Support Agent

## 1. Overview

An automated agent that monitors a business Gmail inbox hourly, identifies genuine customer queries, drafts replies grounded exclusively in a small set of company knowledge documents, and leaves all drafts for human review inside Gmail. The agent never sends emails autonomously. State is managed entirely through Gmail labels; no external database is used.

## 2. Goals

- **Triage** incoming emails to distinguish customer queries from newsletters, receipts, internal chatter, and automated notifications.
- **Draft replies** using only the provided knowledge documents as source material.
- **Guarantee human review** by creating native Gmail drafts that appear inside the existing thread.
- **Prevent hallucination** by refusing to draft a reply when the answer is not found in the knowledge base; instead, flag the email for human handling.
- **Minimize cost** by using a lightweight LLM for triage and a stronger model only for drafting.
- **Operate without infrastructure** beyond a scheduled GitHub Actions workflow.

## 3. Non-Goals

- Real-time or sub-hourly processing.
- A custom dashboard, web app, or mobile interface.
- Autonomous sending of emails.
- Handling languages other than English in v1.
- Persistent state storage outside of Gmail (no database, no Redis, no local JSON files).
- Complex RAG chunking or vector search (documents are small enough for full-text context).

## 4. User Stories

- **As a support team member**, I want AI-generated drafts to appear as normal Gmail drafts inside the conversation thread so I can review, edit, and send them from the Gmail interface I already use.
- **As a team lead**, I want emails that the agent cannot answer to be labeled clearly so my team knows to handle them manually.
- **As an operations manager**, I want skipped emails (newsletters, receipts) to be labeled so I can audit the agent’s decisions without searching the inbox.
- **As a business owner**, I want the agent to run cheaply and simply, using free-tier LLMs and a GitHub Actions cron job, with no servers to maintain.

## 5. System Architecture

```
┌─────────────────┐
│  GitHub Actions │  (cron: hourly)
│  Ubuntu Runner  │
└────────┬────────┘
         │
    ┌────┴────┬──────────────┐
    ▼         ▼              ▼
┌───────┐ ┌──────────┐ ┌──────────┐
│ Gmail │ │ Google   │ │ Groq API │
│ API   │ │ Drive API│ │ (Free)   │
└───────┘ └──────────┘ └──────────┘
```

- **Orchestration**: Single Python script executed by GitHub Actions.
- **Authentication**: OAuth 2.0 refresh token (consumer Gmail) + Groq API key.
- **State**: Gmail labels (source of truth).
- **Knowledge**: Full-text documents fetched from a Drive folder and cached across runs.

## 6. Data Flow

1. **Trigger**: GitHub Actions workflow runs every hour.
2. **Fetch Knowledge**: Download PDF and Word files from the designated Google Drive folder. Use GitHub Actions cache keyed by file MD5 hashes to avoid redundant downloads and parsing.
3. **Query Gmail**: Search for threads matching `newer_than:24h -label:Agent-Processed`.
4. **Filter Threads**: For each thread returned:
   - Skip if the thread already contains any draft (human or otherwise) to avoid interfering with in-progress work.
   - Identify unread messages within the thread.
5. **Triage (per unread message)**: Send the email body and subject to the cheap LLM. Classify as `CUSTOMER_QUERY` or `SKIP`.
   - If `SKIP` → Apply `Agent-Skipped` and `Agent-Processed` labels to the thread.
   - If `CUSTOMER_QUERY` → Proceed to drafting.
6. **Drafting**: Send the full knowledge text + email context to the stronger LLM with strict instructions to use only the provided documents.
   - If the model returns `ANSWER_NOT_FOUND` → Apply `Needs-Human` and `Agent-Processed` labels. Do not create a draft.
   - If a draft is generated → Create a Gmail draft in the thread via `users.drafts.create`. Apply `Agent-Drafted` and `Agent-Processed` labels.
7. **Logging & Exit**: Log counts (processed, skipped, drafted, flagged, errors). Exit with non-zero status only on catastrophic failure (auth, config) so GitHub can alert the admin.

## 7. State Management (Labels)

Gmail labels are the sole source of truth. The agent applies labels idempotently; once a thread carries `Agent-Processed`, it will never be evaluated again.

| Label | Purpose | Applied When |
|-------|---------|--------------|
| `Agent-Processed` | Umbrella marker. Prevents re-processing on subsequent runs. | Every thread the agent evaluates, regardless of outcome. |
| `Agent-Skipped` | Identifies non-customer emails (newsletters, receipts, etc.). | Triage returns `SKIP`. Applied in addition to `Agent-Processed`. |
| `Agent-Drafted` | Identifies threads where a draft reply was successfully created. | Drafting succeeds. Applied in addition to `Agent-Processed`. |
| `Needs-Human` | Flags threads the agent cannot answer from knowledge docs. | Drafting returns `ANSWER_NOT_FOUND` or an unrecoverable error occurs. Applied in addition to `Agent-Processed`. |

**Search Query**: `newer_than:24h -label:Agent-Processed`

**Thread Draft Guard**: Before triage, the agent checks the thread for existing drafts via the Gmail API. If any draft exists, the thread is skipped entirely (no labels applied) to avoid colliding with human work.

## 8. Authentication & Authorization

### Gmail & Google Drive (Consumer Account)
- **Method**: OAuth 2.0 for installed applications (consumer `@gmail.com` account).
- **Refresh Token**: Stored as a GitHub Secret (`GOOGLE_REFRESH_TOKEN`). Obtained once via the OAuth flow and persisted.
- **Client Credentials**: `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` stored as GitHub Secrets.
- **Scopes**:
  - `https://www.googleapis.com/auth/gmail.modify` — read messages, create drafts, apply labels.
  - `https://www.googleapis.com/auth/drive.readonly` — read knowledge documents.
- **Token Refresh**: Handled automatically by the Google client library. If the refresh token is invalidated (password change, revoked consent), the workflow fails and GitHub notifies the repository admin.

### Groq
- **API Key**: Stored as GitHub Secret (`GROQ_API_KEY`).
- **Tier**: Free tier. Rate limits are acceptable for 10–20 emails/day.

## 9. Knowledge Retrieval

- **Source**: A single Google Drive folder ID (configured via environment variable `DRIVE_FOLDER_ID`).
- **Documents**: Fewer than 10 PDF and Word files. Total size small enough to fit into an LLM context window.
- **Strategy**: Full-text retrieval per run (no chunking, no vector DB).
- **Caching**: GitHub Actions `actions/cache` caches parsed text keyed by the MD5 hash of each file’s `modifiedTime` from Drive metadata. Cache TTL is 7 days. If documents change, the cache invalidates automatically.
- **Parsing**:
  - PDF: `pdfplumber` or `PyPDF2` → plain text.
  - Word: `python-docx` → plain text.
- **Failure Handling**: If a single document fails to parse, log the error and continue with the remaining documents. If *all* documents fail, fail open: treat all queries as `Needs-Human` for that run.

## 10. Triage Engine

- **Model**: Groq `llama-3.1-8b-instant` (cheap, fast, sufficient for binary classification).
- **Input**: Email subject + plain-text body of the individual unread message.
- **Output**: Strict JSON: `{"classification": "CUSTOMER_QUERY|SKIP", "reason": "..."}`.
- **Classification Rules**:
  - `SKIP`: Newsletters, marketing campaigns, automated receipts/invoices, system notifications, calendar invites, internal team emails, no-reply addresses with no actionable question.
  - `CUSTOMER_QUERY`: Any email asking a question, requesting support, seeking clarification, or requiring a response grounded in company knowledge.
- **Volume**: ~10–20 emails/day. Triage cost is negligible on Groq free tier.

## 11. Drafting Engine

- **Model**: Groq `llama-3.3-70b-versatile` (or equivalent capable model on the free tier).
- **Input**:
  - Full concatenated text of all knowledge documents.
  - Email thread context (subject + the specific unread message being addressed).
  - System instruction: "You are a support agent. Answer using ONLY the knowledge documents provided below. If the answer is not contained in the documents, respond with exactly the string `ANSWER_NOT_FOUND` and nothing else. Do not invent facts. Do not include any AI disclaimer or signature indicating you are an AI. Write in a respectful, professional tone."
- **Output**: A plain-text draft reply body.
- **Draft Creation**: The agent calls `users.drafts.create` with the `threadId` and an RFC 2822 compliant message that references the last message in the thread. The draft appears natively in Gmail as an unsent reply.
- **Tone**: Respectful and professional, even if the incoming email is angry or escalatory (per 6A).
- **No Disclaimer**: The draft blends in as a normal human-written reply (per 4B).

## 12. Hallucination Guard

1. **Prompt Constraint**: The drafting prompt explicitly forbids using outside knowledge and mandates the `ANSWER_NOT_FOUND` signal.
2. **Output Validation**: The agent inspects the LLM output. If it contains `ANSWER_NOT_FOUND` (case-insensitive, trimmed), the draft is discarded.
3. **Human Fallback**: When validation fails, the agent applies the `Needs-Human` label and does not create a Gmail draft.
4. **No Citation Enforcement (v1)**: Because documents are small and provided in full, the model is instructed to ground answers in the text. A post-hoc citation check is deferred to a future version if hallucination proves problematic.

## 13. Error Handling & Monitoring

| Scenario | Behavior |
|----------|----------|
| **Refresh token invalid** | Workflow fails immediately. GitHub Actions sends a failure notification to the repository admin. No emails are labeled. |
| **Groq API rate limit / timeout** | Retry with exponential backoff (3 attempts). If all fail, log error and skip the current thread without applying `Agent-Processed` so it retries next hour. |
| **Gmail API error (single thread)** | Log thread ID and error. Continue processing other threads. Do not apply `Agent-Processed` to the failed thread. |
| **Knowledge doc parse failure (partial)** | Log the bad file. Proceed with remaining documents. |
| **Knowledge doc parse failure (total)** | Log error. For all remaining queries in the run, apply `Needs-Human` + `Agent-Processed` and do not draft. |
| **Unexpected LLM output format** | Treat as `Needs-Human`. Apply label and do not draft. |

**Logging**: Use structured logging (JSON). Redact or truncate email body content in logs to protect customer privacy. Log only thread IDs, labels applied, and classification outcomes.

## 14. Deployment (GitHub Actions)

```yaml
# .github/workflows/agent.yml
name: Gmail Support Agent
on:
  schedule:
    - cron: '0 * * * *'  # Every hour
  workflow_dispatch:      # Manual trigger for testing

jobs:
  run-agent:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - uses: actions/cache@v4
        with:
          path: .knowledge_cache
          key: knowledge-${{ hashFiles('.knowledge_cache/meta.json') }}
          restore-keys: knowledge-
      - run: pip install -r requirements.txt
      - run: python agent.py
        env:
          GOOGLE_CLIENT_ID: ${{ secrets.GOOGLE_CLIENT_ID }}
          GOOGLE_CLIENT_SECRET: ${{ secrets.GOOGLE_CLIENT_SECRET }}
          GOOGLE_REFRESH_TOKEN: ${{ secrets.GOOGLE_REFRESH_TOKEN }}
          GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}
          DRIVE_FOLDER_ID: ${{ vars.DRIVE_FOLDER_ID }}
          TRIAGE_MODEL: llama-3.1-8b-instant
          DRAFT_MODEL: llama-3.3-70b-versatile
          GMAIL_QUERY_WINDOW_HOURS: 24
```

**Repository Secrets Required**:
- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REFRESH_TOKEN`
- `GROQ_API_KEY`

**Repository Variables Required**:
- `DRIVE_FOLDER_ID`

## 15. Security & Privacy

- All credentials reside in GitHub Secrets (encrypted at rest).
- The GitHub Actions runner is ephemeral; no persistent disk retains email content after the job finishes.
- Knowledge documents and email bodies are transmitted to Groq’s API for inference. This is acceptable for v1 but should be noted in internal privacy documentation.
- Logs must not contain full email bodies, customer names, or addresses. Log only thread IDs, message IDs, and outcome categories.
- OAuth refresh token should be generated with minimal scopes (no Gmail full delete scope, no Drive write scope).

## 16. Open Questions & Future Work

- **Attachments**: v1 ignores attachments. If customers frequently send screenshots or PDFs, a future version could extract text from attachments or flag them as `Needs-Human`.
- **Multi-turn agent threads**: If a customer replies to an AI-generated draft that was already sent by a human, the thread will be labeled `Agent-Processed` and skipped. A future version may need a `Reopened` label workflow.
- **Escalation detection**: v1 drafts respectful replies to angry emails. A future version may add a sentiment check that auto-flags hostile or legal-threat emails as `Needs-Human` regardless of knowledge coverage.
- **Knowledge growth**: If documents grow beyond context-window limits, migrate to a chunked RAG with citation verification in v2.
- **Token expiry monitoring**: Build a lightweight health-check job that runs daily to verify the refresh token is still valid and alerts via email/Slack if not.

## 17. Appendix: Gmail Search Grammar

The agent uses the following Gmail search to find candidate threads:

```
newer_than:24h -label:Agent-Processed
```

If the Gmail API does not support `newer_than` directly in the query parameter, the agent should compute the Unix timestamp for `now - 24 hours` and use the `q` parameter with `after:<timestamp>`.

## 18. Success Metrics

| Metric | Target |
|--------|--------|
| Triage accuracy | >90% of customer queries correctly identified (manual spot-check weekly) |
| Draft acceptance rate | >80% of drafted replies are sent by humans with minimal edits |
| Hallucination rate | <2% of sent replies contain fabricated information (audit monthly) |
| Coverage | <10% of customer queries flagged as `Needs-Human` due to missing knowledge |
| Uptime | GitHub Actions cron succeeds >95% of runs (monitor via GitHub’s built-in notifications) |

---

*Version: 1.0*  
*Status: Draft — awaiting engineering review*  
*Date: 2026-06-14*
