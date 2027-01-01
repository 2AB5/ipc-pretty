import os
import sys

import pytest


@pytest.fixture(scope="session")
def root():
    """One for all tests: on Windows, Tk sometimes fails to start again."""
    tkinter = pytest.importorskip("tkinter")
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        pytest.skip("no display")
    root = tkinter.Tk()
    yield root
    root.destroy()
