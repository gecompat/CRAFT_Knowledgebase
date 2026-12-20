# Working on CRAFT Knowledgebase

This repository defines an optional knowledge module. It currently contains documentation only. The following technical rules guide future implementation.

## Documentation

- Write public documentation in English. German user and installation guides may follow separately. Keep translations consistent with the English instructions.
- Keep the [README](README.md) focused on the intended reader, what works today and a first useful step with an observable result. Distinguish proposals from working features. If a runnable feature is added, link to a tested setup guide and include its prerequisites. Do not promise release dates or undocumented integrations.
- Put actionable work in issues, change rationale and verification in pull requests, and durable checks with the feature. Keep approval records, internal plans and run logs out of the README. Use only material cleared for public release.
- Verify every changed link and example. When behavior changes, update the affected instructions in the same change.

## Technical work

- Keep access to a source, permission to derive knowledge and permission to share the result separate. A missing domain or customer assignment grants no access. Never widen the application's permissions.
- Keep claims tied to source revisions and permitted contexts. Record conflicting evidence explicitly. Recheck derived statements when a source changes, loses access or is withdrawn. Prevent disclosure through summaries, search results and exports.
- Use application contracts for source identity and access decisions. Keep reusable processing in Shared. Do not require the archive module or grant implicit authority to move original files.

## Before submitting

For documentation changes, verify links, status and the worked example against the actual repository. When implementation starts, add reproducible tests for the changed behavior and the cases that must be refused. Record what ran and what could not be verified. Use synthetic examples only. Keep credentials, private paths, real documents and local settings out of commits, logs and examples.

Review the staged diff and respect branch protections. Remove your disposable test data, environments and services after use, including on failure. After integration, remove only your own unneeded worktrees and merged task branches with the appropriate permission. Preserve shared resources and other contributors' work.
