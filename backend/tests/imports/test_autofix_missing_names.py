"""Automatic fix for TS2304/TS2552: a name used but never imported."""

import pytest

from app.runtime.imports import (
    autofix,
)
from tests.imports.samples import FORM, MYBANK_FORM, MYBANK_TYPES, missing


def test_autofix_imports_missing_types_from_shared_types(ws):
    ws.write("src/types.ts", MYBANK_TYPES)
    ws.write(FORM, MYBANK_FORM)
    result = autofix(ws, [missing(FORM, "Account"), missing(FORM, "Transaction", "TS2552")])
    lines = ws.read(FORM).split("\n")
    assert lines[2:5] == [
        "import type { Dispatch, SetStateAction } from 'react';",
        "import { useState } from 'react';",
        "import type { Account, Transaction } from '@/types';",  # the file's quote style
    ]
    assert result.notes == [
        f"{FORM}: imported `Account` from @/types",
        f"{FORM}: imported `Transaction` from @/types",
    ]


def test_autofix_joins_an_existing_import_of_the_module(ws):
    """MyBank's DashboardPage imported Account and Transaction but used Loan as well."""
    ws.write("src/types.ts", MYBANK_TYPES)
    page = "src/pages/DashboardPage.tsx"
    ws.write(
        page,
        "import type { Account, Transaction } from '../types';\n"
        "import { useState } from 'react';\n\nconst loans: Loan[] = [];\n",
    )
    autofix(ws, [missing(page, "Loan")])
    assert (
        ws.read(page).split("\n")[0]
        == "import type { Account, Transaction, Loan } from '../types';"
    )


def test_autofix_type_joins_a_value_import_inline(ws):
    ws.write(
        "src/utils.ts", "export type Money = number;\nexport const format = (m: Money) => `${m}`;\n"
    )
    ws.write("src/App.tsx", 'import { format } from "@/utils";\nconst m: Money = 1;\n')
    autofix(ws, [missing("src/App.tsx", "Money")])
    assert ws.read("src/App.tsx").split("\n")[0] == 'import { format, type Money } from "@/utils";'


def test_autofix_imports_react_apis_and_components(ws):
    ws.write(
        "src/components/AccountCard.tsx", "export default function AccountCard() { return null }\n"
    )
    ws.write(
        "src/App.tsx",
        'import { useEffect } from "react";\n\nexport default function App() {\n'
        "  const [n] = useState(0);\n  const kids: ReactNode = null;\n"
        "  return <AccountCard />;\n}\n",
    )
    autofix(
        ws,
        [
            missing("src/App.tsx", "useState"),
            missing("src/App.tsx", "ReactNode"),
            missing("src/App.tsx", "AccountCard"),
        ],
    )
    assert ws.read("src/App.tsx").split("\n")[:2] == [
        'import { useEffect, useState, type ReactNode } from "react";',
        'import AccountCard from "@/components/AccountCard";',
    ]


def test_autofix_prefers_shared_types_when_a_name_is_exported_twice(ws):
    ws.write("src/types.ts", MYBANK_TYPES)
    ws.write("src/data/mockData.ts", "export type Account = { id: string };\n")
    ws.write("src/App.tsx", "const a: Account = { id: '1', balance: 0 };\n")
    autofix(ws, [missing("src/App.tsx", "Account")])
    assert ws.read("src/App.tsx").startswith('import type { Account } from "@/types";\n')


@pytest.mark.parametrize("name", ["Filter", "IDBThing", "Account"])
def test_autofix_does_not_guess_missing_names(ws, name):
    """Ambiguous (two files, neither is src/types.ts), unknown, or already imported."""
    ws.write("src/lib/a.ts", "export type Filter = 'all';\n")
    ws.write("src/lib/b.ts", "export type Filter = 'done';\n")
    ws.write("src/types.ts", MYBANK_TYPES)
    ws.write("src/App.tsx", 'import type { Account } from "@/types";\nconst f: Filter = "all";\n')
    result = autofix(ws, [missing("src/App.tsx", name)])
    assert not result.backup
