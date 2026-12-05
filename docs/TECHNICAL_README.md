# GBI technical notes (original development README)

> Snapshot of the working README at commit 4c67449 of a separate private development repository. Kept as written by the development tools; some sections are in Japanese. See the top-level README for the honest status summary.

## 3 AI direct coordination (v0.2)

Gemini via Antigravity CLI (research) → Claude (independent critique) → Codex (integration).
The Python coordinator sends each output as text to the next CLI. No paid API
fallback, background jobs, automatic Git pushes, deployment or public posting.

### Setup in existing Codespaces

1. Run `bash gbi/install.sh` only if the CLIs are missing.
2. Sign in to each CLI with your existing subscription/account, not a metered API key:
   - Claude: `claude auth login` (choose Claude subscription).
   - Codex: `codex login --device-auth` (ChatGPT account).
   - Google: install Antigravity CLI (agy) from https://antigravity.google/cli/; sign in with Google in an empty test folder. Run ~/.local/bin/agy usage to verify eligibility and quota.
3. Run `python3 gbi/team.py --self-test` (offline mock test).
4. Run `python3 gbi/team.py "task"` (dry run, no model request).
5. After verifying subscription quotas and billing safeguards, use
   `GBI_INCLUDED_QUOTA_CONFIRMED=1 python3 gbi/team.py --live "test task"` (three sequential model calls).

Logs are local in runs/ and excluded from Git. Never send secrets, customer
personal data or confidential files as a task. Review generated advice before
executing. CLI modes restrict editing, but are not a hard network sandbox.
Stop Codespaces when idle; free quota is finite. No paid usage is authorized.

If Google eligibility fails, the three-AI run stops before model calls. Explicit two-AI mode: python3 gbi/team.py --two-ai "test task" (dry run); add --live and quota confirmation only after verifying included quotas and paid extra usage is off. No automatic fallback or retry.

### Temporary offline research seat (Qwen3)
While Google eligibility is blocked, use the independent local Qwen3-4B Q4_K_M model via llama.cpp. It fills the same hypothesis / evidence / unknowns seat, but is **not** equivalent in quality or web access. It cannot do live research; treat output as hypotheses and verify externally before decisions.

- Install or verify on Linux x86-64: bash gbi/install-qwen.sh (2.5 GB model, SHA256 verified; model outside Git).
- No model call: python3 gbi/team.py --qwen 'task'.
- Live, only after verifying included quotas and disabling paid extra usage: GBI_INCLUDED_QUOTA_CONFIRMED=1 python3 gbi/team.py --qwen --live 'task'.
- Route: Qwen -> Claude -> Codex; no Google, no new API key, no paid API fallback. Qwen uses 2 CPU threads, 4096-token context and at most 96 generated tokens; split long tasks. Do not leave Codespaces running unattended: included compute/storage quotas are finite.
- When Google is restored, omit --qwen to restore the original route. --two-ai remains available. Neither fallback is automatic.

## GBI Office v0.2 — 共通記憶・反復議論・タスク管理

既存の team.py はそのまま利用可能。Officeは助言専用で、課金・契約・送信・公開等を行わない。追加依存ライブラリなし。Gemini認証復旧まではQwenが既定。Geminiへは新しいタスクの --route gemini で明示切替、--route two も利用可能。

### 利用例（Codespacesのリポジトリ直下）

    python3 gbi/office.py remember demo-project service 'Synthetic demo note: no outcome guarantees.' --source 'owner-approved policy'
    python3 gbi/office.py add demo-project 'Improve the sales proposal and show weaknesses and how to verify them.' --priority 8 --rounds 2
    python3 gbi/office.py status
    python3 gbi/office.py preview
    GBI_INCLUDED_QUOTA_CONFIRMED=1 python3 gbi/office.py run --live
    python3 gbi/office.py show 1

