"""Main desktop window and first working calculation screens."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from opentradekit import DecimalSupplierQuote, calculate_landed_cost_decimal, compare_suppliers_decimal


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
        self.pages.addWidget(self._placeholder_page(
            "Overview", "Your trade calculations and recent projects will appear here."
        ))
        self.pages.addWidget(self._landed_cost_page())
        self.pages.addWidget(self._supplier_page())
        self.pages.addWidget(self._placeholder_page(
            "Shipment Costs", "Allocate shared freight and handling charges across shipment lines."
        ))
        self.pages.addWidget(self._placeholder_page(
            "Trade Documents", "Create and export commercial invoices, proforma invoices and packing lists."
        ))
        self.pages.addWidget(self._placeholder_page(
            "Incoterms 2020", "Browse the 11 Incoterms rules and their responsibilities."
        ))
        self.pages.addWidget(self._placeholder_page(
            "Settings", "Application preferences and local data settings."
        ))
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

        self.cost_result = QLabel("—")
        self.cost_result.setStyleSheet("font-size: 30px; font-weight: 700; color: #1769e0;")
        self.cost_breakdown = QLabel("Enter your costs and calculate the estimate.")
        self.cost_breakdown.setObjectName("muted")
        card_layout.addWidget(self.cost_result)
        card_layout.addWidget(self.cost_breakdown)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _calculate_landed_cost(self) -> None:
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
        self.cost_breakdown.setText(
            f"Goods {result.goods_cost:,.2f}  •  Freight {result.freight:,.2f}  •  "
            f"Insurance {result.insurance:,.2f}  •  Duty {result.duty:,.2f}  •  "
            f"Other fees {result.other_fees:,.2f}"
        )

    def _supplier_page(self) -> QWidget:
        page, layout = self._page_shell(
            "Supplier Comparison",
            "Compare supplier offers in one currency. Lowest calculated landed cost ranks first.",
        )
        card, card_layout = panel()
        table = QTableWidget(3, 6)
        table.setHorizontalHeaderLabels([
            "Supplier", "Currency", "Goods", "Freight", "Insurance", "Duty %",
        ])
        table.verticalHeader().setVisible(False)
        table.setMinimumHeight(210)
        self.supplier_fields: list[tuple[QLineEdit, QLineEdit, QDoubleSpinBox, QDoubleSpinBox, QDoubleSpinBox, QDoubleSpinBox]] = []
        for row in range(3):
            name = QLineEdit(f"Supplier {chr(65 + row)}")
            currency = QLineEdit("USD")
            currency.setMaxLength(3)
            goods = money_input()
            freight = money_input()
            insurance = money_input()
            duty = QDoubleSpinBox()
            duty.setRange(0, 100)
            duty.setDecimals(3)
            duty.setSuffix(" %")
            self.supplier_fields.append((name, currency, goods, freight, insurance, duty))
            for col, widget in enumerate((name, currency, goods, freight, insurance, duty)):
                table.setCellWidget(row, col, widget)
        card_layout.addWidget(table)

        compare_button = QPushButton("Compare suppliers")
        compare_button.clicked.connect(self._compare_suppliers)
        card_layout.addWidget(compare_button, alignment=Qt.AlignmentFlag.AlignLeft)

        self.supplier_results = QTableWidget(0, 3)
        self.supplier_results.setHorizontalHeaderLabels(["Rank", "Supplier", "Landed cost"])
        self.supplier_results.verticalHeader().setVisible(False)
        self.supplier_results.setMinimumHeight(180)
        card_layout.addWidget(self.supplier_results)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _compare_suppliers(self) -> None:
        quotes: list[DecimalSupplierQuote] = []
        try:
            for name, currency, goods, freight, insurance, duty in self.supplier_fields:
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
                ))
            results = compare_suppliers_decimal(quotes)
        except (ValueError, InvalidOperation) as exc:
            QMessageBox.warning(self, "Cannot compare suppliers", str(exc))
            return

        self.supplier_results.setRowCount(len(results))
        for row, result in enumerate(results):
            values = (str(row + 1), result.supplier, f"{result.landed_cost.total:,.2f} {result.currency}")
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.supplier_results.setItem(row, col, item)
