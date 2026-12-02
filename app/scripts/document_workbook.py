"""Gera a mesma planilha de contagens disponível no Desktop."""
import argparse
import json
from pathlib import Path
import sys
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.document_workbook import execute
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable, get_ledger


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document")
    parser.add_argument("--retomar")
    args = parser.parse_args(argv)
    run = RunContext("Criar planilha de contagens de " + args.document, lambda: False,
                     monotonic() + 30, max_actions=2)
    try:
        report = execute(run, get_ledger(), args.document, session="cli", resume=args.retomar,
                         notify=lambda token: print("Checkpoint:", token, flush=True))
    except (ValueError, OSError, LedgerUnavailable) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
