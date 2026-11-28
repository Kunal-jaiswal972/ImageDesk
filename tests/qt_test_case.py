from __future__ import annotations

import unittest
from time import monotonic

from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication


class QtTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, spy: QSignalSpy, timeout_ms: int = 3000) -> None:
        deadline = monotonic() + timeout_ms / 1000
        while spy.count() == 0 and monotonic() < deadline:
            self.app.processEvents()
            QTest.qWait(10)
        self.assertGreater(spy.count(), 0, "Expected Qt signal was not emitted")
