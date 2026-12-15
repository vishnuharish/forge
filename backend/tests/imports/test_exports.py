"""What a module exports, how import paths resolve, and the exports list the agents get."""

import pytest

from app.runtime.imports import (
    exports_manifest,
    module_exports,
    resolve_module,
)
from tests.imports.samples import MYBANK_HOOK, MYBANK_TYPES, MYBANK_UTILS


def test_interfaces_and_type_aliases_are_type_exports():
    ex = module_exports(MYBANK_TYPES)
    assert ex.types == {"Account", "Transaction", "Loan"}
    assert ex.values == set() and not ex.has_default


def test_default_export_by_name():
    ex = module_exports(MYBANK_HOOK)
    assert ex.default == "useLocalStorage"
    # The local type is not exported.
    assert ex.names() == set()


def test_functions_and_constants_are_value_exports():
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


def test_import_paths_resolve_to_project_files(ws):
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
def test_packages_and_missing_files_do_not_resolve(ws, spec):
    assert resolve_module(ws, "src/pages/DashboardPage.tsx", spec) is None


def test_the_exports_list_names_each_files_exports(ws):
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


def test_the_exports_list_is_capped(ws):
    paths = []
    for i in range(30):
        path = f"src/components/Widget{i}.tsx"
        ws.write(path, f"export default function Widget{i}() {{\n  return null;\n}}\n")
        paths.append(path)
    manifest = exports_manifest(ws, paths, max_chars=300)
    assert len(manifest) < 400
    assert manifest.endswith("more files not listed)")
