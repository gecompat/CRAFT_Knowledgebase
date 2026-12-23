# Working on CRAFT Knowledgebase

This repository contains an optional Python knowledge module. Run the synthetic tests in [CONTRIBUTING.md](CONTRIBUTING.md) before submitting code.

## Documentation

- Write public documentation in English. German user and installation guides may follow separately. Keep translations consistent with the English instructions.
- Keep the [README](README.md) focused on the intended reader, what works today and a first useful step with an observable result. Distinguish proposals from working features. If a runnable feature is added, link to a tested setup guide and include its prerequisites. Do not promise release dates or undocumented integrations.
- Put actionable work in issues, change rationale and verification in pull requests, and durable checks with the feature. Keep approval records, internal plans and run logs out of the README. Use only material cleared for public release.
- Keep the [public project plan](docs/PLAN.md) current with supported workflows, planned work, dependencies and pending evidence.
- Verify every changed link and example. When behavior changes, update the affected instructions in the same change.

## Technical work

- Keep access to a source, permission to derive knowledge and permission to share the result separate. A missing domain or customer assignment grants no access. Never widen the application's permissions.
- Bind the time, permissions, source revisions and knowledge generation once per independent request. Preserve this decision through output. Check again on each follow-up, later job and restart. Keep delivery restrictions and physical integrity checks separate.
- Keep claims tied to source revisions and permitted contexts. Record conflicting evidence explicitly. Reassess derived statements on the next request after a source changes or is withdrawn. Prevent disclosure through summaries, search results and exports.
- Use application contracts for source identity and access decisions. Keep reusable processing in Shared. Do not require the archive module or grant implicit authority to move original files.

## Error reporting

Apply this rule to new and changed behavior in every Knowledgebase component and delivery path, including the Python interface and results consumed by the CRAFT portal or MCP.

- Use the same opaque operation reference in the outward error and the authorized diagnostic context. It grants no access. Make the safe error category, component, operation, origin, cause, failure chain and exact outward message traceable by that reference. Mark an unresolved cause as unknown. Exclude secrets, user data, protected existence hints, paths and raw exceptions from both. Use only existing authority for recording, retention, transmission and access.
- Give callers, including portal users, a clear account of the operation, impact and safe next step. Identify confirmed partial success, pending effects and whether retry is safe. When the effect is uncertain, reconcile state before retrying. Keep outward responses for hidden and missing objects identical in all access-relevant details.
- With synthetic data, verify the outward message and authorized trace, denied and missing cases, partial or uncertain effects, and diagnostic failure. If diagnostics fail, preserve a safe outward response and indicate any unresolved cause without exposing diagnostic details.

## Work scope and integration

- Before starting or resuming, confirm the approved task, scope and expected evidence. Verify the origin URL, repository ID and visibility against GitHub. Query remote `main` directly and reconcile it with the intended base. Check the current branch, worktree and index. Isolate your work if changes are already in progress. Preserve other contributors' branches, staged changes and test resources.
- Use a focused `codex/` task branch and the confirmed GitHub noreply identity for public commits. Check the staged diff, metadata and destination before committing. Recheck the branch range and pull request text before publishing. With authorization, push the branch and open a draft pull request. Complete review and required checks before merging, respecting branch protection. After integration, query remote `main` directly and verify that it contains the integrated commit. Recheck the worktree and index.
- Record the result, tests, cleanup, remaining limitations and, where applicable, the integrated commit and verified remote revision. Report to the coordinator through an authorized channel using cleared material. Record technical completion, integration and formal acceptance separately.

## Platform requirements

Windows and Linux are equally required targets.

- Avoid unnecessary operating system dependencies. Isolate platform-specific functions behind portable interfaces. Design for four macOS stages in sequence. Start with browser access to an existing installation, then a native desktop client connected to an existing installation, then local installation with all modules, and finally full server operation with background services. Defer macOS implementation and testing until authorized.
- Keep access decisions and source identities independent of local path conventions. For storage changes, check file locking, concurrent writes and recovery on both platforms. Verify that withdrawn knowledge stays unavailable after recovery.
- Define acceptance criteria for both targets and run the relevant tests on each. Record the evidence and results separately for each target. Justify any deviation, describe its impact and specify the follow-up. A skipped or blocked check is not a pass.

## Before submitting

For documentation changes, verify links, status and the worked example against the actual repository. For implementation changes, add reproducible tests for the changed behavior and the cases that must be refused. Record what ran and what could not be verified. Use synthetic examples only. Keep credentials, private paths, real documents and local settings out of commits, logs and examples.

Before a test run, assign a unique run ID and record the baseline on every host and runtime used. Track the files, environments, services and other resources created by that run. Tear down your own disposable resources after use, including on failure or interruption. Compare the final state with the baseline, and record any unresolved residue with its run ID and follow-up. After integration, remove only your own unneeded worktrees and merged task branches with the appropriate permission. Preserve shared resources and other contributors' work.
