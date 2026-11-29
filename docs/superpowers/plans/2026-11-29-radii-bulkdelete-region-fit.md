# Radius Dropdowns, Summary Bulk Delete, Region Y-Fit — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Three changes from Omer, 29 Nov 2026 (question tool answers):
1. r₁ and r₂ become preset dropdowns, as devices and gas are: **dropdowns only**, nothing auto-fills from the device.
2. Results › Summary gets **Delete selected** for several analyses at once, with a confirm and an Undo.
3. The ② Region chart is **scaled like the Results chart**: each y axis fits the data that is visible, not the whole run's span.

**Context:**
- **Radii:** Omer saved 8 drop-calorimeter analyses with the C80 default radii (6.72 / 14.86) instead of 3.6 / 9.5; the database rows have been fixed directly. Radius pairs in the database: (3.6, 9.5) ×204 with the Drop Calorimeter, (6.72, 14.86) ×52 with the C80, plus (5.61, 9.94), (5.6, 9.94).
- **Bulk delete:** delete today exists only one row at a time in History (`ctwa/ui/results/history_tab.py`: confirm box, row hidden at once, Undo toast, then `loader.apply_delete`).
- **Region scaling:** ② uses `vb.autoRange()` / `_vb2.autoRange()` over the whole run, so the response's slow drift and start-up transient make the waves look flat. One test screenshot showed a response axis of 60–230 for data spanning about 125–155. ③/④ already fit y to the region (`_fit_y`).

## Global Constraints
- **Branch:** `desktop-analysis`. Commit per task; message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No push. Never add stray `* 2.*` copies. No subagents. Nothing left running when done.
- **Untouchable:** `ctwa/analysis/` maths, the saved row, `ctwa/instruments/`, the run-header format.
- **Exact strings:** `Fill in new…` (existing `FILL_IN_NEW`), button `Delete selected`.
- **Tests:** only the touched area's (`tests/test_details_form.py`, `tests/test_experiment_details_ui.py`, `tests/test_analysis_tab.py`, `tests/test_save_panel.py`, the Summary tests (`grep -l SummaryTab tests/*.py`), `tests/test_main_window_tabs.py`). Python 3.9, `QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m pytest <files> -q`.

## Review Focus
1. A radius typed as `9,5` or `9.5 mm` gives 9.5; junk refuses Analyze through the existing radii check, and doesn't crash. Pinned in Task 1.
2. A radius from the run header (e.g. 3.6) that isn't in the presets is still shown and used. Pinned in Task 1.
3. Bulk delete of 3 rows, then Undo, deletes none. Without Undo, exactly those 3 `apply_delete` calls happen. Closing the app during the Undo window sends them (as History does). Pinned in Task 2.
4. A manual y-zoom on one axis is kept until the time range changes. Zooming time refits both axes to what's visible. Pinned in Task 3.
5. Smoothed curves (when shown) are what ② fits to. Pinned in Task 3.

---

### Task 1: r₁ / r₂ preset dropdowns
**Files:** `ctwa/ui/details_form.py`, `ctwa/ui/analysis_settings.py`, `ctwa/app.py` (preset wiring: `_refresh_detail_presets`, the save panel / analysis settings refresh on `rows_changed`), and tests.
- **Presets for `r1_mm` / `r2_mm`:**
  - distinct values from the results database rows (`results_loader.rows()`, rounded to 2 decimals, formatted `%g`), most frequent first;
  - then the defaults `6.72` / `14.86`;
  - then values typed before (`remember` / `remembered`, keys `experiment/presets/r1_mm`, `…/r2_mm`), de-duplicated;
  - `Fill in new…` last.
- **Run details form and New dialog:** r₁ and r₂ become `PresetCombo`s; values stay strings in the details dict.
- **Analysis settings:** replace `r1_spin` / `r2_spin` with an editable preset combo class (e.g. `RadiusCombo(PresetCombo)`). Keep the attribute names `r1_spin` / `r2_spin` and the API the code and tests use: `value() -> float` (parse with `ctwa.experiment_details.parse_number`; NaN when it isn't a number), `setValue(float)`, and a `valueChanged(float)` signal so the existing "settings changed" logic and the r₂ > r₁ validity check still work. Show the ` mm` unit as a suffix label beside it.
- [ ] Tests:
  - the presets order (fake rows with 3.6 ×3, 5.61 ×1 → `3.6, 5.61, 6.72, …`);
  - `Fill in new…` last;
  - `setValue(3.6)` shows `3.6`;
  - typing `9,5` gives 9.5;
  - junk makes the settings invalid and Analyze disabled;
  - a header value outside the presets is kept;
  - existing analysis-tab and settings tests stay green.
- [ ] Commit.

### Task 2: Summary › Delete selected
**Files:** the Summary tab module (`ctwa/ui/results/summary_tab.py`) and tests.
- Use the Summary's existing row selection. If it has none, add multi-row selection (extended selection on the table).
- A `Delete selected` button, enabled when ≥ 1 row is selected. Confirm with the same box style as History (`_delete_box` / `_ask_delete` in `history_tab.py`, reused, not copied), worded for N analyses.
- Reuse History's pending-delete-with-Undo machinery so the behaviour is identical: rows hide at once, one Undo restores all of them, and the deletes go out after the delay or on quit (`flush_pending`, which `MainWindow.closeEvent` already calls). Share it, don't fork it: lift it into a small shared helper if it lives inside the History class.
- [ ] Tests: the button's enabled state; confirm declined → nothing happens; delete 3 → hidden → Undo → all back, no `apply_delete`; delete 3 → delay passes → three `apply_delete` calls with the right ids; quitting flushes.
- [ ] Commit.

### Task 3: ② Region fits y to what is visible
**Files:** `ctwa/ui/analysis_tab.py`, tests in `tests/test_analysis_tab.py`.
- Replace the whole-run `autoRange()` for y on ② with the existing `_fit_y` per axis over the current x view. It runs:
  - on entering ②;
  - after a run loads;
  - when the drawn curves change (smoothed arrives or is toggled);
  - whenever the **x range** changes on ② (zoom or pan in time).
- A y-only change from an axis wheel or drag doesn't trigger a refit.
- The x range on entering ② is still the whole run.
- Keep the dual-axis `YZoomLink` consistent: after a programmatic fit it re-learns the map, as it already does for other programmatic changes.
- [ ] Tests:
  - on ②, each axis's y range spans the visible data with at most ~10 % padding (assert like the Peaks test);
  - after `setXRange` to a sub-window, both axes refit to that window's data;
  - a right-axis-only wheel keeps its range until the x range changes;
  - with smoothed curves drawn, the fit uses them.
- [ ] Commit.
