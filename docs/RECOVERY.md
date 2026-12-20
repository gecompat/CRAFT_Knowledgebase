# Recover a local collection

The default `Store()` holds data in memory only. For a small synthetic exercise,
use two separate SQLite files on a local filesystem with reliable locking,
rollback journals and atomic multi-file commits. Use a protected directory for
each file. The second file, the witness, holds the current collection ID,
generation and content digest. Every committed change advances both files.
Reads check the witness and refuse an older copy. Keep the live witness and
the export key outside the data being restored.

## Try a recovery

After [installation](../README.md#try-it-locally), run this example in Python.
All files are temporary. The example uses an in-memory key and simulates loss
of the collection by restoring into a fresh path.

```python
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from craft_knowledge.demo import example
from craft_knowledge.store import Store
from craft_knowledge.core import Knowledge

with TemporaryDirectory() as folder:
    root = Path(folder)
    live = root / "witness.sqlite"
    store = Store.create(root / "source.sqlite", live)
    kb, original, shared, skill = example(store)
    key = os.urandom(32)
    previous = store.export(key)
    kb.withdraw("editor", shared)
    latest = store.export(key)
    target = root / "new.sqlite"
    try:
        Store.restore(target, live, previous, key)
    except PermissionError:
        assert not target.exists()
    else:
        raise AssertionError("A withdrawn lesson could return")
    Store.restore(target, live, latest, key)
    restored = Store.open(target, live)
    assert Knowledge(restored).search("reader", "maintenance", "south", "valve") == []
```

## Operating limits

Only trusted code may access the store and its files. The full state includes
private observations, grants, recordings and release history. SQLite files are
**not encrypted** by this module. Restrict access to the directories, backups
and process. The export uses authenticated encryption with an operator-supplied
key. Do not retain obsolete exports or keys after the exercise.

The pilot keeps at most 16 MiB of JSON state and rewrites it per transaction.
A change invalidates previous exports, even if it only changes policy. A cleanup
that leaves the state unchanged preserves the latest export. Quiesce
writers, export the latest generation, keep one active copy and verify external
rights and original revisions again before reopening access. A missing witness
or mismatched state blocks recovery. If every copy including the witness is
rolled back together, the module cannot detect it. This exercise cannot
recover from the loss of the witness or prove full host recovery.

Logical deletion removes data from the active state. It cannot wipe filesystem
history, previously delivered responses or independent copies. Dispose of the
isolated test storage after use. Never put the data, witness, exports or keys
in a repository.
