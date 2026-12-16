"""Run the engine and mission tests without pytest:  python tests/run_tests.py"""
import sys, pathlib, time, traceback
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_engine, test_ops_missions
bad = 0
for T in (test_engine, test_ops_missions):
    for name in sorted(n for n in dir(T) if n.startswith("test_")):
        t = time.time()
        try:
            getattr(T, name)(); print(f"PASS {name} ({time.time() - t:.1f} s)")
        except Exception:
            bad += 1; print(f"FAIL {name}"); traceback.print_exc()
sys.exit(1 if bad else 0)
