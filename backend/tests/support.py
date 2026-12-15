"""Helpers shared by tests in different folders."""

import shutil

import pytest

needs_git = pytest.mark.skipif(not shutil.which("git"), reason="git not installed")

# A small App.tsx, and an edit to it that adds a class to its heading.
APP_SOURCE = 'import { useState } from "react";\n\nexport default function App() {\n  return <h1 className="text-xl">Todo</h1>;\n}\n'
APP_EDIT = """<edit path="src/App.tsx">
<<<<<<< SEARCH
  return <h1 className="text-xl">Todo</h1>;
=======
  return <h1 className="text-xl text-purple-600">Todo</h1>;
>>>>>>> REPLACE
</edit>"""
