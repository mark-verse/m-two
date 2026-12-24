"""Runs a program of this package on development prices only (to 31 May 2022).

The locked exam is open, so contest.py, dukascopy.py and the others would now read dates to 18 December 2026 when no end date
is named. RULING_3, 7.2 forbids that for every strategy except the frozen exam run. This wrapper puts the end date back and then
starts the unchanged program.

  python -m fxlab.devtest dukascopy paircheck ALL
  python -m fxlab.devtest contest --round 1
"""
import runpy, sys
from . import market as K

K.allowed_end = lambda: K.DEV_END                                           # every program takes allowed_end from here when it starts

if __name__ == "__main__":
    assert sys.argv[1] in ("dukascopy", "monthcheck", "contest", "tickcheck"), "name one of: dukascopy, monthcheck, contest, tickcheck"
    assert "--clock" not in sys.argv, "strategy C runs once, through fxlab.clocktest"
    mod = f"fxlab.{sys.argv[1]}"; sys.argv = sys.argv[1:]; runpy.run_module(mod, run_name="__main__", alter_sys=True)
