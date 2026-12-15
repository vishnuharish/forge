import pytest

from app.runtime.workspace import Workspace


@pytest.fixture
def ws():
    w = Workspace("proj1")
    w.create_from_template()
    return w
