"""Main desktop window and first working calculation screens."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from datetime import date, datetime
import csv
import json
import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QDialog,
    QDialogButtonBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QInputDialog,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from opentradekit import (
    DecimalSupplierQuote, calculate_landed_cost_decimal, compare_suppliers_decimal,
    get_incoterm, list_incoterms, load_supplier_quotes_csv, load_supplier_quotes_excel,
    export_trade_document_pdf,
)
from opentradekit.database import LocalStore
from opentradekit.history_export import export_history_csv, export_history_excel
from opentradekit.shipment import ShipmentCharge, ShipmentLine, allocate_shipment_charges
from opentradekit.trade_documents import TradeDocument, TradeParty, TradeLineItem, export_trade_document_csv, export_trade_document_json


APP_STYLE = """
QMainWindow, QWidget { background: #f5f7fa; color: #172033; font-family: -apple-system, "Segoe UI", sans-serif; font-size: 13px; }
QListWidget { background: #111c2e; color: #dce5f2; border: 0; padding: 14px 8px; min-width: 190px; }
QListWidget::item { padding: 12px 14px; border-radius: 7px; margin: 3px 2px; }
QListWidget::item:selected { background: #263b59; color: white; }
QLabel#pageTitle { font-size: 25px; font-weight: 700; color: #152238; }
QLabel#muted { color: #68758a; }
QFrame#panel { background: white; border: 1px solid #e3e8ef; border-radius: 12px; }
QLineEdit, QDoubleSpinBox { background: white; border: 1px solid #d8e0ea; border-radius: 6px; padding: 8px; min-height: 20px; }
QPushButton { background: #1769e0; color: white; border: 0; border-radius: 7px; padding: 10px 18px; font-weight: 600; }
QPushButton:hover { background: #0e57c4; }
QTableWidget { background: white; border: 1px solid #e3e8ef; border-radius: 8px; gridline-color: #edf0f4; }
QHeaderView::section { background: #f0f3f7; border: 0; padding: 8px; font-weight: 600; }
"""


def money_input(value: float = 0) -> QDoubleSpinBox:
    field = QDoubleSpinBox()
    field.setRange(0, 999_999_999_999)
    field.setDecimals(2)
    field.setSingleStep(100)
    field.setValue(value)
    field.setGroupSeparatorShown(True)
    return field


def panel() -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(14)
    return frame, layout


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("OpenTradeKit")
        self.resize(1180, 760)
        self.setMinimumSize(940, 640)
        self.setStyleSheet(APP_STYLE)
        data_directory = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
        self.store = LocalStore(data_directory / 'opentradekit.sqlite3')
        self.loaded_calculation_id: int | None = None

        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.navigation = QListWidget()
        self.navigation.addItems([
            "Overview",
            "Import Cost",
            "Supplier Comparison",
            "Shipments",
            "Trade Documents",
            "Incoterms",
            "Settings",
        ])
        self.navigation.setCurrentRow(1)
        root_layout.addWidget(self.navigation)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._overview_page())
        self.pages.addWidget(self._landed_cost_page())
        self.pages.addWidget(self._supplier_page())
        self.pages.addWidget(self._shipment_page())
        self.pages.addWidget(self._trade_documents_page())
        self.pages.addWidget(self._incoterms_page())
        self.pages.addWidget(self._settings_page())
        root_layout.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)

    def _page_shell(self, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 30, 34, 30)
        layout.setSpacing(18)
        heading = QLabel(title)
        heading.setObjectName("pageTitle")
        description = QLabel(subtitle)
        description.setObjectName("muted")
        layout.addWidget(heading)
        layout.addWidget(description)
        return page, layout

    def _placeholder_page(self, title: str, subtitle: str) -> QWidget:
        page, layout = self._page_shell(title, subtitle)
        card, card_layout = panel()
        note = QLabel("This section is planned for a later development stage.")
        note.setObjectName("muted")
        card_layout.addWidget(note)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _shipment_page(self) -> QWidget:
        page, layout = self._page_shell("Shipment Cost Allocation", "Allocate shared charges by value, quantity, weight, volume or equally.")
        card, card_layout = panel()
        self.shipment_lines = QTableWidget(3, 5)
        self.shipment_lines.setHorizontalHeaderLabels(["Goods line", "Quantity", "Goods value", "Weight kg", "Volume m3"])
        self.shipment_lines.verticalHeader().setVisible(False)
        for row in range(3):
            vals = ["Line " + str(row + 1), "1", "0", "0", "0"]
            for col, value in enumerate(vals):
                self.shipment_lines.setItem(row, col, QTableWidgetItem(value))
        card_layout.addWidget(self.shipment_lines)
        add_line = QPushButton("Add goods line")
        add_line.clicked.connect(self._add_shipment_line)
        card_layout.addWidget(add_line, alignment=Qt.AlignmentFlag.AlignLeft)
        card_layout.addWidget(QLabel("Shared charges — enter all amounts in the same currency"))
        self.shipment_charges = QTableWidget(2, 3)
        self.shipment_charges.setHorizontalHeaderLabels(["Charge", "Amount", "Basis"])
        self.shipment_charges.verticalHeader().setVisible(False)
        for row, name in enumerate(["Freight", "Insurance"]):
            self.shipment_charges.setItem(row, 0, QTableWidgetItem(name))
            self.shipment_charges.setItem(row, 1, QTableWidgetItem("0"))
            combo = QComboBox()
            combo.addItems(["value", "equal", "quantity", "weight", "volume"])
            self.shipment_charges.setCellWidget(row, 2, combo)
        card_layout.addWidget(self.shipment_charges)
        add_charge = QPushButton("Add charge")
        add_charge.clicked.connect(self._add_shipment_charge)
        card_layout.addWidget(add_charge, alignment=Qt.AlignmentFlag.AlignLeft)
        calculate = QPushButton("Allocate costs")
        calculate.clicked.connect(self._calculate_shipment_allocation)
        card_layout.addWidget(calculate, alignment=Qt.AlignmentFlag.AlignLeft)
        self.shipment_results = QTableWidget(0, 3)
        self.shipment_results.setHorizontalHeaderLabels(["Goods line", "Charge breakdown", "Total allocated"])
        self.shipment_results.verticalHeader().setVisible(False)
        card_layout.addWidget(self.shipment_results)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _add_shipment_line(self) -> None:
        row = self.shipment_lines.rowCount()
        self.shipment_lines.insertRow(row)
        for col, value in enumerate(["Line " + str(row + 1), "1", "0", "0", "0"]):
            self.shipment_lines.setItem(row, col, QTableWidgetItem(value))

    def _add_shipment_charge(self) -> None:
        row = self.shipment_charges.rowCount()
        self.shipment_charges.insertRow(row)
        self.shipment_charges.setItem(row, 0, QTableWidgetItem("Charge " + str(row + 1)))
        self.shipment_charges.setItem(row, 1, QTableWidgetItem("0"))
        combo = QComboBox()
        combo.addItems(["value", "equal", "quantity", "weight", "volume"])
        self.shipment_charges.setCellWidget(row, 2, combo)

    def _calculate_shipment_allocation(self) -> None:
        try:
            lines = []
            for row in range(self.shipment_lines.rowCount()):
                vals = []
                for col in range(5):
                    item = self.shipment_lines.item(row, col)
                    vals.append(item.text().strip() if item else "")
                if any(vals):
                    lines.append(ShipmentLine(vals[0], vals[1], vals[2], vals[3], vals[4]))
            charges = []
            for row in range(self.shipment_charges.rowCount()):
                name_item = self.shipment_charges.item(row, 0)
                amount_item = self.shipment_charges.item(row, 1)
                name = name_item.text().strip() if name_item else ""
                amount = amount_item.text().strip() if amount_item else ""
                if name or amount:
                    combo = self.shipment_charges.cellWidget(row, 2)
                    charges.append(ShipmentCharge(name, amount, combo.currentText()))
            results = allocate_shipment_charges(lines, charges)
        except (ValueError, InvalidOperation) as exc:
            QMessageBox.warning(self, "Allocation failed", str(exc))
            return
        self.shipment_results.setRowCount(len(results))
        for row, result in enumerate(results):
            breakdown = "; ".join(name + ": " + format(amount, ",.2f") for name, amount in result.allocations)
            for col, value in enumerate([result.line_id, breakdown or "—", format(result.total, ",.2f")]):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.shipment_results.setItem(row, col, item)

    def _trade_documents_page(self) -> QWidget:
        page, layout = self._page_shell("Trade Documents", "Prepare commercial invoices, proforma invoices and packing lists; export to PDF, CSV or JSON.")
        parties, parties_layout = panel()
        form = QFormLayout()
        self.doc_type = QComboBox()
        self.doc_type.addItem("Commercial invoice", "commercial_invoice")
        self.doc_type.addItem("Proforma invoice", "proforma_invoice")
        self.doc_type.addItem("Packing list", "packing_list")
        self.doc_number = QLineEdit("INV-001")
        self.doc_currency = QLineEdit("USD")
        self.doc_currency.setMaxLength(3)
        self.seller_name = QLineEdit()
        self.seller_address = QLineEdit()
        self.seller_country = QLineEdit()
        self.seller_tax_id = QLineEdit()
        self.buyer_name = QLineEdit()
        self.buyer_address = QLineEdit()
        self.buyer_country = QLineEdit()
        self.buyer_tax_id = QLineEdit()
        form.addRow("Document type", self.doc_type)
        form.addRow("Document number", self.doc_number)
        form.addRow("Currency", self.doc_currency)
        form.addRow("Seller name", self.seller_name)
        form.addRow("Seller address", self.seller_address)
        form.addRow("Seller country", self.seller_country)
        form.addRow("Seller tax ID", self.seller_tax_id)
        form.addRow("Buyer name", self.buyer_name)
        form.addRow("Buyer address", self.buyer_address)
        form.addRow("Buyer country", self.buyer_country)
        form.addRow("Buyer tax ID", self.buyer_tax_id)
        parties_layout.addLayout(form)
        layout.addWidget(parties)
        items_card, items_layout = panel()
        items_layout.addWidget(QLabel("Goods / packages"))
        self.doc_items = QTableWidget(1, 9)
        self.doc_items.setHorizontalHeaderLabels(["Description", "Quantity", "Unit", "Unit price", "HS code", "Origin", "Packages", "Net kg", "Gross kg"])
        self.doc_items.verticalHeader().setVisible(False)
        for col, value in enumerate(["Goods", "1", "pcs", "0", "", "", "1", "", ""]):
            self.doc_items.setItem(0, col, QTableWidgetItem(value))
        items_layout.addWidget(self.doc_items)
        add_item = QPushButton("Add line item")
        add_item.clicked.connect(self._add_document_item)
        items_layout.addWidget(add_item, alignment=Qt.AlignmentFlag.AlignLeft)
        self.doc_incoterm = QLineEdit()
        self.doc_place = QLineEdit()
        self.doc_payment = QLineEdit()
        self.doc_reference = QLineEdit()
        self.doc_notes = QLineEdit()
        self.doc_font_path = QLineEdit()
        self.doc_font_path.setPlaceholderText("Optional .ttf font for Cyrillic and other scripts")
        font_row = QHBoxLayout()
        font_row.addWidget(self.doc_font_path)
        choose_font = QPushButton("Browse…")
        choose_font.clicked.connect(self._choose_document_font)
        font_row.addWidget(choose_font)
        extra = QFormLayout()
        extra.addRow("Incoterm (optional)", self.doc_incoterm)
        extra.addRow("Named place", self.doc_place)
        extra.addRow("Payment terms", self.doc_payment)
        extra.addRow("Shipment reference", self.doc_reference)
        extra.addRow("Notes", self.doc_notes)
        extra.addRow("PDF font", font_row)
        items_layout.addLayout(extra)
        export_row = QHBoxLayout()
        export_csv = QPushButton("Export CSV")
        export_csv.clicked.connect(lambda: self._export_trade_document("csv"))
        export_json = QPushButton("Export JSON")
        export_json.clicked.connect(lambda: self._export_trade_document("json"))
        export_pdf = QPushButton("Export PDF")
        export_pdf.clicked.connect(lambda: self._export_trade_document("pdf"))
        export_row.addWidget(export_csv)
        export_row.addWidget(export_json)
        export_row.addWidget(export_pdf)
        items_layout.addLayout(export_row)
        layout.addWidget(items_card)
        layout.addStretch()
        return page

    def _choose_document_font(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select a TrueType font", "", "TrueType fonts (*.ttf)"
        )
        if file_path:
            self.doc_font_path.setText(file_path)

    def _add_document_item(self) -> None:
        row = self.doc_items.rowCount()
        self.doc_items.insertRow(row)
        for col, value in enumerate(["Goods", "1", "pcs", "0", "", "", "1", "", ""]):
            self.doc_items.setItem(row, col, QTableWidgetItem(value))

    def _export_trade_document(self, file_format: str) -> None:
        try:
            document_type = self.doc_type.currentData()
            items = []
            for row in range(self.doc_items.rowCount()):
                vals = []
                for col in range(9):
                    item = self.doc_items.item(row, col)
                    vals.append(item.text().strip() if item else "")
                if not vals[0] and not any(vals[1:]):
                    continue
                price = "0" if document_type == "packing_list" else vals[3]
                items.append(TradeLineItem(
                    description=vals[0], quantity=vals[1], unit=vals[2],
                    unit_price=price, hs_code=vals[4] or None,
                    country_of_origin=vals[5] or None,
                    packages=int(vals[6]) if vals[6] else None,
                    net_weight_kg=vals[7] or None,
                    gross_weight_kg=vals[8] or None,
                ))
            document = TradeDocument(
                document_type=document_type,
                document_number=self.doc_number.text().strip(),
                issue_date=date.today(),
                seller=TradeParty(self.seller_name.text().strip(), self.seller_address.text().strip(), self.seller_country.text().strip(), self.seller_tax_id.text().strip() or None),
                buyer=TradeParty(self.buyer_name.text().strip(), self.buyer_address.text().strip(), self.buyer_country.text().strip(), self.buyer_tax_id.text().strip() or None),
                currency=self.doc_currency.text().strip().upper(),
                items=tuple(items),
                incoterm_code=self.doc_incoterm.text().strip() or None,
                named_place=self.doc_place.text().strip() or None,
                payment_terms=self.doc_payment.text().strip() or None,
                shipment_reference=self.doc_reference.text().strip() or None,
                notes=self.doc_notes.text().strip() or None,
            )
        except (ValueError, InvalidOperation) as exc:
            QMessageBox.warning(self, "Document data is incomplete", str(exc))
            return
        default_name = self.doc_number.text().strip() or "trade-document"
        extension = {"csv": ".csv", "json": ".json", "pdf": ".pdf"}[file_format]
        file_filter = {
            "csv": "CSV files (*.csv)",
            "json": "JSON files (*.json)",
            "pdf": "PDF files (*.pdf)",
        }[file_format]
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export trade document", default_name + extension, file_filter,
        )
        if not file_path:
            return
        try:
            if file_format == "csv":
                export_trade_document_csv(document, file_path)
            elif file_format == "json":
                export_trade_document_json(document, file_path)
            else:
                font_path = self.doc_font_path.text().strip() or None
                export_trade_document_pdf(document, file_path, font_path=font_path)
            QMessageBox.information(self, "Export complete", "Trade document was exported.")
        except (OSError, ValueError, ImportError) as exc:
            QMessageBox.warning(self, "Export failed", str(exc))

    def _incoterms_page(self) -> QWidget:
        page, layout = self._page_shell(
            "Incoterms 2020",
            "Compare delivery responsibilities, cost allocation and transfer of risk. Use a named place or port in the sales contract.",
        )
        card, card_layout = panel()
        filters = QHBoxLayout()
        self.incoterm_filter = QComboBox()
        self.incoterm_filter.addItem("All 11 rules", "all")
        self.incoterm_filter.addItem("Any mode of transport (7)", "any")
        self.incoterm_filter.addItem("Sea and inland waterway (4)", "sea")
        self.incoterm_filter.currentIndexChanged.connect(self._refresh_incoterms)
        filters.addWidget(QLabel("Transport:"))
        filters.addWidget(self.incoterm_filter)
        filters.addStretch()
        card_layout.addLayout(filters)

        self.incoterm_list = QListWidget()
        self.incoterm_list.setMaximumHeight(190)
        self.incoterm_list.currentRowChanged.connect(self._show_incoterm_details)
        card_layout.addWidget(self.incoterm_list)

        self.incoterm_detail_title = QLabel("Select an Incoterms rule")
        self.incoterm_detail_title.setStyleSheet("font-size: 18px; font-weight: 700;")
        card_layout.addWidget(self.incoterm_detail_title)
        self.incoterm_detail = QLabel("The rule summary will appear here.")
        self.incoterm_detail.setWordWrap(True)
        self.incoterm_detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card_layout.addWidget(self.incoterm_detail)
        layout.addWidget(card)

        note = QLabel(
            "Reference only: this is a simplified operational summary, not the official ICC text or legal advice. "
            "The selected rule must include an exact named place or port. Incoterms do not determine ownership or payment terms."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #64748b;")
        layout.addWidget(note)
        layout.addStretch()
        self._refresh_incoterms()
        return page

    def _refresh_incoterms(self, *_args) -> None:
        if not hasattr(self, "incoterm_list"):
            return
        selected_code = None
        current = self.incoterm_list.currentItem()
        if current is not None:
            selected_code = current.data(Qt.ItemDataRole.UserRole)
        mode = self.incoterm_filter.currentData()
        rules = list_incoterms() if mode == "all" else list_incoterms(transport=mode)
        self.incoterm_list.clear()
        selected_row = 0
        for row, rule in enumerate(rules):
            item = self.incoterm_list.addItem(f"{rule.code} — {rule.name}")
            del item
            self.incoterm_list.item(row).setData(Qt.ItemDataRole.UserRole, rule.code)
            if rule.code == selected_code:
                selected_row = row
        if rules:
            self.incoterm_list.setCurrentRow(selected_row)
        else:
            self.incoterm_detail_title.setText("No rules")
            self.incoterm_detail.clear()

    def _show_incoterm_details(self, row: int) -> None:
        if row < 0 or self.incoterm_list.item(row) is None:
            return
        code = self.incoterm_list.item(row).data(Qt.ItemDataRole.UserRole)
        rule = get_incoterm(code)
        insurance = "Yes" if rule.seller_must_arrange_insurance else "No"
        self.incoterm_detail_title.setText(f"{rule.code} — {rule.name}")
        self.incoterm_detail.setText(
            f"Transport: {', '.join(rule.transport_modes)}\n\n"
            f"Delivery: {rule.delivery_point}\n\n"
            f"Transfer of risk: {rule.risk_transfer}\n\n"
            f"Main carriage paid by: {rule.main_carriage_payer}\n"
            f"Export clearance: {rule.export_clearance}\n"
            f"Import clearance: {rule.import_clearance}\n"
            f"Seller must arrange insurance: {insurance}\n"
            f"Unloading at destination: {rule.unloading_at_destination}"
        )

    def _fill_project_selector(self, selector: QComboBox) -> None:
        selector.clear()
        selector.addItem("No project", None)
        for project in self.store.list_projects():
            selector.addItem(str(project["name"]), int(project["id"]))

    def _settings_page(self) -> QWidget:
        page, layout = self._page_shell("Trade Projects", "Organise calculations and supplier quotes by project.")
        card, card_layout = panel()
        self.project_table = QTableWidget(0, 3)
        self.project_table.setHorizontalHeaderLabels(["Project", "Description", "Created (UTC)"])
        self.project_table.verticalHeader().setVisible(False)
        card_layout.addWidget(self.project_table)
        buttons = QHBoxLayout()
        for label, handler in (("New project", self._create_project), ("Edit project", self._edit_project), ("Delete project", self._delete_project)):
            button = QPushButton(label)
            button.clicked.connect(handler)
            buttons.addWidget(button)
        card_layout.addLayout(buttons)
        layout.addWidget(card)

        data_card, data_layout = panel()
        data_title = QLabel("Database backup and restore")
        data_title.setStyleSheet("font-size: 17px; font-weight: 700;")
        data_layout.addWidget(data_title)
        data_note = QLabel(
            "Back up projects, calculations and supplier quotes to a file. "
            "Restoring replaces the current local database."
        )
        data_note.setWordWrap(True)
        data_note.setObjectName("muted")
        data_layout.addWidget(data_note)
        data_buttons = QHBoxLayout()
        backup_button = QPushButton("Create backup")
        backup_button.clicked.connect(self._backup_database)
        restore_button = QPushButton("Restore backup")
        restore_button.clicked.connect(self._restore_database)
        data_buttons.addWidget(backup_button)
        data_buttons.addWidget(restore_button)
        data_layout.addLayout(data_buttons)

        project_io_buttons = QHBoxLayout()
        export_project_button = QPushButton("Export selected project")
        export_project_button.clicked.connect(self._export_project)
        import_project_button = QPushButton("Import project")
        import_project_button.clicked.connect(self._import_project)
        project_io_buttons.addWidget(export_project_button)
        project_io_buttons.addWidget(import_project_button)
        data_layout.addLayout(project_io_buttons)
        layout.addWidget(data_card)

        layout.addStretch()
        self._refresh_projects()
        return page

    def _backup_database(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save OpenTradeKit backup", "opentradekit-backup.sqlite3",
            "SQLite database (*.sqlite3)",
        )
        if not file_path:
            return
        try:
            destination = Path(file_path)
            if destination.suffix.lower() not in {".sqlite3", ".db"}:
                destination = destination.with_suffix(".sqlite3")
            self.store.backup_to(destination)
        except (OSError, ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Backup failed", str(exc))
            return
        QMessageBox.information(self, "Backup created", f"Database backup saved to:\n{destination}")

    def _restore_database(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select OpenTradeKit backup", "",
            "SQLite database (*.sqlite3 *.db);;All files (*)",
        )
        if not file_path:
            return
        answer = QMessageBox.warning(
            self, "Replace local database?",
            "Restoring will replace the current projects, calculations and supplier quotes. "
            "Create a backup of the current database first if you may need it. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        safety_backup = self.store.database_path.with_name(
            f"opentradekit-before-restore-{datetime.now().strftime('%Y%m%d-%H%M%S')}.sqlite3"
        )
        try:
            self.store.backup_to(safety_backup)
            self.store.restore_from(file_path)
        except (OSError, ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(
                self, "Restore failed",
                f"{exc}\n\nThe current database was not intentionally discarded. "
                f"Safety backup: {safety_backup if safety_backup.exists() else 'not created'}",
            )
            return
        self._refresh_projects()
        self._refresh_history()
        QMessageBox.information(
            self, "Restore complete",
            f"The local database has been restored.\nA backup of the previous database was saved to:\n{safety_backup}",
        )

    def _export_project(self) -> None:
        project = self._selected_project_record()
        if project is None:
            QMessageBox.information(self, "Select project", "Select a project to export first.")
            return
        suggested = f"{project['name'].strip().replace(' ', '-')}.opentradekit.json"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export trade project", suggested, "OpenTradeKit project (*.opentradekit.json *.json)"
        )
        if not file_path:
            return
        destination = Path(file_path)
        if destination.suffix.lower() != ".json":
            destination = destination.with_suffix(".opentradekit.json")
        try:
            self.store.export_project(int(project["id"]), destination)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Project export failed", str(exc))
            return
        QMessageBox.information(self, "Project exported", f"Project and related records saved to:\\n{destination}")

    def _import_project(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Import trade project", "", "OpenTradeKit project (*.json);;All files (*)"
        )
        if not file_path:
            return
        try:
            self.store.import_project(file_path)
        except (OSError, ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Project import failed", str(exc))
            return
        self._refresh_projects()
        self._refresh_history()
        QMessageBox.information(self, "Project imported", "Project, calculations and supplier quotes were imported.")

    def _refresh_project_selectors(self) -> None:
        for selector_name in ("cost_project", "supplier_project", "history_project"):
            selector = getattr(self, selector_name, None)
            if selector is None:
                continue
            selected_id = selector.currentData()
            self._fill_project_selector(selector)
            index = selector.findData(selected_id)
            selector.setCurrentIndex(index if index >= 0 else 0)

    def _refresh_projects(self) -> None:
        if not hasattr(self, "project_table"):
            return
        projects = self.store.list_projects()
        self.project_table.setRowCount(len(projects))
        for row, project in enumerate(projects):
            for col, key in enumerate(("name", "description", "created_at")):
                item = QTableWidgetItem(str(project[key]))
                item.setData(Qt.ItemDataRole.UserRole, project["id"])
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.project_table.setItem(row, col, item)
        self._refresh_project_selectors()

    def _selected_project_record(self):
        row = self.project_table.currentRow()
        if row < 0 or self.project_table.item(row, 0) is None:
            return None
        project_id = int(self.project_table.item(row, 0).data(Qt.ItemDataRole.UserRole))
        return next((p for p in self.store.list_projects() if p["id"] == project_id), None)

    def _create_project(self) -> None:
        name, ok = QInputDialog.getText(self, "New project", "Project name:")
        if not ok:
            return
        description, ok = QInputDialog.getText(self, "New project", "Description (optional):")
        if not ok:
            return
        try:
            self.store.create_project(name, description)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot create project", str(exc))
        self._refresh_projects()

    def _edit_project(self) -> None:
        project = self._selected_project_record()
        if project is None:
            QMessageBox.information(self, "Select project", "Select a project first.")
            return
        name, ok = QInputDialog.getText(self, "Edit project", "Name:", text=str(project["name"]))
        if not ok:
            return
        description, ok = QInputDialog.getText(self, "Edit project", "Description:", text=str(project["description"]))
        if not ok:
            return
        try:
            self.store.rename_project(int(project["id"]), name, description)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot update project", str(exc))
        self._refresh_projects()

    def _delete_project(self) -> None:
        project = self._selected_project_record()
        if project is None:
            QMessageBox.information(self, "Select project", "Select a project first.")
            return
        answer = QMessageBox.question(self, "Delete project", "Delete this project? Existing calculations and quotes will be kept without a project.")
        if answer == QMessageBox.StandardButton.Yes:
            self.store.delete_project(int(project["id"]))
            self._refresh_projects()

    def _landed_cost_page(self) -> QWidget:
        page, layout = self._page_shell(
            "Import Cost Calculator",
            "Estimate the total cost of bringing goods to their destination.",
        )
        card, card_layout = panel()
        form = QFormLayout()
        form.setHorizontalSpacing(28)
        form.setVerticalSpacing(13)
        self.goods = money_input()
        self.freight = money_input()
        self.insurance = money_input()
        self.duty = QDoubleSpinBox()
        self.duty.setRange(0, 100)
        self.duty.setDecimals(3)
        self.duty.setSuffix(" %")
        self.other_fees = money_input()
        self.currency = QLineEdit("USD")
        self.cost_project = QComboBox()
        self._fill_project_selector(self.cost_project)
        form.addRow("Trade project", self.cost_project)
        self.currency.setMaxLength(3)
        form.addRow("Goods value", self.goods)
        form.addRow("Freight", self.freight)
        form.addRow("Insurance", self.insurance)
        form.addRow("Duty rate", self.duty)
        form.addRow("Other fees", self.other_fees)
        form.addRow("Currency", self.currency)
        card_layout.addLayout(form)

        self.calculate_button = QPushButton("Calculate landed cost")
        self.calculate_button.clicked.connect(self._calculate_landed_cost)
        card_layout.addWidget(self.calculate_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.loaded_calculation_status = QLabel("No saved calculation is being edited.")
        self.loaded_calculation_status.setObjectName("muted")
        card_layout.addWidget(self.loaded_calculation_status)
        save_actions = QHBoxLayout()
        self.save_changes_button = QPushButton("Save changes")
        self.save_changes_button.setEnabled(False)
        self.save_changes_button.clicked.connect(lambda: self._calculate_landed_cost(save_mode="update"))
        self.save_as_new_button = QPushButton("Save as new")
        self.save_as_new_button.setEnabled(False)
        self.save_as_new_button.clicked.connect(lambda: self._calculate_landed_cost(save_mode="new"))
        save_actions.addWidget(self.save_changes_button)
        save_actions.addWidget(self.save_as_new_button)
        save_actions.addStretch()
        card_layout.addLayout(save_actions)

        self.cost_result = QLabel("—")
        self.cost_result.setStyleSheet("font-size: 30px; font-weight: 700; color: #1769e0;")
        self.cost_breakdown = QLabel("Enter your costs and calculate the estimate.")
        self.cost_breakdown.setObjectName("muted")
        card_layout.addWidget(self.cost_result)
        card_layout.addWidget(self.cost_breakdown)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _calculate_landed_cost(self, *, save_mode: str | None = None) -> None:
        currency = self.currency.text().strip().upper()
        if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
            QMessageBox.warning(self, "Invalid currency", "Enter a three-letter currency code, such as USD.")
            return
        try:
            result = calculate_landed_cost_decimal(
                goods_cost=Decimal(str(self.goods.value())),
                freight=Decimal(str(self.freight.value())),
                insurance=Decimal(str(self.insurance.value())),
                duty_rate=Decimal(str(self.duty.value())) / Decimal("100"),
                other_fees=Decimal(str(self.other_fees.value())),
            )
        except (ValueError, InvalidOperation) as exc:
            QMessageBox.warning(self, "Calculation error", str(exc))
            return

        self.cost_result.setText(f"{result.total:,.2f} {currency}")
        inputs = {"goods_cost": str(self.goods.value()), "freight": str(self.freight.value()), "insurance": str(self.insurance.value()), "duty_rate": str(self.duty.value() / 100), "other_fees": str(self.other_fees.value())}
        project_id = self.cost_project.currentData()
        active_mode = save_mode or ("new" if self.loaded_calculation_id is None else "calculate")
        try:
            if active_mode == "update":
                if self.loaded_calculation_id is None:
                    raise ValueError("Load a saved calculation before updating it.")
                self.store.update_calculation(
                    self.loaded_calculation_id, currency=currency, inputs=inputs,
                    total=str(result.total), project_id=project_id,
                )
                self.loaded_calculation_status.setText(f"Editing saved calculation #{self.loaded_calculation_id} — changes saved.")
            elif active_mode == "new":
                new_id = self.store.save_calculation(
                    currency=currency, inputs=inputs, total=str(result.total), project_id=project_id,
                )
                self.loaded_calculation_id = new_id
                self.loaded_calculation_status.setText(f"Editing saved calculation #{new_id}.")
                self.save_changes_button.setEnabled(True)
                self.save_as_new_button.setEnabled(True)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot save calculation", str(exc))
            return
        self._refresh_history()
        self.cost_breakdown.setText(
            f"Goods {result.goods_cost:,.2f}  •  Freight {result.freight:,.2f}  •  "
            f"Insurance {result.insurance:,.2f}  •  Duty {result.duty:,.2f}  •  "
            f"Other fees {result.other_fees:,.2f}"
        )

    def _supplier_page(self) -> QWidget:
        page, layout = self._page_shell(
            "Supplier Comparison",
            "Compare supplier offers in one currency. Import CSV or Excel quotes, then rank them by landed cost.",
        )
        card, card_layout = panel()
        self.supplier_project = QComboBox()
        self._fill_project_selector(self.supplier_project)
        card_layout.addWidget(QLabel("Trade project"))
        card_layout.addWidget(self.supplier_project)
        self.supplier_table = QTableWidget(3, 7)
        self.supplier_table.setHorizontalHeaderLabels([
            "Supplier", "Currency", "Goods", "Freight", "Insurance", "Duty %", "Other fees",
        ])
        self.supplier_table.verticalHeader().setVisible(False)
        self.supplier_table.setMinimumHeight(230)
        card_layout.addWidget(self.supplier_table)
        self.supplier_fields = []
        for row in range(3):
            self._add_supplier_row(row)

        actions = QHBoxLayout()
        import_button = QPushButton("Import CSV / Excel")
        import_button.clicked.connect(self._import_supplier_quotes)
        actions.addWidget(import_button)
        compare_button = QPushButton("Compare suppliers")
        compare_button.clicked.connect(self._compare_suppliers)
        actions.addWidget(compare_button)
        self.export_button = QPushButton("Export comparison CSV")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self._export_supplier_results)
        actions.addWidget(self.export_button)
        card_layout.addLayout(actions)

        self.supplier_results = QTableWidget(0, 3)
        self.supplier_results.setHorizontalHeaderLabels(["Rank", "Supplier", "Landed cost"])
        self.supplier_results.verticalHeader().setVisible(False)
        self.supplier_results.setMinimumHeight(180)
        card_layout.addWidget(self.supplier_results)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _add_supplier_row(self, row: int, quote=None) -> None:
        name = QLineEdit(quote.supplier if quote else f"Supplier {chr(65 + row)}")
        currency = QLineEdit(quote.currency if quote else "USD")
        currency.setMaxLength(3)
        goods = money_input(float(quote.goods_cost) if quote else 0)
        freight = money_input(float(quote.freight) if quote else 0)
        insurance = money_input(float(quote.insurance) if quote else 0)
        duty = QDoubleSpinBox()
        duty.setRange(0, 100)
        duty.setDecimals(3)
        duty.setSuffix(" %")
        duty.setValue(float(quote.duty_rate) * 100 if quote else 0)
        other_fees = money_input(float(quote.other_fees) if quote else 0)
        fields = (name, currency, goods, freight, insurance, duty, other_fees)
        self.supplier_fields.append(fields)
        for col, widget in enumerate(fields):
            self.supplier_table.setCellWidget(row, col, widget)

    def _import_supplier_quotes(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Import supplier quotes", "",
            "Supplier files (*.csv *.xlsx *.xlsm);;CSV files (*.csv);;Excel files (*.xlsx *.xlsm)",
        )
        if not file_path:
            return
        try:
            if Path(file_path).suffix.lower() == ".csv":
                imported = load_supplier_quotes_csv(file_path)
            else:
                imported = load_supplier_quotes_excel(file_path)
            quotes = [
                DecimalSupplierQuote(
                    supplier=q.supplier, currency=q.currency,
                    goods_cost=str(q.goods_cost), freight=str(q.freight),
                    insurance=str(q.insurance), duty_rate=str(q.duty_rate),
                    other_fees=str(q.other_fees),
                )
                for q in imported
            ]
            self.supplier_table.setRowCount(max(3, len(quotes)))
            self.supplier_fields = []
            for row in range(self.supplier_table.rowCount()):
                self._add_supplier_row(row, quotes[row] if row < len(quotes) else None)
            self.store.save_supplier_quotes(quotes, project_id=self.supplier_project.currentData())
            self._refresh_history()
            QMessageBox.information(self, "Import complete", f"Imported and saved {len(quotes)} supplier quote(s).")
        except (ValueError, OSError, ImportError) as exc:
            QMessageBox.warning(self, "Import failed", str(exc))

    def _compare_suppliers(self) -> None:
        quotes: list[DecimalSupplierQuote] = []
        try:
            for name, currency, goods, freight, insurance, duty, other_fees in self.supplier_fields:
                supplier_name = name.text().strip()
                if not supplier_name:
                    continue
                quotes.append(DecimalSupplierQuote(
                    supplier=supplier_name,
                    currency=currency.text().strip().upper(),
                    goods_cost=Decimal(str(goods.value())),
                    freight=Decimal(str(freight.value())),
                    insurance=Decimal(str(insurance.value())),
                    duty_rate=Decimal(str(duty.value())) / Decimal("100"),
                    other_fees=Decimal(str(other_fees.value())),
                ))
            results = compare_suppliers_decimal(quotes)
        except (ValueError, InvalidOperation) as exc:
            QMessageBox.warning(self, "Cannot compare suppliers", str(exc))
            return

        try:
            self.store.save_supplier_quotes(
                quotes, project_id=self.supplier_project.currentData()
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot save supplier quotes", str(exc))
            return
        self._refresh_history()
        self.last_supplier_results = results
        self.export_button.setEnabled(True)
        self.supplier_results.setRowCount(len(results))
        for row, result in enumerate(results):
            values = (str(row + 1), result.supplier, f"{result.landed_cost.total:,.2f} {result.currency}")
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.supplier_results.setItem(row, col, item)

    def _overview_page(self) -> QWidget:
        page, layout = self._page_shell(
            "Overview", "Search saved calculations and supplier quotes. Records stay on this computer."
        )
        card, card_layout = panel()
        filters = QHBoxLayout()
        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText("Search supplier, currency, date or amount…")
        self.history_search.textChanged.connect(self._refresh_history)
        self.history_type = QComboBox()
        self.history_type.addItem("All records", "all")
        self.history_type.addItem("Import cost calculations", "calculations")
        self.history_type.addItem("Supplier quotes", "quotes")
        self.history_type.currentIndexChanged.connect(self._refresh_history)
        self.history_project = QComboBox()
        self.history_project.addItem("All projects", None)
        for project in self.store.list_projects():
            self.history_project.addItem(str(project["name"]), int(project["id"]))
        self.history_project.currentIndexChanged.connect(self._refresh_history)
        filters.addWidget(self.history_search, 2)
        filters.addWidget(self.history_type)
        filters.addWidget(self.history_project)
        card_layout.addLayout(filters)

        self.history_table = QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels(["Date (UTC)", "Type", "Name / details", "Currency", "Amount"])
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setMinimumHeight(330)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.cellDoubleClicked.connect(self._show_history_details)
        card_layout.addWidget(self.history_table)
        actions = QHBoxLayout()
        refresh = QPushButton("Refresh history")
        refresh.clicked.connect(self._refresh_history)
        details = QPushButton("View selected record")
        details.clicked.connect(self._show_selected_history_details)
        load_calculation = QPushButton("Load calculation into calculator")
        load_calculation.clicked.connect(self._load_selected_calculation)
        delete_calculation = QPushButton("Delete selected calculation")
        delete_calculation.clicked.connect(self._delete_selected_calculation)
        edit_quote = QPushButton("Edit selected supplier quote")
        edit_quote.clicked.connect(self._edit_selected_supplier_quote)
        delete_quote = QPushButton("Delete selected supplier quote")
        delete_quote.clicked.connect(self._delete_selected_supplier_quote)
        export_csv = QPushButton("Export history CSV")
        export_csv.clicked.connect(lambda: self._export_history("csv"))
        export_excel = QPushButton("Export history Excel")
        export_excel.clicked.connect(lambda: self._export_history("xlsx"))
        actions.addWidget(refresh)
        actions.addWidget(details)
        actions.addWidget(load_calculation)
        actions.addWidget(delete_calculation)
        actions.addWidget(edit_quote)
        actions.addWidget(delete_quote)
        actions.addWidget(export_csv)
        actions.addWidget(export_excel)
        actions.addStretch()
        card_layout.addLayout(actions)
        layout.addWidget(card)
        layout.addStretch()
        self._refresh_history()
        return page

    def _refresh_history(self, *_args) -> None:
        if not hasattr(self, "history_table"):
            return
        project_id = self.history_project.currentData() if hasattr(self, "history_project") else None
        mode = self.history_type.currentData() if hasattr(self, "history_type") else "all"
        query = self.history_search.text().strip().casefold() if hasattr(self, "history_search") else ""
        records = []
        if mode in ("all", "calculations"):
            for record in self.store.list_calculations(500, project_id=project_id):
                records.append({
                    "kind": "calculation", "date": record["created_at"],
                    "name": "Import cost", "currency": record["currency"],
                    "amount": record["total"], "data": record,
                })
        if mode in ("all", "quotes"):
            for record in self.store.list_supplier_quotes(500, project_id=project_id):
                records.append({
                    "kind": "quote", "date": record["created_at"],
                    "name": record["supplier"], "currency": record["currency"],
                    "amount": record["goods_cost"], "data": record,
                })
        project_names = {int(project["id"]): str(project["name"]) for project in self.store.list_projects()}
        for record in records:
            record["project_name"] = project_names.get(record["data"].get("project_id"), "")
        records.sort(key=lambda item: (str(item["date"]), int(item["data"]["id"])), reverse=True)
        if query:
            records = [
                item for item in records
                if query in " ".join(str(value) for value in (
                    item["date"], item["name"], item["currency"], item["amount"], item["kind"]
                )).casefold()
            ]
        self.visible_history_records = list(records)
        self.history_table.setRowCount(len(records))
        for row, record in enumerate(records):
            values = (
                str(record["date"])[:19].replace("T", " "),
                "Import cost" if record["kind"] == "calculation" else "Supplier quote",
                str(record["name"]),
                str(record["currency"]),
                f'{record["amount"]} {record["currency"]}',
            )
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, record)
                self.history_table.setItem(row, col, item)

    def _export_history(self, file_format: str) -> None:
        records = getattr(self, "visible_history_records", [])
        if not records:
            QMessageBox.information(self, "Nothing to export", "No history records match the current filters.")
            return
        if file_format == "csv":
            suggested, file_filter, exporter = "opentradekit-history.csv", "CSV files (*.csv)", export_history_csv
        else:
            suggested, file_filter, exporter = "opentradekit-history.xlsx", "Excel workbooks (*.xlsx)", export_history_excel
        file_path, _ = QFileDialog.getSaveFileName(self, "Export filtered history", suggested, file_filter)
        if not file_path:
            return
        destination = Path(file_path)
        suffix = ".csv" if file_format == "csv" else ".xlsx"
        if destination.suffix.lower() != suffix:
            destination = destination.with_suffix(suffix)
        try:
            exporter(records, destination)
        except (OSError, ValueError, ImportError) as exc:
            QMessageBox.warning(self, "History export failed", str(exc))
            return
        QMessageBox.information(self, "History exported", f"Exported {len(records)} matching record(s) to:\n{destination}")

    def _selected_history_record(self):
        row = self.history_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select a record", "Select a history record first.")
            return None
        item = self.history_table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _edit_selected_supplier_quote(self) -> None:
        record = self._selected_history_record()
        if not record:
            return
        if record.get("kind") != "quote":
            QMessageBox.information(self, "Cannot edit record", "Select a supplier quote to edit.")
            return
        data = record["data"]
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Edit supplier quote #{data['id']}")
        form = QFormLayout(dialog)
        supplier = QLineEdit(str(data["supplier"]))
        currency = QLineEdit(str(data["currency"]))
        currency.setMaxLength(3)
        goods = money_input(float(data["goods_cost"]))
        freight = money_input(float(data["freight"]))
        insurance = money_input(float(data["insurance"]))
        duty = QDoubleSpinBox()
        duty.setRange(0, 100)
        duty.setDecimals(3)
        duty.setSuffix(" %")
        duty.setValue(float(data["duty_rate"]) * 100)
        other = money_input(float(data["other_fees"]))
        form.addRow("Supplier", supplier)
        form.addRow("Currency", currency)
        form.addRow("Goods cost", goods)
        form.addRow("Freight", freight)
        form.addRow("Insurance", insurance)
        form.addRow("Duty rate", duty)
        form.addRow("Other fees", other)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.store.update_supplier_quote(
                int(data["id"]), supplier=supplier.text(), currency=currency.text(),
                goods_cost=str(goods.value()), freight=str(freight.value()),
                insurance=str(insurance.value()), duty_rate=str(duty.value() / 100),
                other_fees=str(other.value()),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot update supplier quote", str(exc))
            return
        self._refresh_history()
        QMessageBox.information(self, "Supplier quote updated", f"Supplier quote #{data['id']} was updated.")

    def _delete_selected_supplier_quote(self) -> None:
        record = self._selected_history_record()
        if not record:
            return
        if record.get("kind") != "quote":
            QMessageBox.information(self, "Cannot delete record", "Select a supplier quote to delete.")
            return
        quote_id = int(record["data"]["id"])
        answer = QMessageBox.question(
            self, "Delete supplier quote?",
            f"Delete supplier quote #{quote_id}? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.delete_supplier_quote(quote_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot delete supplier quote", str(exc))
            return
        self._refresh_history()
        QMessageBox.information(self, "Supplier quote deleted", f"Supplier quote #{quote_id} was deleted.")

    def _load_selected_calculation(self) -> None:
        row = self.history_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select a record", "Select a calculation first.")
            return
        item = self.history_table.item(row, 0)
        record = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not record or record["kind"] != "calculation":
            QMessageBox.information(
                self, "Cannot load record",
                "Only Import Cost calculations can be loaded into the calculator.",
            )
            return
        data = record["data"]
        try:
            inputs = json.loads(str(data["inputs_json"]))
            values = {
                "goods_cost": Decimal(str(inputs["goods_cost"])),
                "freight": Decimal(str(inputs["freight"])),
                "insurance": Decimal(str(inputs["insurance"])),
                "duty_rate": Decimal(str(inputs["duty_rate"])) * Decimal("100"),
                "other_fees": Decimal(str(inputs["other_fees"])),
            }
            if any(not value.is_finite() or value < 0 for value in values.values()):
                raise ValueError("Saved inputs contain invalid values.")
        except (KeyError, TypeError, ValueError, InvalidOperation, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "Cannot load calculation", f"Saved calculation data is invalid: {exc}")
            return

        self.goods.setValue(float(values["goods_cost"]))
        self.freight.setValue(float(values["freight"]))
        self.insurance.setValue(float(values["insurance"]))
        self.duty.setValue(float(values["duty_rate"]))
        self.other_fees.setValue(float(values["other_fees"]))
        self.currency.setText(str(data["currency"]).upper())
        project_index = self.cost_project.findData(data.get("project_id"))
        self.cost_project.setCurrentIndex(project_index if project_index >= 0 else 0)
        self.loaded_calculation_id = int(data["id"])
        self.loaded_calculation_status.setText(f"Editing saved calculation #{self.loaded_calculation_id}.")
        self.save_changes_button.setEnabled(True)
        self.save_as_new_button.setEnabled(True)
        self.pages.setCurrentIndex(1)
        self.cost_result.setText("—")
        self.cost_breakdown.setText("Saved values loaded. Select Calculate landed cost to run the calculation again.")

    def _delete_selected_calculation(self) -> None:
        row = self.history_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select a record", "Select a calculation first.")
            return
        item = self.history_table.item(row, 0)
        record = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not record or record.get("kind") != "calculation":
            QMessageBox.information(
                self, "Cannot delete record",
                "This action deletes Import Cost calculations only. Supplier quotes are not affected.",
            )
            return
        calculation_id = int(record["data"]["id"])
        answer = QMessageBox.question(
            self, "Delete calculation?",
            f"Delete saved calculation #{calculation_id}? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.delete_calculation(calculation_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot delete calculation", str(exc))
            return
        if self.loaded_calculation_id == calculation_id:
            self.loaded_calculation_id = None
            self.loaded_calculation_status.setText("No saved calculation is being edited.")
            self.save_changes_button.setEnabled(False)
            self.save_as_new_button.setEnabled(False)
        self._refresh_history()
        QMessageBox.information(self, "Calculation deleted", f"Calculation #{calculation_id} was deleted.")

    def _show_selected_history_details(self) -> None:
        row = self.history_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select a record", "Select a history record first.")
            return
        self._show_history_details(row, 0)

    def _show_history_details(self, row: int, _column: int = 0) -> None:
        item = self.history_table.item(row, 0)
        if item is None:
            return
        record = item.data(Qt.ItemDataRole.UserRole)
        if not record:
            return
        data = record["data"]
        if record["kind"] == "calculation":
            try:
                inputs = json.loads(str(data["inputs_json"]))
            except (TypeError, ValueError):
                inputs = {}
            details = [
                f"Date (UTC): {record['date']}",
                f"Total: {data['total']} {data['currency']}",
                "",
                "Calculation inputs:",
                *[f"{key.replace('_', ' ').title()}: {value}" for key, value in inputs.items()],
            ]
            title = "Import cost calculation"
        else:
            details = [
                f"Date (UTC): {record['date']}",
                f"Supplier: {data['supplier']}",
                f"Currency: {data['currency']}",
                f"Goods: {data['goods_cost']}",
                f"Freight: {data['freight']}",
                f"Insurance: {data['insurance']}",
                f"Duty rate: {data['duty_rate']}",
                f"Other fees: {data['other_fees']}",
            ]
            title = "Supplier quote details"
        QMessageBox.information(self, title, "\\n".join(details))

    def _export_supplier_results(self) -> None:
        results = getattr(self, "last_supplier_results", None)
        if not results:
            QMessageBox.information(self, "Nothing to export", "Compare supplier quotes first.")
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export supplier comparison", "supplier-comparison.csv", "CSV files (*.csv)"
        )
        if not file_path:
            return
        try:
            with open(file_path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.writer(output)
                writer.writerow([
                    "rank", "supplier", "currency", "goods_cost", "freight",
                    "insurance", "duty", "other_fees", "landed_cost",
                ])
                for rank, result in enumerate(results, start=1):
                    cost = result.landed_cost
                    writer.writerow([
                        rank, result.supplier, result.currency, cost.goods_cost,
                        cost.freight, cost.insurance, cost.duty, cost.other_fees, cost.total,
                    ])
            QMessageBox.information(self, "Export complete", "Supplier comparison CSV was saved.")
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