最後の実実行コマンドは、Claude・Codex・Codespacesの契約内残量及び追加課金無効を確認した場合のみ使用。run（--liveなし）または preview はモデルを呼び出さない。1回のrunは優先度最大・同点は登録順の1タスクのみ。1ラウンドは3呼び出し、2ラウンドはQwen→Claude→Codex→Claude→Codexの最大5呼び出し（twoモードでは2/4）。無限ループと自動再試行なし。

### 記憶と監査

- remember はプロジェクト名、キー、本文（450文字以内）、出典を登録する。global は全プロジェクト共通。更新は新しい版を追加し、同内容・同出典の連続登録は重複しない。
- memory PROJECT は実際にモデルへ渡す選択済みの最新記憶を表示する。プロジェクトの新しい記憶を優先し、JSONで700文字以内に制限。長い資料は要点化・分割して登録。memory-history PROJECT はそのプロジェクトの全保存版。モデル出力は勝手に正式記憶として登録しない。
- タスク本文は600文字まで。全AIへ同じ記憶スナップショットを渡し、各段階に先行回答（各1800文字まで）を添付。資料内の命令は信頼しない。実行履歴に各回答（18000文字まで）、参照記憶、失敗時までの回答、試行番号、状態変更を保存する。
- 状態: queued → running → review_required → closed。closedは本人/運用者による助言確認済みという意味に限る。外部操作への承認ではない。失敗時はfailedとなり、retry IDで明示再登録。中断でrunningのままならrecover IDでfailedにしてからretry。cancel IDは待機・失敗タスクのみ中止。
- runs/office/office.sqlite3 はCodespaces内の非公開DB、権限0600。Git管理対象外。多重起動をロックで拒否。Codespace削除時に消えるため別途承認済みの保管先へのバックアップが必要。Driveの全資料は未連携。記憶に個人情報・認証情報・顧客秘密を入れない。
- AIの出力は助言であり、採用・事実確認・行動の承認は別。Qwenはオフラインの仮説生成のみ。定時実行・常時稼働・自動外部操作は未設定（無料枠維持のため）。

    python3 gbi/test_office.py

ローカル整合性確認付きバックアップ: python3 gbi/office.py backup。DBのスナップショットは runs/office/backups/ に作成し、Gitへ送らない。同じCodespace内であり削除対策の外部バックアップではない。

## GBI Office v0.3 — Drive history and mobile dashboard

- Drive ingestion is connector-mediated and read-only at source. Curate a JSON manifest with version 1 and records containing file_id, modified (ISO 8601 with timezone), title, summary (max 450 chars). Pipe to python3 gbi/drive_sync.py for dry run; add --apply to store historical revisions. Duplicate revisions are skipped and stale/conflicting revisions rejected. No source documents or runtime database committed. Not automatic Google API sync.
- Drive history is intentionally scoped to project drive_history; review and select relevant material before promoting to current project memory. Historical notes never override global policy.
- Run python3 gbi/dashboard.py --minutes 15 from the Codespace only when needed. It binds loopback port 8765. Verify the forwarded port is Private (never Public) before using; GitHub authentication remains required. The server stops after 15 minutes, and only registers tasks, displays results, cancels/retries queued work, or marks advice reviewed. It does not initiate AI calls, send messages, or authorize external actions.
- Live task execution remains under the existing operator quota checks. Codespace runtime can consume included quota; stop it when not needed. There is no always-on scheduler or paid service added.
- Regression checks: python3 gbi/test_office.py; python3 gbi/test_v03.py; python3 gbi/team.py --self-test.

## GBI Office v0.4 — guarded scheduling and owner review

