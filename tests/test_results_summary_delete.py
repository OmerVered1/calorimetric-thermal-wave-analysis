"""Summary > Delete selected: confirm, hide at once, one Undo, deletes after the delay or on quit."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from results_fakes import FakeLoader  # noqa: E402
from test_results_summary_tab import row  # noqa: E402
from ctwa.ui.results.summary_tab import SummaryTab  # noqa: E402

DELAY = 30
ROWS = [row(i) for i in range(1, 6)]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class Confirm:
    def __init__(self, answer=True):
        self.answer, self.asked = answer, []

    def __call__(self, title, message):
        self.asked.append((title, message))
        return self.answer


@pytest.fixture
def make(qapp):
    made = []

    def _make(answer=True, delay=DELAY):
        loader = FakeLoader(ROWS)
        confirm = Confirm(answer)
        tab = SummaryTab(loader, confirm=confirm, delay_ms=delay)
        tab.resize(1000, 600)
        tab.show()
        made.append(tab)
        return tab, loader, confirm
    yield _make
    for t in made:
        t.close()


def deletes(loader):
    return [c[1] for c in loader.calls if c[0] == "delete"]


def shown(tab):
    return sorted(tab.proxy.shown_ids())


def pick(tab, *ids):
    for i in ids:
        tab.model.set_selected(i, True)


def test_button_enabled_only_with_a_selection(make):
    tab, _, _ = make()
    assert tab.delete_button.text() == "Delete selected"
    assert tab.sel_bar.isHidden() and not tab.delete_button.isEnabled()
    pick(tab, 2)
    assert not tab.sel_bar.isHidden() and tab.delete_button.isEnabled()
    tab.model.clear_selection()
    assert not tab.delete_button.isEnabled()


def test_declined_confirm_does_nothing(make):
    tab, loader, confirm = make(answer=False)
    pick(tab, 1, 2, 3)
    tab.delete_button.click()
    assert len(confirm.asked) == 1 and "3 analyses" in confirm.asked[0][0]
    assert shown(tab) == [1, 2, 3, 4, 5] and tab.pending_ids() == []
    QTest.qWait(DELAY * 3)
    assert deletes(loader) == [] and tab.selected_ids() == [3, 2, 1]


def test_delete_three_hides_then_undo_restores_all_and_sends_none(make):
    tab, loader, _ = make(delay=5000)
    pick(tab, 1, 3, 5)
    tab.delete_button.click()
    assert shown(tab) == [2, 4] and tab.pending_ids() == [1, 3, 5]
    assert tab.undo_bar.texts() == ["Deleted! 3 analyses"]
    assert tab.info_label.text().startswith("Showing 2 of 2")
    tab.undo_bar._entries[1].button.click()          # the one Undo
    assert shown(tab) == [1, 2, 3, 4, 5] and tab.pending_ids() == []
    QTest.qWait(50)
    assert deletes(loader) == []


def test_delete_three_sends_exactly_those_after_the_delay(make):
    tab, loader, _ = make()
    pick(tab, 1, 3, 5)
    tab.delete_button.click()
    assert deletes(loader) == []
    QTest.qWait(DELAY * 4)
    assert sorted(deletes(loader)) == [1, 3, 5]
    assert shown(tab) == [2, 4]
    loader.set_rows([r for r in ROWS if r["id"] in (2, 4)])       # the refresh after the deletes
    assert shown(tab) == [2, 4] and tab.pending_ids() == []


def test_flush_pending_sends_at_once_and_the_results_tab_covers_it(make):
    tab, loader, _ = make(delay=60000)
    pick(tab, 2, 4)
    tab.delete_button.click()
    assert deletes(loader) == []
    tab.flush_pending()
    assert sorted(deletes(loader)) == [2, 4]


def test_results_tab_flushes_summary_deletes(qapp):
    from ctwa.ui.results.results_tab import ResultsTab
    loader = FakeLoader(ROWS)
    rt = ResultsTab(loader)
    try:
        rt.summary._confirm = Confirm(True)
        rt.summary._deletes._delay_ms = 60000
        pick(rt.summary, 1, 2)
        rt.summary.delete_button.click()
        assert rt.has_pending()
        rt.flush_pending()
        assert sorted(deletes(loader)) == [1, 2]
    finally:
        rt.close()


def test_failed_delete_brings_rows_back_with_a_message(make):
    tab, loader, _ = make()
    msgs = []
    tab.message.connect(msgs.append)
    pick(tab, 1)
    tab.delete_button.click()
    QTest.qWait(DELAY * 4)
    token = [t for t in tab._deletes._inflight][0]
    loader.write_failed.emit("delete", token, "other", "boom")
    assert msgs == ["Failed to delete: boom"] and shown(tab) == [1, 2, 3, 4, 5]
