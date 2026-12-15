"""Export analysis and import resolution (app/runtime/imports.py).

Snippets are taken from a real run (the MyBank app) where the Coder's files disagreed about
what they import from each other.
"""

import pytest

from app.runtime.imports import (
    autofix,
    exports_manifest,
    missing_module_notes,
    module_exports,
    parse_imports,
    resolve_module,
)
from app.runtime.workspace import Workspace

MYBANK_TYPES = """// src/types.ts

export type Account = {
  id: string;
  balance: number;
};

export type Transaction = {
  id: string;
  amount: number;
};

export interface Loan {
  id: string;
}
"""

MYBANK_HOOK = """import { useState, useEffect } from 'react';

type UseLocalStorageOptions<T> = {
  key: string;
  initialValue: T;
};

const useLocalStorage = <T>(options: UseLocalStorageOptions<T>): [T, (value: T) => void] => {
  const [storedValue, setStoredValue] = useState<T>(options.initialValue);
  return [storedValue, setStoredValue];
};

export default useLocalStorage;
"""

MYBANK_UTILS = """import type { Account, Transaction, Loan } from './types';

export function formatCurrency(amount: number): string {
  return `₹${amount.toFixed(2)}`;
}

export const formatDate = (date: string): string => date;
"""


@pytest.fixture
def ws():
    w = Workspace("proj1")
    w.create_from_template()
    return w


def test_type_exports():
    ex = module_exports(MYBANK_TYPES)
    assert ex.types == {"Account", "Transaction", "Loan"}
    assert ex.values == set() and not ex.has_default


def test_default_export_by_name():
    ex = module_exports(MYBANK_HOOK)
    assert ex.default == "useLocalStorage"
    # The local type is not exported.
    assert ex.names() == set()


def test_value_exports():
    ex = module_exports(MYBANK_UTILS)
    assert ex.values == {"formatCurrency", "formatDate"}
    assert not ex.has_default


@pytest.mark.parametrize(
    "text, default",
    [
        ("export default function App() {\n  return null;\n}\n", "App"),
        ("export default async function load() {}\n", "load"),
        ("export default class Store {}\n", "Store"),
        ("export default () => null;\n", ""),
        ("function A() {}\nexport { A as default };\n", "A"),
    ],
)
def test_default_export_forms(text, default):
    assert module_exports(text).default == default


def test_export_lists_and_other_declarations():
    text = """
const a = 1;
function b() {}
type C = string;
export { a, b as renamed, type C };
export type { D } from "./d";
export { e } from "./e";
export enum Color { Red }
export const enum Size { S }
export let counter = 0;
export abstract class Base {}
export async function fetchAll() {}
"""
    ex = module_exports(text)
    assert ex.values == {"a", "renamed", "e", "Color", "Size", "counter", "Base", "fetchAll"}
    assert ex.types == {"C", "D"}


def test_commented_out_exports_are_ignored():
    text = "// export const old = 1;\n/* export function gone() {} */\nexport const kept = 2;\n"
    assert module_exports(text).values == {"kept"}


def test_resolve_module(ws):
    ws.write("src/types.ts", MYBANK_TYPES)
    ws.write("src/hooks/useLocalStorage.ts", MYBANK_HOOK)
    ws.write("src/components/ui/index.tsx", "export const Button = () => null;\n")
    page = "src/pages/DashboardPage.tsx"
    assert resolve_module(ws, page, "@/types") == "src/types.ts"
    assert resolve_module(ws, page, "@/hooks/useLocalStorage") == "src/hooks/useLocalStorage.ts"
    assert resolve_module(ws, page, "../types") == "src/types.ts"
    assert resolve_module(ws, page, "@/components/ui") == "src/components/ui/index.tsx"
    assert resolve_module(ws, "src/main.tsx", "./index.css") == "src/index.css"
    assert resolve_module(ws, "src/main.tsx", "./App") == "src/App.tsx"


@pytest.mark.parametrize("spec", ["@/utils", "./missing", "react", "lucide-react", "../../../etc"])
def test_resolve_module_unresolved(ws, spec):
    assert resolve_module(ws, "src/pages/DashboardPage.tsx", spec) is None


def test_exports_manifest(ws):
    ws.write("src/types.ts", MYBANK_TYPES)
    ws.write("src/hooks/useLocalStorage.ts", MYBANK_HOOK)
    ws.write("src/utils.ts", MYBANK_UTILS)
    manifest = exports_manifest(
        ws,
        [
            "src/types.ts",
            "src/hooks/useLocalStorage.ts",
            "src/utils.ts",
            "src/index.css",
            "src/main.tsx",
            "src/missing.ts",
        ],
    )
    assert manifest.split("\n") == [
        "src/types.ts: type Account, type Loan, type Transaction",
        "src/hooks/useLocalStorage.ts: default useLocalStorage",
        "src/utils.ts: formatCurrency, formatDate",
    ]


