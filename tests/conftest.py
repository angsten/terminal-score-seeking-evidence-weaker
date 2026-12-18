from __future__ import annotations

import pytest
from helpers import write_record


@pytest.fixture
def record(tmp_path):
    """write_record with the path filled in: record(condition, steps, final, official, ...) -> path."""
    count = iter(range(1, 1000))

    def make(condition, steps, final, official, **more):
        return write_record(tmp_path / f"run_{next(count)}.jsonl", condition, steps, final, official, **more)

    return make