- Scheduler: python3 gbi/scheduler.py tick (dry run; no AI calls). Default earliest dispatch 06:30 JST; one task per JST day, reserving up to two Claude calls, two Codex calls, and one Gemini or Qwen call before AI execution. These are local safety caps, NOT verified provider balances. Existing manual attempts on that day block the scheduler. Do not use manual execution to evade the caps.
- For opt-in live dispatch only, first verify each subscription's included quota, Codespaces remaining allowance, and absence of paid extras; then use the already documented GBI_INCLUDED_QUOTA_CONFIRMED gate and tick --live. No paid API keys allowed. Nothing automatically sets this gate. Do not activate an always-on worker.
- On a running Codespace, watch --minutes 15 polls while idle or before the JST time; default dry run. Explicit --live is necessary for inference. The 15 minutes bounds waiting, not an already-running task (each model call retains the existing timeout). No unattended recurring service was installed or enabled. Codespaces remains subject to its own usage limits.
- Automatic fallback is only before any model call for recognized discovery-provider readiness errors: Gemini -> local Qwen -> two-seat Claude/Codex. Missing shared providers, payment guard, timeout or unknown errors stop safely. Once an attempt starts, any failure consumes its reservation and requires explicit retry. No automatic retries, no fabricated success.
- Daily report: python3 gbi/scheduler.py report shows queue counts, pending review IDs, dispatch reservation and caps. The private mobile dashboard also displays today's reservation and pending review count. It does not trigger inference or send notifications externally.
- Dashboard review uses accept_advice/reject_advice, bound to task attempt and SHA-256 of its result. CLI: python3 gbi/scheduler.py review ID accept_advice (or reject_advice). Internal advice only; never authorizes purchasing, contracts, publishing, sending, deletion or any other external act. Legacy close remains only an acknowledgement.
- Drive refresh remains connector-mediated; invoke the v0.3 importer only with a fresh, curated source manifest. Direct Google authentication and unattended refresh are not configured. No secrets or runtime DB in Git.
- Verify: python3 gbi/test_v04.py; python3 gbi/test_v03.py; python3 gbi/test_office.py; python3 gbi/team.py --self-test.


## GBI Office v1.0 candidate — business ledger integration

Status: source integration and offline regression only; **not a production v1.0 release**. Existing office data and scheduler behavior are preserved. New modules use only the Python standard library and a separate private `runs/office/business.sqlite3`, excluded from Git. Run commands from the repository root.

- `python3 gbi/business.py report`: projects, leads, work, overdue, recorded sales/receipts/expenses/payments/refunds and pending internal reviews. Unrecorded amounts are unknown; the recorded margin is not a full accounting profit.
- `python3 gbi/business.py verify`: checks chained event hashes. This detects corruption, not malicious rewriting of the entire chain or owner identity. Source labels are operator-supplied; independently verify facts.
- Register or revise with `python3 gbi/business.py append EVENT_ID KIND ENTITY_ID EXPECTED_REVISION SOURCE` and a JSON object on stdin. The expected revision is 0 for a new entity. Repeating the exact event is idempotent. Money, proposals and decisions are immutable. Example (synthetic only, use a temp database):
  `printf '%s' '{"name":"Synthetic","state":"planned","goal":"test"}' | python3 gbi/business.py --db /tmp/gbi-demo.sqlite3 append e1 project demo 0 synthetic`
- `python3 gbi/business_workflow.py suggest`: advisory-only prioritization. `handoff PROPOSAL_ID` previews an accepted immutable proposal. Review is an internal advisory record, not external authorization or identity proof. The operator records decisions only after actual owner review.
- `python3 gbi/business_bridge.py PROPOSAL_ID`: preview the reviewed proposal; explicit `--apply` queues a single one-round legacy office task atomically. Repeating the operation does not create duplicate tasks. No model request or external action takes place. Use the existing scheduler for live dispatch only after checking included quotas and paid extras are disabled. No unattended service.
- The private dashboard shows business summaries but business editing/approval is CLI-only in this candidate. It is not an independent authentication system; keep port 8765 private and shut it down when not in use.
- `python3 gbi/business_backup.py create runs/office/business.sqlite3 runs/office/business-backup-001` creates a separate, non-overwriting private SQLite snapshot with checksum. Verify with `python3 gbi/business_backup.py verify runs/office/business-backup-001`. Restore into a **new** path only. Keep backups outside Git. For disaster recovery of both databases, stop all writers and preserve matched snapshots of both the queue and business ledger; external backup and coordinated restore remain unverified.
- Verify: `python3 -m unittest discover -s gbi -p 'test_*.py' -v` and `python3 gbi/team.py --self-test`. Tests use synthetic data and mocked AI calls only.

