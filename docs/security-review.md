# Repository security review

> Historical review below. For the current implementation and executed release checks,
> see [production readiness](research/production-readiness.md) and [SECURITY.md](../SECURITY.md).
> Historical credential revocation remains unconfirmed; source-code hardening does not revoke credentials.

Review date: 2026-09-28. Baseline: commit `b614c94`; documentation and privacy changes were assessed in the working tree.

## Scope and method

The review inspected tracked files, Git exclusions, reachable historical blobs, attached screenshots and the current execution architecture. Pattern searches covered credential formats, email addresses, personal workstation paths and selected personal identifiers. Historical scanning also compared blobs against selected current local secret values without displaying those values. It examined 1,770 reachable blobs at the baseline.

This is a bounded source review, not penetration testing or a guarantee that every secret or personal identifier has been found. Credential validity, remote forks/caches, provider logs, authenticated application state and dependency vulnerability databases were not assessed.

## Findings

| Priority | Finding | Evidence / status |
| --- | --- | --- |
| High | Apparent credentials remain in Git history | Two historical `.env` blobs contained a provider-key format and application secret fields without placeholder markers. Validity is unknown. Revocation and coordinated history cleanup remain external actions. |
| High | Generated code executes with user privileges | `core/automation.py` uses `exec(code, g)` with normal builtins and OS modules; command execution uses `shell=True`. No execution sandbox was found. |
| High | Authorization is incomplete at execution time | Domain-level checks exist, but generic filesystem handlers can write/delete arbitrary resolved paths. The command denylist covers selected strings and cannot constrain arbitrary generated Python. |
| Medium | Operational records were versioned despite ignore rules | Ten generated HTML reports and three dated vault journals were tracked. They are removed from the index while retained locally, and dated journals now have an ignore rule. Prior commits remain reachable. |
| Medium | Sensitive data can persist locally and leave through model context | History retains requests/artifact paths; action logs retain parameter excerpts; capture/model paths can include screen data. Redaction is partial and local storage is not encrypted. |
| Medium | Prompt-injection controls have limited coverage | Page content reaches model context. ContentGuard uses a keyword pattern for selected read actions; browser-pilot instructions do not establish runtime authorization. |
| Medium | Dependencies and automatic installation are not integrity-locked | Requirements include ranges/unpinned packages. Generated-code imports can trigger pip installation without hashes. No dependency vulnerability scan was performed. |
| Medium | Cancellation does not isolate running code | The controller checks run tokens between operations; already executing in-process Python is not forcibly terminated. |
| Medium | Simulation is not enforced centrally | The dispatcher calls handlers even with `dry_run=True`; generic filesystem handlers such as create, write and delete do not all check that flag. Simulation cannot guarantee an unchanged filesystem. |

## Changes included in this review

- Replace the restrictive license with the standard MIT text requested by the owner and align contribution terms.
- Remove the personal contact email from contribution documentation. Keep intentional public copyright attribution and existing author credits.
- Stop tracking generated reports and dated journals without deleting local copies.
- Ignore dated vault journals and legacy learned-route data; repair a malformed glob that broke ripgrep searches.
- Use an explicit non-secret placeholder in `.env.example`.
- Add supplied screenshots as local documentation assets. No credentials, contact details or private workstation paths were visible; the UI screenshot includes generic recent-task labels.
- Document current architectural controls and their limits without claiming a production security guarantee.

## Remaining remediation

1. Revoke or replace historical provider credentials and application secrets; verify provider-side usage. No rotation was performed by this review.
2. Decide whether to rewrite shared history and coordinate a cleanup procedure. No history rewrite or force-push was performed.
3. Introduce an isolated execution worker, restricted capabilities and action-level authorization before expanding autonomous execution.
4. Add stronger data minimization/redaction and explicit retention controls for history, logs, captures and model context.
5. Establish dependency locking, integrity checks and repeatable vulnerability scans.

