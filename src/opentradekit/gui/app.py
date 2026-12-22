"""Application entry point for the OpenTradeKit desktop client."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("OpenTradeKit")
    app.setApplicationVersion("0.1.0")
    app.setOrganizationName("OpenTradeKit")
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