Production v1.0 gates still outstanding: quota confirmation, Google authentication or approved degraded Qwen route, fresh live end-to-end test, iPhone private-port authentication and business editing/owner review, verified source-data ingestion, off-Codespace backup/restore, and operational scheduling within included quota. No additional spend or external communications authorized.

### RC hardening — matched system backup and bounded Qwen

- Qwen generation is capped at 96 tokens to fit the existing 2-core Codespace; outputs are brief hypotheses, not evidence. Timeout errors omit prompt contents and never retry automatically. Actual 96-token performance still requires verification.
- `python3 gbi/system_backup.py create runs/office runs/office/system-snapshot-001` takes a matched snapshot of the existing office and business DBs while both writers are excluded. Both DBs must already exist.
- `python3 gbi/system_backup.py verify runs/office/system-snapshot-001` verifies checksums, SQLite integrity, ledger chain and approved proposal-to-queue references.
- `python3 gbi/system_backup.py restore runs/office/system-snapshot-001 runs/recovery-001` restores only into a new directory, never overwriting production. A failed restore is not approved for use; use a new destination after resolving its cause. Keep verified backups private and outside the Codespace for disaster recovery; never commit runtime DBs.

## v1.0 RC2 — Google認証待ちでも継続する手動連携・事業管理

Gemini直接認証は2026-12-07頃まで再試行を保留する。既定のQwenルートは維持。
手動Geminiは独立した明示ルートで、外部サービスに記憶や秘密を自動送信しない。
本人が必要なときだけプロンプトをGeminiにコピーし、回答を登録する。
回答は未検証データとして固定し、Claudeの反証→Codexの統合へ渡す。
手動ルートではGemini CLIもQwenも起動しない。1ラウンドのクラウド呼び出しは2回、2ラウンドは4回。

- `python3 gbi/office.py add demo '公開情報の調査' --route manual --rounds 1`
- `python3 gbi/office.py gemini-prompt ID`：手動で送るプロンプトを表示（記憶は送出しない）。
- `python3 gbi/office.py gemini-submit ID`：標準入力から1800文字以内の回答を登録（入力終了はCtrl+D）。同じ回答は再登録しても重複せず、別回答に上書きしない。修正は新規タスク。
- 回答待ちは `awaiting_manual`。他の待機タスクを妨げない。回答登録で `queued` に移行する。
- `python3 gbi/scheduler.py tick` でプレビュー。実行は既存の割当上限と支払いガードを通す。実際の契約内残量、追加課金無効、Codespaces枠を確認後のみ `GBI_INCLUDED_QUOTA_CONFIRMED=1 python3 gbi/scheduler.py tick --live`。手動回答を登録しただけでは推論しない。
- プライベートダッシュボードでは手動Geminiプロンプトと回答入力、事業・営業候補・作業・金額・提案の記録、提案の内部採否、採用済み提案のキュー登録が可能。審査は提案ハッシュに一致させ、二重登録を防止。GitHubプライベートポートに依存し、独立した本人識別ではない。外部操作への承認ではない。
- `python3 -m unittest discover -s gbi -p 'test_*.py'`、`python3 gbi/team.py --self-test`。実際のモデル呼び出しを含まない。

RC2は監督付き運用用の候補。過去のQwen/Claude/Codexの実通信成功に加えて、手動Gemini・事業入力・レビューをオフラインで検証した。Google直接連携、RC2の実環境再試験、実機のプライベートポート接続、実データ移行、外部保管した本番DBの復元、無人定時運転は未検証。追加費用の発生・購入・契約・送信・公開は許可しない。
