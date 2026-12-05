# Grok Bot read-only integration audit — 2026-12-05 (JST)

Purpose: before wiring Grok Bot into a multi-AI workflow, check what it can really do from its own computer. Everything below was run **read-only** (no writes, no routine creation, no emails, no billing). "Documented" means the vendor docs say so; it was **not** exercised.
Account identifiers, addresses and repository names are intentionally omitted.

## Tested (real, read-only calls)
Gmail connectors (two accounts), Google Drive connectors, the GitHub connector (private repository: listing, tree, commits, file reads), outbound HTTP from the bot's computer, and the usage report all responded as expected. No write was made. Detailed outputs are omitted because they contain account data.

## Documented but not tested
Cron routines, Gmail triggers, webhook triggers, page monitors, custom MCP servers, GitHub triggers (these need an authorization on the account side). MCP Events: the vendor docs list it as not yet supported. Write tools exist for Drive/GitHub/Gmail; none were called.

## Observations that would help the product (reproducible)
1. **A bot cannot list or audit its own routines.** No ListRoutines-style tool exists in its toolset, so it cannot confirm that a scheduled routine is active; routine logs written by the routine itself are not independent evidence.
2. **The usage report shows no routine names**, so usage cannot be attributed to a specific routine.
3. **GitHub triggers depend on an account-side authorization the bot cannot grant itself** (status "needs auth"), so a bot-to-repo event loop cannot be built from the bot alone, on a phone-only setup.
4. **A private repository readable by the bot returned 404 to another vendor's assistant.** GitHub returns 404 (not 403) for unseen private repos.
5. **On-demand credit of $0 means the bot stops at its usage limit.** One afternoon of research moved weekly usage from 1.9% to 5.9%; a visible per-task usage figure would help budgeting.
6. **The bot's own email address is off by default**; flows that need an inbox require a settings change.

## What this is not
Not a claim that these integrations work end to end. The follow-up tests (dummy file write/read-back, a Gmail-trigger routine with a synthetic mail, a webhook routine) are planned and were not run.
