# Step 31 security hardening record

Step 31 was checked against the threats listed in the Extended Features Design. The tests use
temporary databases and local fakes; they do not call paid or hosted model services.

## Threat checks

| Threat or control | Verification | Result |
| --- | --- | --- |
| Prompt injection in imported notes | `tests/test_security_hardening.py::test_imported_note_injection_is_labelled_as_untrusted_context` | Pass: retrieved note text is delimited by an explicit untrusted-data instruction. |
| Prompt injection in research pages | `tests/test_security_hardening.py::test_research_prompt_treats_web_page_instructions_as_untrusted` | Pass: web text stays in source context; research returns text and does not dispatch tools. |
| Prompt injection in image text | `tests/test_security_hardening.py::test_image_injection_is_sent_as_image_data_with_untrusted_content_rule` | Pass: image is passed to the vision model with an explicit untrusted-content rule; this endpoint has no tool dispatcher. |
| Approval bypass | `tests/test_approvals.py::test_approval_is_persisted_scoped_and_one_time` | Pass: another user, changed action hash, and a repeated consume are rejected. |
| SSRF, DNS rebinding and redirect to a private host | `tests/test_research.py` plus `tests/test_security_hardening.py::test_research_redirect_to_loopback_is_rejected` | Pass: each request connects to the same validated public IP; the original hostname remains in the URL for TLS verification, and redirects are revalidated. |
| Filesystem traversal and symlinks | `tests/test_planner_safety.py`, `tests/test_automation.py` | Pass: paths outside configured roots and symlink escapes are rejected. |
| Watched-folder abuse | `tests/test_step27.py::test_watch_folders_are_opt_in_allowlisted_and_index_stable_files` | Pass: watch service is opt-in and rejects roots outside the allowlist. |
| Plugin permission escalation | `tests/test_step29.py::test_plugin_requires_review_and_manifest_is_checksum_pinned` | Pass: unrequested grants fail, missing grants block calls, and manifest edits require review. |
| Export, restore and deletion authentication | `tests/test_security_hardening.py` and `tests/test_step29.py` | Pass: export and restore require password re-entry; deletion requires password and exact username. Restore rejects checksum tampering and non-empty accounts. |
| Full data restore | `tests/test_step29.py::test_restore_bundle_rebuilds_documents_and_memories_into_empty_account` | Pass: verified source data is restored with new document IDs and locally rebuilt indexes. Account credentials and permissions remain those of the destination account. |
| Deleted account residue | `tests/test_step29.py::test_delete_removes_account_rows_and_returns_verification_report` | Pass: database rows and FTS records are checked; vectors/files are checked by the service report. |
| Secret redaction | `tests/test_logger.py`, `tests/test_repositories.py::test_audit_log_masks_secrets_and_lists_newest_first`, `tests/test_system_monitoring.py::test_logs_are_bounded_filtered_and_redacted` | Pass: passwords, bearer tokens and sensitive audit/log fields are masked. |
| Export integrity | `tests/test_step29.py::test_full_export_contains_account_records_files_and_checksums` | Pass: exported table data and source files have SHA-256 entries and credential hashes are excluded. |
| JavaScript dependency audit | `npm audit` | Pass: zero vulnerabilities after upgrading jsdom; parse5 resolves to 8.1.1. |

## Residual risks and follow-up

The following items are documented but not signed off as accepted release risks. Resolve them or
explicitly accept them before treating the security audit as closed.

- Prompt text is a model instruction, not a mathematical guarantee. A local model may still be
  influenced by malicious page, note or image content. Research and vision endpoints return text
  and do not invoke tools; tool execution elsewhere still uses application permissions and exact
  action approval.
- Plugins run as the current Windows user. JARVIS mediates plugin calls but does not provide an OS
  sandbox. Only install code you trust.
- The pinned research backend uses the httpcore network-backend hook wrapped by httpx because httpx
  does not expose a public address-pinning option. The research tests guard the selected IP and
  redirect checks; review this hook when upgrading httpx/httpcore.
- Restore validates all archive paths, expanded size, schema and checksums before writing. It only
  accepts an empty target account and attempts cleanup if document indexing or another restore stage
  fails. Watched-folder paths and pending action approvals are excluded because they are local to a
  machine or time-limited authority. The restore needs the configured local embedding model to be
  available; when a restore fails, it returns an error and cleans up imported account rows/files.
- The JavaScript audit now reports zero vulnerabilities. The Python `pip-audit` utility is installed
  in the local venv, but its vulnerability-service lookup did not complete in this environment, so
  no clean Python audit result is claimed. Rerun it from the backend directory when the advisory
  service is reachable.

## Commands

From the repository root, run the local test and static checks with:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\ruff.exe check app tests
..\.venv\Scripts\ruff.exe format --check app tests
..\.venv\Scripts\python.exe -m mypy app
cd ..\frontend
npm run lint
npm test
npm run build
```

Run the npm audit and, when the Python advisory service is reachable, the Python audit:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pip_audit -r requirements.lock.txt
cd ..\frontend
npm audit
```
