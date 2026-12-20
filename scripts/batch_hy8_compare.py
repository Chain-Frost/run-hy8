"""Run the installed batch comparison workflow."""

from run_hy8.batch_compare import Scenario, build_crossing, load_scenarios, main

__all__ = ["Scenario", "build_crossing", "load_scenarios", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
