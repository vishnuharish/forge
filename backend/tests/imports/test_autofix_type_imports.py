"""Automatic fix for TS1361: a value imported with `import type`."""

import pytest

from app.runtime.imports import (
    autofix,
)
from tests.imports.samples import HOOK, ts1361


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
