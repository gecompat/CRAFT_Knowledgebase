# Working on CRAFT Knowledgebase

This repository contains an optional Python knowledge module. Run the synthetic tests in [CONTRIBUTING.md](CONTRIBUTING.md) before submitting code.

## Documentation

- Write public documentation in English. German user and installation guides may follow separately. Keep translations consistent with the English instructions.
- Keep the [README](README.md) focused on the intended reader, what works today and a first useful step with an observable result. Distinguish proposals from working features. If a runnable feature is added, link to a tested setup guide and include its prerequisites. Do not promise release dates or undocumented integrations.
- Put actionable work in issues, change rationale and verification in pull requests, and durable checks with the feature. Keep approval records, internal plans and run logs out of the README. Use only material cleared for public release.
- Verify every changed link and example. When behavior changes, update the affected instructions in the same change.

## Technical work

- Keep access to a source, permission to derive knowledge and permission to share the result separate. A missing domain or customer assignment grants no access. Never widen the application's permissions.
- Bind the time, permissions, source revisions and knowledge generation once per independent request. Preserve this decision through output. Check again on each follow-up, later job and restart. Keep delivery restrictions and physical integrity checks separate.
- Keep claims tied to source revisions and permitted contexts. Record conflicting evidence explicitly. Reassess derived statements on the next request after a source changes or is withdrawn. Prevent disclosure through summaries, search results and exports.
- Use application contracts for source identity and access decisions. Keep reusable processing in Shared. Do not require the archive module or grant implicit authority to move original files.

## Platform requirements

Windows and Linux are equally required targets.

- Avoid unnecessary operating system dependencies. Isolate platform-specific functions behind portable interfaces. Design for future macOS portability now. Full macOS implementation and testing are not yet required.
- Keep access decisions and source identities independent of local path conventions. For storage changes, check file locking, concurrent writes and recovery on both platforms. Verify that withdrawn knowledge stays unavailable after recovery.
- Define acceptance criteria for both targets and run the relevant tests on each. Record the evidence and results separately for each target. Justify any deviation, describe its impact and specify the follow-up. A skipped or blocked check is not a pass.

## Before submitting

For documentation changes, verify links, status and the worked example against the actual repository. When implementation starts, add reproducible tests for the changed behavior and the cases that must be refused. Record what ran and what could not be verified. Use synthetic examples only. Keep credentials, private paths, real documents and local settings out of commits, logs and examples.

Review the staged diff and respect branch protections. Remove your disposable test data, environments and services after use, including on failure. After integration, remove only your own unneeded worktrees and merged task branches with the appropriate permission. Preserve shared resources and other contributors' work.
