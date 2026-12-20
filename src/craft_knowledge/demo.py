"""An executable, fictional workshop lesson. All data stays in memory."""

from .core import Knowledge
from .learning import Learning, Scope
from .store import Store


def example(store, source="service-log", revision="first", *, guard=None, current=None):
    """Use only with a fresh pilot store, under the control of a trusted operator."""
    if store.generation():
        raise ValueError("The example needs an empty store")
    kb = Knowledge(store, guard=guard, current=current)
    original = ("maintenance", "north")
    target = ("maintenance", "south")
    kb.grant("author", *original, "read", "write", "derive", "share")
    kb.grant("editor", *original, "read", "audit", "share")
    kb.grant("editor", *target, "approve", "read", "write")
    kb.grant("reader", *target, "read", "list", "inspect", "run")
    kb.require_pair(*target)
    claim = kb.add("author", *original, "North uses a special valve for frost protection.",
                   source=source, revision=revision, private=False, sensitive=["special"])
    learning = Learning(store, knowledge=kb)
    scope = Scope("author", *original, "training", "fact")
    learning.configure(scope)
    key = learning.observe(scope, "workshop-example", claim,
                           "Check the valve model before applying frost instructions.",
                           term="valve")
    # These explicit decisions emulate two people in this synthetic exercise.
    learning.review(scope, key, "accept")
    shared = learning.propose(scope, key, *target)
    proposal = kb.review("editor", shared)
    if proposal["text"] != "Check the valve model before applying frost instructions.":
        raise ValueError("Unexpected proposal")
    kb.approve("editor", shared, reviewed=True)
    skill = kb.add_skill("editor", shared, "Check frost precautions")
    return kb, claim, shared, skill


def main():
    kb, _, shared, skill = example(Store())
    context = ("reader", "maintenance", "south")
    print(kb.run_skill(*context, skill)["text"])
    kb.withdraw("editor", shared)
    print("Visible lessons after withdrawal:", len(kb.search(*context, "valve")))


if __name__ == "__main__":
    main()
