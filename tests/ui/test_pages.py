"""Behaviour of the shared table and the pages built on it."""

from __future__ import annotations

import csv
from datetime import date

from PySide6.QtWidgets import QPushButton

from dockvit.desktop.pages.activity_logs import LogsPage
from dockvit.desktop.pages.requests import RequestsPage
from dockvit.desktop.theme import build_stylesheet
from dockvit.desktop.widgets.data_table import Cell, Column, DataTable
from dockvit.models.provisioning_job import ActivityLogEntry
from dockvit.models.request import ContainerRequest


def _requests(count: int) -> list[ContainerRequest]:
    return [
        ContainerRequest(
            id=f"req-{i}",
            employee_id=str(50000 + i),
            full_name=f"Person {i:02}",
            institutional_email=f"p{i}@example.com",
            purpose_of_usage="testing",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 2, 1),
        )
        for i in range(count)
    ]


def test_stylesheet_resolves_every_token() -> None:
    assert "$" not in build_stylesheet()


def test_sorting_covers_all_pages_and_keeps_missing_values_last(qtbot) -> None:
    table = DataTable([Column("N", sort_key=lambda n: n[0])], lambda n: [Cell(str(n[0]))], page_size=2)
    qtbot.addWidget(table)
    table.set_rows([(3,), (None,), (1,), (2,)])
    header = table.horizontalHeader()
    header.sectionClicked.emit(0)
    assert table.visible_rows == [(1,), (2,)]
    header.sectionClicked.emit(0)
    assert table.visible_rows == [(3,), (2,)]
    table.go_to_page(2)
    assert table.visible_rows == [(1,), (None,)]


def test_flexible_column_stays_readable_in_a_narrow_table(qtbot) -> None:
    table = DataTable([Column("Name"), Column("Other", 300)], lambda _row: [Cell("a"), Cell("b")])
    qtbot.addWidget(table)
    table.show()
    for width, readable in ((320, 150), (900, 500), (320, 150)):
        table.resize(width, 200)
        assert table.columnWidth(0) >= readable


def test_action_button_belongs_to_its_row_after_sorting(qtbot) -> None:
    page = RequestsPage()
    qtbot.addWidget(page)
    page.set_requests(_requests(3))
    header = page.table.horizontalHeader()
    header.sectionClicked.emit(0)
    header.sectionClicked.emit(0)
    buttons = page.table.cellWidget(0, 7).findChildren(QPushButton)
    allocate = next(b for b in buttons if b.text() == "Allocate")
    with qtbot.waitSignal(page.allocate_requested) as signal:
        allocate.click()
    assert page.table.item(0, 0).text() == "Person 02"
    assert signal.args[0].id == "req-2"


def test_background_refresh_keeps_the_current_page(qtbot) -> None:
    page = RequestsPage()
    qtbot.addWidget(page)
    page.set_requests(_requests(20))
    page.table.go_to_page(2)
    page.set_requests(_requests(20))
    assert page.table.page == 2
    page.search_input.setText("Person")
    assert page.table.page == 1
    page.table.go_to_page(2)
    page.set_requests(_requests(3))
    assert page.table.page == 1


def test_log_export_writes_every_filtered_entry(qtbot, tmp_path) -> None:
    page = LogsPage()
    qtbot.addWidget(page)
    page.set_logs(
        [
            ActivityLogEntry(id=str(i), action="job_failed", entity_type="job", severity="error" if i else "info")
            for i in range(31)
        ]
    )
    page.severity_filter.set_current("error")
    target = tmp_path / "log.csv"
    with qtbot.waitSignal(page.export_finished) as signal:
        page.export_csv(str(target))
    rows = list(csv.reader(target.open(encoding="utf-8")))
    assert len(rows) == 31  # header plus 30 errors, more than one page
    assert signal.args[1] == "success"
    with qtbot.waitSignal(page.export_finished) as signal:
        page.export_csv(str(tmp_path / "missing" / "log.csv"))
    assert signal.args[1] == "error"