def test_exports_manifest_is_capped(ws):
    paths = []
    for i in range(30):
        path = f"src/components/Widget{i}.tsx"
        ws.write(path, f"export default function Widget{i}() {{\n  return null;\n}}\n")
        paths.append(path)
    manifest = exports_manifest(ws, paths, max_chars=300)
    assert len(manifest) < 400
    assert manifest.endswith("more files not listed)")


# ------------------------------------------------------------------ import statements


def test_parse_and_render_imports():
    text = """import React, { useState, type FC as Comp } from "react";
import type { Account, Loan } from '@/types';
import * as icons from "lucide-react";
import {
  formatCurrency,
  formatDate,
} from "@/utils";
import "./index.css";
"""
    stmts = parse_imports(text)
    assert [s.spec for s in stmts] == ["react", "@/types", "lucide-react", "@/utils"]
    react, types, icons, utils = stmts
    assert react.default == "React" and [n.render() for n in react.names] == [
        "useState",
        "type FC as Comp",
    ]
    assert types.type_only and [n.local for n in types.names] == ["Account", "Loan"]
    assert icons.namespace == "icons"
    assert react.render() == 'import React, { useState, type FC as Comp } from "react";'
    assert types.render() == "import type { Account, Loan } from '@/types';"
    assert utils.render() == 'import { formatCurrency, formatDate } from "@/utils";'


# ------------------------------------------------------------------ autofix: TS1361


def ts1361(path: str, name: str, line: int = 5) -> dict:
    return {
        "file": path,
        "line": line,
        "column": 1,
        "message": f"TS1361: '{name}' cannot be used as a value because it was imported "
        f"using 'import type'.\n{path}(1,15): '{name}' was imported here.",
    }


HOOK = "src/hooks/useLocalStorage.ts"


def test_autofix_type_only_import_of_hooks(ws):
    """The MyBank case: both hooks imported with `import type`."""
    ws.write(HOOK, "import type { useState, useEffect } from 'react';\n\nexport const x = 1;\n")
    result = autofix(ws, [ts1361(HOOK, "useState"), ts1361(HOOK, "useEffect")])
    assert ws.read(HOOK) == "import { useState, useEffect } from 'react';\n\nexport const x = 1;\n"
    assert list(result.backup) == [HOOK] and len(result.notes) == 2
    assert result.backup[HOOK].startswith("import type {")


def test_autofix_keeps_the_real_types_type_only(ws):
    ws.write(HOOK, 'import type { Dispatch, useState } from "react";\nexport const x = 1;\n')
    autofix(ws, [ts1361(HOOK, "useState")])
    assert ws.read(HOOK).split("\n")[:2] == [
        'import type { Dispatch } from "react";',
        'import { useState } from "react";',
    ]


def test_autofix_joins_an_existing_value_import(ws):
    ws.write(
        HOOK,
        'import { useEffect } from "react";\nimport type { useState } from "react";\n'
        "export const x = 1;\n",
    )
    autofix(ws, [ts1361(HOOK, "useState")])
    assert ws.read(HOOK) == 'import { useEffect, useState } from "react";\nexport const x = 1;\n'


def test_autofix_inline_type_modifier_and_default(ws):
    ws.write(
        "src/App.tsx",
        'import { type useState } from "react";\n'
        'import type Header from "@/components/Header";\n'
        "export default function App() { return null }\n",
    )
    autofix(ws, [ts1361("src/App.tsx", "useState"), ts1361("src/App.tsx", "Header")])
    assert ws.read("src/App.tsx").split("\n")[:2] == [
        'import { useState } from "react";',
        'import Header from "@/components/Header";',
    ]


@pytest.mark.parametrize(
    "error",
    [
        ts1361("src/App.tsx", "notImported"),  # nothing to fix
        {"file": "src/App.tsx", "line": 1, "message": "TS2322: Type 'string' is not assignable"},
        ts1361("src/main.tsx", "useState"),  # agents may not edit main.tsx
        ts1361("src/missing.tsx", "useState"),
    ],
)
def test_autofix_leaves_other_cases_alone(ws, error):
    before = {p: ws.read(p) for p in ws.source_files()}
    result = autofix(ws, [error])
    assert not result.backup and not result.notes
    assert {p: ws.read(p) for p in ws.source_files()} == before


# ------------------------------------------------------------------ autofix: TS2304 / TS2552


def missing(path: str, name: str, code: str = "TS2304") -> dict:
    hint = f" Did you mean 'IDB{name}'?" if code == "TS2552" else ""
    return {
        "file": path,
        "line": 7,
        "column": 12,
        "message": f"{code}: Cannot find name '{name}'.{hint}",
    }


