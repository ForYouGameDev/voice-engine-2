import sys

if "--selftest" in sys.argv:  # CI smoke test of the packaged exe (no window shown)
    from src.core.selftest import run as selftest
    i = sys.argv.index("--selftest")
    sys.exit(selftest(sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest.txt"))

from src.ui.main_window import run

if __name__ == "__main__":
    run()
