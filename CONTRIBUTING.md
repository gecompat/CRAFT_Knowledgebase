# Contributing to CRAFT Knowledgebase

Start with the [workshop example](README.md#try-it-locally). A useful proposal distinguishes the fictional source, the person who may read it and the audience for the derived lesson.

Describe what should happen when the source changes or access is withdrawn. After installation, run `python -m pip check` and `python -B -m unittest discover -s tests` from the checkout. Include both allowed and denied cases with synthetic records. Remove the disposable environment after testing.

## Propose a change

1. Check [existing issues](https://github.com/gecompat/CRAFT_Knowledgebase/issues) for related work. Use a public issue for ordinary questions or proposals. Follow [SECURITY.md](SECURITY.md) for anything sensitive.
2. Read the [technical and documentation rules](AGENTS.md). Use a focused branch, write in English and use fictional data. Keep credentials, private paths, raw logs and real documents out of the entire submission, including commit metadata.
3. Review the diff, follow the changed links and try any runnable examples. Open a pull request describing the user-visible effect, checks performed and remaining limitations.

Only submit material you have the right to contribute under the [Apache License 2.0](LICENSE). Identify third-party sources and their terms before proposing their inclusion.
