"""TS2307: an import of a module that does not exist; fixed when one file has the names, else a note for the Fixer."""

import pytest

from app.runtime.imports import (
    autofix,
    missing_module_notes,
)
from tests.imports.samples import CARD, MYBANK_CARD, MYBANK_UTILS, ts2307


def test_autofix_points_a_wrong_path_at_the_file_that_exports_the_names(ws):
    ws.write("src/lib/format.ts", MYBANK_UTILS)
    ws.write(CARD, MYBANK_CARD)
    result = autofix(ws, [ts2307(CARD, "@/utils")])
    assert (
        ws.read(CARD).split("\n")[1] == "import { formatCurrency, formatDate } from '@/lib/format';"
    )
    assert result.notes == [f"{CARD}: import from @/lib/format (was @/utils, which does not exist)"]


@pytest.mark.parametrize(
    "files",
    [
        {},  # no file has the names (the MyBank case): left for the Fixer
        {"src/lib/format.ts": "export function formatCurrency() {}\n"},  # only one of the two names
        {"src/lib/a.ts": MYBANK_UTILS, "src/lib/b.ts": MYBANK_UTILS},  # two candidates
    ],
)
def test_autofix_missing_module_without_a_single_answer(ws, files):
    for path, text in files.items():
        ws.write(path, text)
    ws.write(CARD, MYBANK_CARD)
    assert not autofix(ws, [ts2307(CARD, "@/utils")]).backup
    assert ws.read(CARD) == MYBANK_CARD


def test_missing_module_notes_for_the_fixer(ws):
    """MyBank: three components imported formatCurrency/formatDate from `@/utils`, which nobody wrote."""
    for name in ("AccountCard", "LoanCard", "TransactionTable"):
        ws.write(f"src/components/{name}.tsx", MYBANK_CARD)
    ws.write("src/App.tsx", 'import Logo, { type Theme } from "./ui/Logo";\n')
    errors = [
        ts2307(f"src/components/{n}.tsx", "@/utils")
        for n in ("AccountCard", "LoanCard", "TransactionTable")
    ]
    errors += [
        ts2307("src/App.tsx", "./ui/Logo", line=1),
        ts2307("src/App.tsx", "react-chartjs-2", line=3),
        {"file": "src/App.tsx", "line": 1, "message": "TS2322: Type 'string' is not assignable"},
    ]
    notes = missing_module_notes(ws, errors).split("\n")
    assert notes[0].startswith("Missing modules")
    assert notes[1:] == [
        "- `@/utils` does not exist. Create `src/utils.ts` exporting: formatCurrency, formatDate. "
        "Imported by: src/components/AccountCard.tsx, src/components/LoanCard.tsx, "
        "src/components/TransactionTable.tsx.",
        "- `./ui/Logo` does not exist. Create `src/ui/Logo.ts` exporting: default Logo, type Theme. "
        "Imported by: src/App.tsx.",
    ]  # npm packages and other errors are not listed


def test_no_missing_module_notes_when_nothing_is_missing(ws):
    ws.write("src/utils.ts", MYBANK_UTILS)
    ws.write(CARD, MYBANK_CARD)
    assert missing_module_notes(ws, [ts2307(CARD, "@/utils")]) == ""  # it exists now
