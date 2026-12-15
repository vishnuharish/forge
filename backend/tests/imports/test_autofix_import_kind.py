"""Automatic fix for TS2614/TS2613: default and named imports mixed up."""

import pytest

from app.runtime.imports import (
    autofix,
)
from tests.imports.samples import HOOK, MYBANK_HOOK, PAGE, ts2613, ts2614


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