The MIT text is based on the [Open Source Initiative license reference](https://opensource.org/license/mit). Security references and reporting guidance are in [SECURITY.md](../SECURITY.md).

## Update — 2026-10-07

Re-checked at commit `84bd85d` plus the repository cleanup that followed.

- **Still open (High) at that date; see the 2026-12-07 re-audit below:** the two historical `.env` blobs still contain Anthropic key formats in reachable history. The key currently configured locally is **not** one of them. The historical keys must be revoked in the Anthropic console; rewriting history is optional and needs coordination with collaborators, because forks and caches keep copies.
- **Fixed since the baseline:**
  - `open_path` refuses network/UNC and `file:` paths before touching them, which prevents NTLM hash leakage.
  - The executable-extension blocklist was expanded (`.msc`, `.jar`, `.url`, `.chm`, `.appinstaller`, `.settingcontent-ms`, disk images, `.dll`).
  - The Start-menu fallback refuses names containing paths, arguments or shell symbols.
  - Voice understanding and conversation resolution treat page/window text as data.

  Negative tests: `test_security_guards_round4` in the smoke suite.
- **Hygiene:**
  - Empty vault notes and IDE settings were removed from version control.
  - Local marketing material is ignored.
  - CI fails if a `.env`, `.pem` or `.key` file is tracked.

## Update — 2026-12-07: capability and risk matrix

Re-checked on branch `desenvolvimento`. Every effect passes `AutomationEngine.execute`, which calls `action_policy.authorize`
with the agent of the node (never one chosen by the model) and the user's original request. Arbitrary execution
(`run_python`, `run_command`, `pip_install`) is rejected there for every agent.

| Agent | Tools | Effect class | Boundary controls | Independent verifier | Residual risk |
|---|---|---|---|---|---|
| FILE | read/list/find, create_folder, copy/move, write, delete | Local files | Roots from the request only; realpath scope; UNC and `file:` refused; delete needs explicit confirmation; identity checked before delete | Yes (all) | Content of files the user points at is trusted as data only |
| DATA, CODE | create_workbook/document/project, edit/revert_project, source report | Generated artifacts | Declarative renderers only; source report bound to the requested path; managed folders | Yes (all) | Semantic quality is not proven by the verifier |
| WEB | open_url, web_*, browser_* | Navigation, typing in pages | `egress.web_url`: http(s) with host, no credentials; offline mode; typed text checked for send/publish effects (POL-009); read text never goes into a URL (POL-004) | Observation only | Pages may carry prompt injection; outcomes are at most `observed` |
| DESKTOP | open_app/path, type/click/hotkey, UIA, vision | Real UI | Run/Start/terminal hotkeys blocked; `open_path` refuses executables by the extension Windows uses; point and window re-checked before each click; risky effects ask the user | Observation only | Needs a disposable VM for adversarial UI tests |
| EXTCODE | ext_code_task | External coding agent | A folder the user chose, never the app folder; refused offline | No | Runs a third-party agent; isolation depends on that tool |
| Headless | 9 declarative FILE/DATA/CODE actions | Local files and artifacts | Whole plan validated before effects; structured `{output_path/folder/files_N}` markers re-authorized with the concrete value | Yes (required) | — |
| Providers | AIClient gateway | Paid inference | Budget, admission and cancellation centralized; only `ai_client`, `model_provider` and live voice may open provider connections (`test_provider_boundary`) | — | Live voice has its own per-second quota |

### Historical credentials and CI — re-audit 2026-12-07

Method: every blob reachable from any local ref (branches, `origin/*`, stash, tool checkpoints; 2,301 blobs) and the
locally stored unreachable blobs were scanned for provider-key, token, private-key and secret-assignment formats. The
script printed only format, path, commit and a truncated SHA-256 fingerprint; no value was displayed or copied.

- **The two historical `.env` blobs from the 2026-09-28 review are no longer reachable** from any local ref, and no
  reachable commit touches a `.env` path. Unreachable local objects contain no provider-key format.
- Every provider-key-shaped string still in history is a declared test placeholder (`test_provider_status.py`,
  `test_lab.py`, `test_creator_suggestions.py`, `smoke_code_agent.py`, `snapshot_web_ui.py`). "Secret assignment" hits
  are code constants such as token limits, not credentials.
- **Still required (external, owner only):** revoke the historical Anthropic keys in the provider console and check
  their usage there. Removal from history does not revoke them: GitHub may keep unreferenced objects reachable by SHA,
  and forks, clones and caches may hold copies. No credential was changed and no history was rewritten here.
- CI (`.github/workflows/ci.yml`): `contents: read`, no secrets, no `pull_request_target`. Push to `desenvolvimento`
  now runs the same checks as `main` and `feat/**`. Residual: actions are pinned by version tag, not by commit SHA.

### Fixed in this pass (adversarial tests: `app/tests/test_security_boundaries.py`)

- **Local file read through the browser (High).** `web_new_tab` sent the model's URL straight to Playwright: `file:///…/.ssh/id_rsa`, `javascript:` and `data:` URLs were accepted. `web_goto` accepted `https://user:pass@host`. Both now go through `egress.web_url`, the same rule as `open_url`.
- **Executable hidden by the file name (High).** `programa.exe.`, `programa.exe ` and `programa.exe::$DATA` had a non-executable extension for Python. Windows strips the trailing dot or space and runs the `.exe`. `paths.launch_extension` resolves the name Windows will use, and also follows links. It applies in `open_path`, `open_in_editor`, the chat open tool and the existing-target planner. Alternate data streams are refused.
- **More launchers refused:** `.wsb` (Sandbox with LogonCommand), `.rdp` (sends credentials), `.website`, `.xbap`, `.vsto`, `.psc1`.
- **Host-owned parameters (defense in depth).** A model plan with `_pre_effect_identity`, `_source_request`, `_revert_contract` or similar keys is now rejected by `validate_steps` (POL-008). Before this, the keys were overwritten for some actions only.
