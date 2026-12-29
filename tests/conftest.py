"""Shared test configuration: run every Qt test without a display."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
