# CRAFT Knowledgebase

CRAFT Knowledgebase is an optional local Python pilot for developers and operators who want to share a reviewed lesson with a defined audience while keeping the underlying case restricted. It is part of [CRAFT Universe](https://github.com/gecompat/CRAFT#readme).

Use CRAFT's document search to find permitted passages and open the cited pages. Use Knowledgebase when the reusable result is a short statement a person has reviewed for a new audience. For example, a second workshop can look up a frost precaution without access to the first workshop's repair note.

[Try it locally](#try-it-locally) · [How a lesson is shared](#explore-the-pilot) · [Connect to CRAFT](#connect-to-craft)

## Try it locally

Use Python 3.10 or later with SQLite JSON functions. From the root of this checkout, run these commands in a disposable virtual environment. Use `python3` if that is the Python command on your system.

```sh
python -m pip install .
python -B -m craft_knowledge.demo
```

The [workshop example](src/craft_knowledge/demo.py) uses fictional records and an in-memory store. It simulates two people reviewing a suggestion and its release. A reader in the second workshop runs the approved lookup. An editor then withdraws the release. You should see both lines.

```text
Check the valve model before applying frost instructions.
Visible lessons after withdrawal: 0
```

## Explore the pilot

1. **Observe and review privately.** A structured observation tied to a source revision can suggest a lesson in a private scope. A person reviews the suggestion before accepting it for private use. [Private learning guide](docs/LEARNING.md)
2. **Approve a release.** Sharing requires a separate proposal and a human decision for an explicit target audience. The reviewer checks the source, the wording and the risk of identifying the original case. Target readers can retrieve the approved statement under their own grant. [Access and review guide](docs/ACCESS.md#review-and-withdrawal)
3. **Recheck on lookup.** Each request uses its own permission and source revision decisions. A release needs a valid origin. Withdrawing the release or invalidating its source revision blocks subsequent lookups. Copies already delivered remain outside the pilot's control. [Recovery guide](docs/RECOVERY.md)

Reading a source, deriving a lesson and sharing it are separate permissions. Grants apply to an explicit context, and a previous result or lookup ID confers no access.

## Connect to CRAFT

The standalone example runs with the Python package. In a configured synthetic CRAFT pilot, an operator can connect a prepared Knowledgebase store. The CRAFT portal and the `craft-universe` Model Context Protocol (MCP) server can then expose permitted statements and lookup skills. Both use CRAFT's request access rules. [Optional integration guide](https://github.com/gecompat/CRAFT/blob/main/docs/KNOWLEDGE.md#connect-a-prepared-pilot)

The public pilot groups structured observations by exact terms and supports reviewed releases and scoped lookups. Use synthetic data only. Model training, external provider calls and automatic anonymization are outside the pilot's scope. Human review is required for every release.

[Project plan](docs/PLAN.md) · [Contribute](CONTRIBUTING.md) · [Report a security concern](SECURITY.md) · [Apache 2.0 license](LICENSE)