FORM = "src/components/DepositWithdrawForm.tsx"
# The Coder's first version in the MyBank run: uses Account and Transaction, never imports them.
MYBANK_FORM = """// src/components/DepositWithdrawForm.tsx

import type { Dispatch, SetStateAction } from 'react';
import { useState } from 'react';

type DepositWithdrawFormProps = {
  account: Account;
  transactions: Transaction[];
  setTransactions: Dispatch<SetStateAction<Transaction[]>>;
};
"""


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


# ------------------------------------------------------------------ autofix: TS2614 / TS2613


def ts2614(path: str, spec: str, name: str, line: int = 1) -> dict:
    return {
        "file": path,
        "line": line,
        "column": 10,
        "message": f"TS2614: Module '\"{spec}\"' has no exported member '{name}'. "
        f"Did you mean to use 'import {name} from \"{spec}\"' instead?",
    }


def ts2613(path: str, module: str, name: str, line: int = 1) -> dict:
    return {
        "file": path,
        "line": line,
        "column": 8,
        "message": f"TS2613: Module '\"/abs/p/{module}\"' has no default export. "
        f"Did you mean to use 'import {{ {name} }} from \"/abs/p/{module}\"' instead?",
    }


PAGE = "src/pages/DashboardPage.tsx"


def test_autofix_named_import_of_a_default_export(ws):
    """MyBank: DashboardPage did `import { useLocalStorage }`, the hook is `export default`."""
    ws.write(HOOK, MYBANK_HOOK)
    ws.write(
        PAGE,
        "import type { Account, Transaction } from '@/types';\n"
        "import { useEffect, useState } from 'react';\n"
        "import { useLocalStorage } from '@/hooks/useLocalStorage';\n",
    )
    result = autofix(ws, [ts2614(PAGE, "@/hooks/useLocalStorage", "useLocalStorage", line=3)])
    assert ws.read(PAGE).split("\n")[2] == "import useLocalStorage from '@/hooks/useLocalStorage';"
    assert result.notes == [
        f"{PAGE}: `useLocalStorage` imported as the default export of @/hooks/useLocalStorage"
    ]


def test_autofix_default_import_of_a_named_export(ws):
    ws.write("src/components/Card.tsx", "export function Card() {\n  return null;\n}\n")
    ws.write(
        "src/App.tsx", 'import { useState } from "react";\nimport Card from "./components/Card";\n'
    )
    autofix(ws, [ts2613("src/App.tsx", "src/components/Card", "Card", line=2)])
    assert ws.read("src/App.tsx").split("\n")[1] == 'import { Card } from "./components/Card";'


def test_autofix_import_kind_in_a_multiline_import(ws):
    ws.write(HOOK, MYBANK_HOOK)
    ws.write(
        PAGE, 'import {\n  useLocalStorage,\n} from "@/hooks/useLocalStorage";\nconst x = 1;\n'
    )
    autofix(ws, [ts2614(PAGE, "@/hooks/useLocalStorage", "useLocalStorage", line=2)])
    assert ws.read(PAGE) == 'import useLocalStorage from "@/hooks/useLocalStorage";\nconst x = 1;\n'


@pytest.mark.parametrize(
    "app, error",
    [
        # the default export has another name and tsc made no suggestion
        (
            'import { helper } from "@/lib/tools";\n',
            {
                "file": "src/App.tsx",
                "line": 1,
                "message": "TS2614: Module '\"@/lib/tools\"' has no exported member 'helper'.",
            },
        ),
        # the statement already has a default import
        (
            'import tools, { helper } from "@/lib/tools";\n',
            ts2614("src/App.tsx", "@/lib/tools", "helper"),
        ),
        # no named export with that name either
        ('import Missing from "@/lib/named";\n', ts2613("src/App.tsx", "src/lib/named", "Missing")),
        # a package, not a project file
        ('import { thing } from "some-package";\n', ts2614("src/App.tsx", "some-package", "thing")),
    ],
)
def test_autofix_import_kind_leaves_unclear_cases(ws, app, error):
    ws.write("src/lib/tools.ts", "export default function makeTools() {}\n")
    ws.write("src/lib/named.ts", "export const other = 1;\n")
    ws.write("src/App.tsx", app)
    assert not autofix(ws, [error]).backup
    assert ws.read("src/App.tsx") == app


# ------------------------------------------------------------------ autofix: TS2307 + notes


def ts2307(path: str, spec: str, line: int = 2) -> dict:
    return {
        "file": path,
        "line": line,
        "column": 40,
        "message": f"TS2307: Cannot find module '{spec}' or its corresponding type declarations.",
    }


CARD = "src/components/AccountCard.tsx"
MYBANK_CARD = "import type { Account } from '@/types';\nimport { formatCurrency, formatDate } from '@/utils';\n"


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
