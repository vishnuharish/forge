import pytest

from app.llm.parsing import extract_json, parse_dependencies, parse_files
from app.llm.providers import parse_model_spec


def test_parse_basic_files():
    text = '<file path="src/a.ts">export const a = 1;\n</file>\n<file path="src/b.ts">x</file>'
    files = parse_files(text)
    assert [(f.path, f.content, f.complete) for f in files] == [
        ("src/a.ts", "export const a = 1;\n", True),
        ("src/b.ts", "x\n", True),
    ]


def test_parse_strips_fences_inside_block():
    text = '<file path="src/App.tsx">\n```tsx\nexport default function App() {}\n```\n</file>'
    assert parse_files(text)[0].content == "export default function App() {}\n"


def test_parse_whole_response_fenced_and_truncated():
    text = 'Sure!\n```\n<file path="./src/App.tsx">\nconst x = 1;\n```'
    [f] = parse_files(text)
    assert f.path == "src/App.tsx"
    assert f.content == "const x = 1;\n"
    assert f.complete is False


def test_parse_missing_close_before_next_file():
    text = '<file path="src/a.ts">A\n<file path="src/b.ts">B</file>'
    files = {f.path: f for f in parse_files(text)}
    assert files["src/a.ts"].content == "A\n" and not files["src/a.ts"].complete
    assert files["src/b.ts"].content == "B\n"


def test_parse_ignores_thinking():
    text = '<think>maybe <file path="src/x.ts">no</file></think><file path="src/y.ts">yes</file>'
    assert [f.path for f in parse_files(text)] == ["src/y.ts"]


def test_dependency_tags_give_sorted_package_names():
    assert parse_dependencies('<dependency name="recharts"/> <dependency name="date-fns" />') == [
        "date-fns",
        "recharts",
    ]


@pytest.mark.parametrize(
    "text",
    [
        '{"intent": "edit"}',
        'Here you go:\n```json\n{"intent": "edit"}\n```',
        'blah {"intent": "edit",} trailing',
        '<think>{"intent": "question"}</think>{"intent": "edit"}',
    ],
)
def test_json_is_found_however_the_model_wraps_it(text):
    assert extract_json(text) == {"intent": "edit"}


def test_extract_json_fails_cleanly():
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_a_model_spec_is_provider_colon_model():
    s = parse_model_spec("ollama:qwen2.5-coder:14b")
    assert (s.provider, s.model, s.is_local) == ("ollama", "qwen2.5-coder:14b", True)
    assert not parse_model_spec("anthropic:claude-sonnet-5-5").is_local
    with pytest.raises(ValueError):
        parse_model_spec("gpt4")


def test_brackets_inside_strings_do_not_end_the_json():
    text = 'Plan: {"purpose": "show {total} and \\"[x]\\"", "files": [],} done'
    assert extract_json(text) == {"purpose": 'show {total} and "[x]"', "files": []}


def test_a_bare_array_is_found_when_there_is_no_object():
    text = 'Files: ["src/App.tsx", "src/types.ts",] ok'
    assert extract_json(text) == ["src/App.tsx", "src/types.ts"]


def test_a_broken_object_falls_back_to_an_array():
    assert extract_json('{"a": oops} then ["src/App.tsx"]') == ["src/App.tsx"]
