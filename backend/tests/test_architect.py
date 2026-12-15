"""Reading the Architect's plan from the model's output."""

import pytest

from app.agents.architect import order_files, parse_plan


def test_a_plan_lists_files_deletions_and_packages():
    plan = parse_plan(
        '{"files": [{"path": "src/App.tsx", "purpose": "root", "depends_on": ["src/types.ts"]}],'
        ' "delete": ["src/old.tsx"], "dependencies": ["recharts"]}',
        "new_app",
    )
    assert [(f.path, f.purpose, f.depends_on) for f in plan.files] == [
        ("src/App.tsx", "root", ["src/types.ts"])
    ]
    assert (plan.delete, plan.dependencies) == (["src/old.tsx"], ["recharts"])


def test_a_bare_list_of_files_is_accepted():
    plan = parse_plan('[{"path": "src/App.tsx"}]', "new_app")
    assert [f.path for f in plan.files] == ["src/App.tsx"]


def test_files_the_coder_may_not_write_are_dropped():
    plan = parse_plan(
        '{"files": [{"path": "package.json"}, {"path": "src/main.tsx"}, {"path": "../x.ts"},'
        ' {"path": "./src/Card.tsx"}]}',
        "new_app",
    )
    assert [f.path for f in plan.files] == ["src/Card.tsx"]


def test_an_edit_may_need_no_code_changes():
    plan = parse_plan('{"files": []}', "edit")
    assert plan.files == [] and plan.delete == []


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ('{"files": []}', "new_app"),  # a new app needs files
        ('{"files": [{"path": "package.json"}]}', "edit"),  # files asked for, none valid
    ],
)
def test_a_plan_without_valid_files_is_rejected(text, intent):
    with pytest.raises(ValueError, match="no valid files"):
        parse_plan(text, intent)


def test_output_without_json_is_rejected():
    with pytest.raises(ValueError):
        parse_plan("I would create an App component.", "new_app")


def test_order_files_levels():
    plan = [
        {"path": "src/App.tsx", "purpose": "", "depends_on": ["src/List.tsx", "src/types.ts"]},
        {"path": "src/List.tsx", "purpose": "", "depends_on": ["src/types.ts", "src/existing.ts"]},
        {"path": "src/types.ts", "purpose": "", "depends_on": []},
        {"path": "src/util.ts", "purpose": "", "depends_on": []},
    ]
    levels = [[f["path"] for f in lvl] for lvl in order_files(plan)]
    assert levels == [["src/types.ts", "src/util.ts"], ["src/List.tsx"], ["src/App.tsx"]]


def test_order_files_cycle():
    plan = [
        {"path": "src/a.ts", "purpose": "", "depends_on": ["src/b.ts"]},
        {"path": "src/b.ts", "purpose": "", "depends_on": ["src/a.ts"]},
    ]
    assert sum(len(lvl) for lvl in order_files(plan)) == 2
