# GBI v1 candidate verification — 2026-12-05 JST

Status: integrated release candidate; not production v1 approval.

Tested code commit: `1c93225a5fb2e8d6b8bbba2a330254be1f9d7ef6`. Based on v0.4 `b469b3c`. Existing office DB backed up before switching branch. No changes to main or v0.4. No external actions, new paid contracts or production data modification.

## Observed tests
- Local and existing GitHub Codespace: 35/35 unit/regression tests passed.
- Team self-test: simulated Gemini and Qwen routes passed. This does not establish live inference.
- Eight integrated files were retrieved from GitHub and compared to tested source.
- Claude and Codex CLI authentication status: exit 0. No fresh cloud inference in this validation, pending safe quota verification.
- Gemini CLI installed; usage check exit 1. Gemini is not ready.
- Qwen locally installed, model present. Default 320-token invocation timed out at 240 seconds. Separate smoke with 48 tokens: exit 0, nonempty output, 16.6 seconds. This is not validation of long output or a full three-agent run.
- Provider API-key variables checked for absence; no values recorded.
- Dashboard started with private port 8765 and three-minute stop timer; regression HTTP tests passed. Actual remote browser rendering blocked by browser access policy and unverified; no public port exposure. Test dashboard stopped.
- GitHub billing screen: billable $0; Codespaces overage budget $0, usage blocked at limit. Claude extra usage disabled. Codex current quota and extra-credit conditions unverified.
- Existing Codespace stop requested following tests to preserve free allowance; stopping state observed.

## Release gate
- Verify live Claude and Codex within existing subscription limits; do not enable API billing or extra credits.
- Tune and verify longer Qwen output on existing free compute; retry full end-to-end routed workflow with synthetic nonsensitive input.
- Restore Gemini through ordinary authorized account login when practical, retain Qwen fallback.
- Verify private dashboard smartphone rendering, and a real internal approval-to-queue transition with disposable test records before production use.
- Validate recovery, persistent backup handling and safe quota stop. No unattended schedule enabled; no automatic spending, publication, messaging or contracts.
- Retain existing v0.4 as rollback. Do not declare full production v1 until live release gates pass.

## Follow-up live verification — 2026-12-05 JST

Tested code: `58dc058ca6f752f182805e8e8b4d07f74c030533`, deployed to existing Codespace by fast-forward. Local 40/40 and Codespace 40/40 regression tests passed (2.100 s in Codespace). Separate five release regression cases passed (1.444 s), including paired database snapshot/restore, corrupt snapshot rejection, cross-reference rejection, Qwen token limit and timeout redaction. No production records edited.

- Owner provided a ChatGPT/Codex remaining-allowance screenshot (credit balance 0); automatic reload setting not visible. No reset, extra credit purchase, paid API, or plan change performed. Claude extra usage previously verified off; GitHub Codespaces overage budget rechecked at $0 with usage blocked. Tests limited to two cloud calls per provider.
- First isolated full office route stalled at Qwen during model file I/O (process D state, folio wait, low CPU); interrupted at roughly 3m45s. No subsequent Claude/Codex stage in that attempt. This shows cold-start reliability remains a concern.
- Actual two-seat CLI route passed: Claude 400 characters, Codex 229. File locally saved at `runs/20261205T115559904963Z.json`.
- Actual three-seat CLI route passed after the local model became warm: Qwen 107 characters, Claude 1003, Codex 311. File locally saved at `runs/20261205T115737039453Z.json`. Parsed file, asserted exact order qwen -> claude -> codex and nonempty response for every stage; terminal printed LIVE 3-AI PASS. No mock models for these two trials. Codex explicitly noted Qwen's weak hypothesis and evidence limitations. Input was synthetic and no operational actions were taken.
- Git clean after tests. Stop Current Codespace requested after verification, stopping notification observed.

### Release judgment
The direct three-agent Qwen/Claude/Codex advisory core is operational and verified on this instance. The Google route is not authenticated, Qwen is not a web researcher and has cold-start I/O reliability limitations. The office and paired restore are regression-tested, but the whole live office scheduler path was interrupted before the cloud stages; external backup, production-source ingestion, smartphone private dashboard access and unattended scheduling are not verified. Do not represent this as fully completed production v1 or enable unsupervised jobs. Continue supervised operation after fresh quota checks only.
