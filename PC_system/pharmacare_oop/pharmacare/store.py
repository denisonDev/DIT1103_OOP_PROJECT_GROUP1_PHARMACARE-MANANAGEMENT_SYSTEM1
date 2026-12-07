"""In-memory data structures (Task 3).

InMemoryStore keeps many objects in a dictionary {primary_key: entity} and offers
add / update / delete / display functions.  The repositories use one store per
table as a cache, so the GUI tables read from memory and PostgreSQL stays the
single source of truth.
"""
from .exceptions import BusinessRuleError


class InMemoryStore:
    """Dictionary-backed collection of entities."""

    def __init__(self):
        self._items = {}                      # dict: pk -> entity

    # ---- CRUD ------------------------------------------------------------
    def add(self, entity):
        if entity.pk is None:
            raise BusinessRuleError("Cannot store a record that has no id yet.")
        if entity.pk in self._items:
            raise BusinessRuleError(f"Record {entity.pk} already exists.")
        self._items[entity.pk] = entity
        return entity

    def update(self, entity):
        if entity.pk not in self._items:
            raise BusinessRuleError(f"Record {entity.pk} does not exist.")
        self._items[entity.pk] = entity
        return entity

    def delete(self, pk):
        try:
            return self._items.pop(pk)
        except KeyError:
            raise BusinessRuleError(f"Record {pk} does not exist.") from None

    def get(self, pk):
        return self._items.get(pk)

    # ---- queries ---------------------------------------------------------
    def all(self):
        """All entities as a list ordered by primary key."""
        return [self._items[k] for k in sorted(self._items)]

    def search(self, text):
        text = (text or "").strip()
        return [e for e in self.all() if not text or e.matches(text)]

    def filter(self, predicate):
        return [e for e in self.all() if predicate(e)]

    def load(self, entities):
        """Replace the whole content (used after reading a table from PostgreSQL)."""
        self._items = {e.pk: e for e in entities}

    def display(self):
        """Human-readable listing, one line per record."""
        return "\n".join(f"{e.pk:>4}  {e.describe()}" for e in self.all()) or "(no records)"

    def __len__(self):
        return len(self._items)

    def __contains__(self, pk):
        return pk in self._items

    def __iter__(self):
        return iter(self.all())
