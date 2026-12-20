"""
One command for the whole pipeline: harmonisation and Steps 1-6 from the cleaned extract, then the appendix checks
and the tests (kickoff: "one command reproduces everything from the cleaned extracts").
Team 27 · Utility-scale energy storage · client Enel

Each step is its own script in src/ and runs as a separate process from the top folder of the repo, exactly as if you typed
`python src/<script>`. The run stops at the first step that fails, because the later steps read its outputs.
A step whose script is still a placeholder (its main() only raises NotImplementedError) is skipped with a message.

From the top folder of the repo:
    python run_all.py                  # harmonisation, Steps 1-6, appendix checks, tests (on TIP)
    python run_all.py --step0          # first rebuild the extract from PATSTAT (Step 0, slow)
    python run_all.py --steps 3 4 5    # only these steps (ids: 0 1 h 2 3 4 5 6 checks tests)
    python run_all.py --list           # the steps, their scripts, and which are not added yet

To add a step: put its script in src/ under the name below (replacing the placeholder). Nothing to change here.
"""
import argparse
import ast
import importlib.util
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent          # top folder of the repo
sys.path.insert(0, str(ROOT / "src"))
from common import load_config                   # noqa: E402

# id, name, command (relative to the top folder), where it runs: "TIP" = needs PATSTAT, "cache" = needs PATSTAT only
# while Step 4's cache is missing, "anywhere" = no PATSTAT
STEPS = [
    ("0", "Step 0 · dataset", ["src/00_dataset.py"], "TIP"),
    ("h", "Harmonisation · applicant names", ["src/export_firm_names.py"], "TIP"),
    ("h", "Harmonisation · names -> companies", ["src/harmonize_firms.py"], "anywhere"),
    ("1", "Step 1 · sector description", ["src/01_description.py"], "TIP"),
    ("2", "Step 2 · competition", ["src/02_competition.py"], "TIP"),
    ("3", "Step 3 · present score", ["src/03_present_score.py"], "TIP"),
    ("4", "Step 4 · future score", ["src/04_future_score.py"], "cache"),
    ("5", "Step 5 · Magic Quadrant", ["src/05_quadrant.py"], "anywhere"),
    ("6", "Step 6 · recommendation", ["src/06_recommendation.py"], "TIP"),
    ("checks", "Appendix checks", ["src/appendix_checks.py"], "anywhere"),
    ("tests", "Tests", ["-m", "pytest", "tests/", "-q"], "anywhere"),
]
DEFAULT = ["h", "1", "2", "3", "4", "5", "6", "checks", "tests"]   # Step 0 only with --step0
STEP4_CACHE = ["outputs/tables/step4_families.csv", "outputs/tables/step4_family_firms.csv"]


def status(command: list[str]) -> str:
    """'ready', 'placeholder' (main() only raises NotImplementedError) or 'missing'."""
    if command[0] == "-m":
        return "ready"
    path = ROOT / command[0]
    if not path.exists():
        return "missing"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            body = [n for n in node.body if not isinstance(n, ast.Expr)]   # ignore a docstring
            if len(body) == 1 and isinstance(body[0], ast.Raise):
                exc = body[0].exc
                name = exc.func if isinstance(exc, ast.Call) else exc
                if isinstance(name, ast.Name) and name.id == "NotImplementedError":
                    return "placeholder"
    return "ready"


def on_tip() -> bool:
    return importlib.util.find_spec("epo") is not None and importlib.util.find_spec("epo.tipdata") is not None


def needs_patstat(where: str) -> bool:
    if where == "cache":
        return not all((ROOT / f).exists() for f in STEP4_CACHE)
    return where == "TIP"


def print_list() -> None:
    print(f"{'id':<7}{'step':<44}{'script':<30}{'runs on':<10}status")
    for sid, name, command, where in STEPS:
        script = " ".join(command) if command[0] == "-m" else command[0]
        where = "TIP once" if where == "cache" else where
        print(f"{sid:<7}{name:<44}{script:<30}{where:<10}{status(command)}")
    print(f"\nDefault run: {' '.join(DEFAULT)} (add Step 0 with --step0)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--step0", action="store_true", help="first rebuild the extract from PATSTAT (slow)")
    parser.add_argument("--steps", nargs="+", metavar="ID", help="only these steps: 0 1 h 2 3 4 5 6 checks tests")
    parser.add_argument("--list", action="store_true", help="list the steps and their status, run nothing")
    args = parser.parse_args()

    if args.list:
        print_list()
        return 0

    ids = {sid for sid, *_ in STEPS}
    chosen = args.steps or (["0"] if args.step0 else []) + DEFAULT
    unknown = [s for s in chosen if s not in ids]
    if unknown:
        parser.error(f"unknown step id {' '.join(unknown)}; choose from {' '.join(dict.fromkeys(s for s, *_ in STEPS))}")
    plan = [s for s in STEPS if s[0] in chosen]                     # always in pipeline order
    runnable = [s for s in plan if status(s[2]) == "ready"]

    # fail early, with a clear message, instead of half-way through the run
    tip_steps = [name for _, name, _, where in runnable if needs_patstat(where)]
    if tip_steps and not on_tip():
        print("These steps query PATSTAT and run only on TIP:\n  " + "\n  ".join(tip_steps))
        print("Without TIP: python run_all.py --steps 5 tests   (or read results/; see README.md)")
        return 1
    extract = ROOT / load_config()["families_csv"]
    if tip_steps and "0" not in chosen and not extract.exists():
        print(f"The cleaned extract {extract.relative_to(ROOT)} is missing: run with --step0, or copy it there.")
        return 1

    started = time.time()
    for sid, name, command, where in plan:
        state = status(command)
        print(f"\n{'=' * 100}\n{name}   ·   python {' '.join(command)}\n{'=' * 100}", flush=True)
        if state != "ready":
            print(f"SKIPPED: {command[0]} is {state}, not added yet (README.md, 'Still to add')")
            continue
        t0 = time.time()
        done = subprocess.run([sys.executable, *command], cwd=ROOT)
        if done.returncode != 0:
            print(f"\nFAILED: {name} (exit code {done.returncode}). The later steps were not run.")
            return done.returncode
        print(f"--- {name}: done in {time.time() - t0:.0f} s")

    skipped = [name for _, name, command, _ in plan if status(command) != "ready"]
    print(f"\nAll done in {(time.time() - started) / 60:.1f} min." +
          (f" Skipped (not added yet): {'; '.join(skipped)}." if skipped else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
