"""Parsing import statements and writing them back."""

from app.runtime.imports import (
    parse_imports,
)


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
