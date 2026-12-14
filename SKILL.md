# Skill: Gmail Customer Support Agent

**Name:** gmail-customer-support-agent  
**Version:** 1.0.0  
**Author:** Anam Ahmed  
**Platform:** Agensi  
**Price:** Paid (contact for pricing)  
**Category:** AI Automation / Customer Support / Email Automation  

---

## Description

An AI-powered Gmail customer support agent that monitors your business inbox, identifies genuine customer queries, and drafts professional replies grounded exclusively in your company knowledge documents. The agent never sends emails autonomously — every reply is created as a native Gmail draft inside the conversation thread for human review, editing, and sending.

Ideal for freelancers, small businesses, and support teams who want AI-assisted inbox management without losing human control over customer communication.

---

## What This Skill Does

1. **Hourly Inbox Monitoring** — Runs on a schedule via GitHub Actions to check your Gmail inbox for new threads.
2. **Smart Triage** — Uses an LLM to separate genuine customer queries from newsletters, receipts, and automated notifications.
3. **Knowledge-Grounded Drafts** — Reads your PDF/Word documents from Google Drive and writes replies using *only* that information (no hallucinations).
4. **Human-in-the-Loop** — Creates native Gmail drafts inside the thread. You review, edit, and send — the bot never sends autonomously.
5. **Label-Based State** — Tracks processed threads with Gmail labels (`Agent-Processed`, `Agent-Drafted`, `Needs-Human`, `Agent-Skipped`). No database required.
6. **Provider-Agnostic LLM** — Works with OpenAI, Anthropic, Groq, or any LLM API via configuration.

---

## Capabilities / Tools

| Tool | Description | Input | Output |
|------|-------------|-------|--------|
| `run_agent` | Executes one full agent cycle: fetch knowledge, query Gmail, triage, draft, label | None (uses env config) | Summary JSON: processed, skipped, drafted, flagged counts |
| `create_draft` | Manually create a draft reply for a specific thread | threadId, messageBody | Draft ID |
| `apply_labels` | Apply Gmail labels to a thread | threadId, labels[] | Confirmation |
| `get_thread_state` | Check current label state of a thread | threadId | Label list |

---

## Requirements

- Google Cloud Project with Gmail API and Drive API enabled
- OAuth 2.0 credentials (Client ID, Client Secret, Refresh Token)
- Groq API key (or any LLM provider API key)
- Google Drive Folder ID containing knowledge documents (PDF/Word)
- Python 3.11+
- GitHub repository for Actions deployment (optional but recommended)

---

## Setup

1. Clone the repository.
2. Install dependencies: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and fill in your credentials.
4. Run locally: `python src/agent.py`
5. Or deploy via GitHub Actions (`.github/workflows/agent.yml`) for hourly automation.

---

## Input / Output Schema

**Input (via environment variables):**
- `GOOGLE_CLIENT_ID` — OAuth client ID
- `GOOGLE_CLIENT_SECRET` — OAuth client secret
- `GOOGLE_REFRESH_TOKEN` — OAuth refresh token
- `GROQ_API_KEY` — LLM API key
- `DRIVE_FOLDER_ID` — Google Drive folder ID
- `TRIAGE_MODEL` — (optional) Triage model name
- `DRAFT_MODEL` — (optional) Drafting model name

**Output:**
- Gmail drafts created in-thread
- Gmail labels applied (`Agent-Processed`, `Agent-Drafted`, `Needs-Human`, `Agent-Skipped`)
- Structured JSON log (redacted for privacy)

---

## Pricing

This is a **paid skill**.  
Contact the author via Agensi or GitHub to purchase a license.

- **Single deployment:** One-time setup fee
- **Customization:** Additional fee for custom triage rules, brand tone, or extra knowledge sources
- **Support:** 30 days of bug support included

---

## Security & Privacy

- Credentials stored in encrypted secrets (GitHub Secrets or environment variables)
- Email content is not stored permanently
- Logs contain only thread IDs and outcome categories (no customer names or bodies)
- Minimal OAuth scopes: Gmail modify + Drive readonly (no delete, no Drive write)
- Agent never sends emails autonomously

---

## Contact

- **GitHub:** https://github.com/AnamAhmed03
- **Repo:** https://github.com/AnamAhmed03/gmail-customer-support-agent-
- **Platform:** Agensi

---

## License

MIT License. Commercial use requires a paid license via Agensi.