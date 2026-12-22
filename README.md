# CRAFT Knowledgebase

How do you share a useful lesson without sharing a confidential case? CRAFT Knowledgebase is a local Python pilot for developers evaluating private suggestions, human review and access to a shared lesson.

## Try it locally

Use Python 3.10 or later with SQLite JSON functions in a disposable virtual environment. From this checkout run the following commands with fictional data only.

```sh
python -m pip install .
python -B -m craft_knowledge.demo
```

The [workshop example](src/craft_knowledge/demo.py) simulates two reviewers in memory. A reader in another workshop can run a lookup without access to the first workshop's repair note. An editor then withdraws the release. You should see both lines.

```text
Check the valve model before applying frost instructions.
Visible lessons after withdrawal: 0
```

## Explore the pilot

- [Review a private suggestion](docs/LEARNING.md) and see what happens after a correction or a learning stop.
- [Share a lesson](docs/ACCESS.md) with an explicit audience and a separate human decision.
- [Save and recover an isolated collection](docs/RECOVERY.md) with an independent record of its latest state.
- [CRAFT](https://github.com/gecompat/CRAFT) hosts the optional portal and MCP tools. Each request binds the reader, permissions and exact source revisions at the start. Withdrawal affects the next request.

The pilot accepts structured observations and uses exact terms for grouping. It does not train a model, contact outside providers or establish that a statement is anonymous. A human must check every release for identifying details. Use only synthetic records.

[Project plan](docs/PLAN.md) · [Contribute](CONTRIBUTING.md) · [Report a security concern](SECURITY.md) · [Apache 2.0 license](LICENSE)
