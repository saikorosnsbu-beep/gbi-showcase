# GBI showcase — a small multi-AI coordination framework (release candidate)

**Author:** Sho Ozaki, an independent individual in Japan (a side project built on an iPhone with cloud tools — no PC).
**Status:** release candidate for *supervised* use. **Not production.** Public snapshot of a private development repository (history intentionally not included).
**License:** not chosen yet — all rights reserved for now (source is published for review).

## What GBI is
GBI is a stdlib-only Python layer (SQLite, no third-party dependencies) that lets several AI tools hand work to each other **as advisory text only**, with:
- shared, versioned memory with sources; a task queue with priorities, locking and duplicate-run prevention;
- bounded multi-round review (research hypotheses → independent critique → integration) and an owner review step;
- quota/spend guards (no paid-API fallback, explicit "included quota confirmed" gate, daily dispatch cap);
- a small business ledger (hash-chained events, immutable money records) and matched backup/restore of both databases;
- a mobile-friendly private dashboard (loopback only) for review and manual hand-offs.
It takes **no external actions**: no sending, posting, purchasing, or contracts.

## Authorship — please read
- **The code in this repository was written with ChatGPT/Codex, Claude Code and Qwen, directed by the owner. Grok Bot did not write this code**, and Grok / xAI models are **not** a seat in the framework today.
- Grok Bot's role so far is operational (see below), not as an author here. The earlier history of the private repository is not included, so this repo's single commit does not show who wrote which part.

## What is verified, and what is not
Source: [`gbi/VERIFICATION.md`](gbi/VERIFICATION.md) and [`gbi/V1-VERIFICATION.md`](gbi/V1-VERIFICATION.md). These are records written by the AI agents that ran the checks during development (2026-12-05 JST); they are not independent audits.

| Item | Status |
|---|---|
| Unit/regression tests | **Recorded: 40/40 passed** (local and a GitHub Codespace, commit 58dc058 of the private repo; 35/35 at an earlier commit). This snapshot contains **48** test functions (RC2 added 8). **Re-run on 2026-12-06 in a clean Python 3.13.5 sandbox on this exact snapshot: `Ran 48 tests … OK` (3.0 s).** `python3 gbi/team.py --self-test` also passes. |
| **Real** AI communication (synthetic, non-sensitive input; run through the vendors' CLIs under existing subscriptions) | Claude ↔ Codex two-seat run; Qwen (local) → Claude → Codex three-seat run; an earlier five-stage office task (Office v0.2: Qwen→Claude→Codex→Claude→Codex). In the RC2 validation the full live office scheduler path stalled at Qwen cold start, so it is **not** claimed as verified. Raw run files stayed local and are **not** in this repo. |
| **Mock / offline only** | team self-test (simulated Gemini/Qwen routes), the RC2 manual-Gemini flow, business-ledger and dashboard tests (mocked AI calls, synthetic data). |
| Gemini direct login | **Not done** (Google device-verification limit). Replaced by local Qwen as a weak offline hypothesis seat, and a manual copy-paste Gemini route. |
| Not verified | whole-office scheduler path with live cloud stages, off-Codespace backup/restore, on-phone dashboard rendering, production data import, unattended scheduling, any Grok / xAI integration. |
| Known weakness | Qwen cold-start reliability (one run stalled ~3m45s). |

## Grok Bot's role and the plan
- Since about **December 1, 2026** Grok Bot (xAI's agent with its own computer) has been the owner's assistant for the side business, with Gmail, Drive, GitHub and X connectors, working from the same phone-only setup.
- On Dec 5 it ran a **read-only** audit of its own integration surface: see [`docs/GROK_BOT_FINDINGS.md`](docs/GROK_BOT_FINDINGS.md).
- **Plan (not done):** add Grok as a real seat; measure usage per task; test routines/webhooks/MCP as the hand-off layer; send xAI reproducible, non-confidential feedback. These are goals, not results.
- Honest context: no revenue so far (¥0).

## Run it
    python3 -m unittest discover -s gbi -p 'test_*.py'
    python3 gbi/team.py --self-test
Live runs need the vendors' CLIs, logins and a deliberate quota confirmation; see [`docs/TECHNICAL_README.md`](docs/TECHNICAL_README.md).

## 日本語メモ
GBI は、複数のAI（Claude・Codex・ローカルのQwenなど）が共有記憶とタスクキューで作業を受け渡す、助言専用の小さな仕組みです（外部送信・購入・契約・公開はしません）。リリース候補で、本番運用ではありません。コードは ChatGPT/Codex、Claude Code、Qwen と一緒に作ったもので、**Grok Bot が書いたものではありません**。記録上のテストは40件合格、このスナップショットの48件は2026-12-06にクリーンな環境で再実行して全件合格しました。Gemini の直接認証は未完了、Grok の組み込みはこれからです。
