"""The delete-with-Undo machinery of the History and Summary pages (each page owns one).

`queue(ids)` hides the rows at once (they join `pending`) and starts one Undo toast; Undo puts them back
and sends nothing; when the window ends (or `flush()` runs, which the app calls on quit) each id goes to
`loader.apply_delete`. A delete ends only by its own token-matched write_done / write_failed; the loader's
read-error `failed` never does. After a write_done the row stays hidden until a refresh no longer lists it."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, Signal

from ctwa.ui.results.undo_bar import UndoBar

__all__ = ["PendingDeletes"]


class PendingDeletes(QObject):
    changed = Signal(int)               # an id was un-done (back in the list)
    failed = Signal(int, str, str)      # id, kind, message

    def __init__(self, loader, delay_ms: int = 6000, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._loader = loader
        self._delay_ms = delay_ms
        self.pending: set = set()                    # hidden by a delete in progress
        self.undo_bar = UndoBar()
        self.undo_bar.undone.connect(self._on_undone)
        self.undo_bar.expired.connect(self._send)
        self._sent: Dict[Any, Any] = {}              # id -> token (None while apply_delete is running)
        self._inflight: Dict[Any, Any] = {}          # token -> id
        self._done_seen: Dict[Any, int] = {}         # id -> refreshes that still listed it after write_done
        self._calling: Optional[Any] = None
        self._early: Optional[Any] = None
        loader.write_done.connect(self._on_write_done)
        loader.write_failed.connect(self._on_write_failed)

    def queue(self, ids: List[int]) -> List[int]:
        """Hide `ids` and start one Undo toast for them; returns the ids actually queued."""
        ids = [i for i in dict.fromkeys(ids) if i not in self.pending]
        if not ids:
            return []
        self.pending.update(ids)
        self.undo_bar.add_many(ids, self._delay_ms)
        return ids

    def flush(self) -> None:
        """Send every delete still waiting out its Undo window, now."""
        self.undo_bar.flush()

    def prune(self, present) -> None:
        """Call on fresh rows; `present` holds the ids the database still lists."""
        for id in list(self.pending):
            if id not in present:                    # gone (deleted, or removed elsewhere)
                self.pending.discard(id)
                self.undo_bar.discard(id)            # nothing left to undo or send
                self._sent.pop(id, None)
                self._done_seen.pop(id, None)
            elif id in self._done_seen:              # deleted, yet a refresh still lists it
                self._done_seen[id] += 1
                if self._done_seen[id] >= 2:         # the second one is surely after the delete: show it
                    self.pending.discard(id)
                    self._sent.pop(id, None)
                    del self._done_seen[id]

    def _on_undone(self, id: int) -> None:
        self.pending.discard(id)
        self.changed.emit(id)

    def _send(self, id: int) -> None:
        if id in self._sent:                         # never twice
            return
        self._sent[id] = None
        self._calling, self._early = id, None
        try:
            token = self._loader.apply_delete(id)
        finally:
            self._calling = None
        if self._early is not None:                  # failed before the token came back; already settled
            self._early = None
            return
        self._sent[id] = token
        self._inflight[token] = id

    def _on_write_done(self, op: str, token: int, _result) -> None:
        id = self._inflight.pop(token, None) if op == "delete" else None
        if id is None:
            return
        self._sent.pop(id, None)
        self._done_seen[id] = 0                      # stays hidden until a refresh no longer lists it

    def _on_write_failed(self, op: str, token: int, kind: str, msg: str) -> None:
        if op != "delete":
            return
        id = self._inflight.pop(token, None)
        if id is None and self._calling is not None and self._sent.get(self._calling, 0) is None:
            id, self._early = self._calling, self._calling     # the loader failed inside apply_delete
        if id is None:
            return
        self._sent.pop(id, None)
        self.pending.discard(id)
        self.failed.emit(id, kind, msg)
