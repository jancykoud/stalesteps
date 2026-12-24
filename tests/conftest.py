import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture
def fixture_text():
    return lambda name: (Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8")
