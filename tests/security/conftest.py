import pytest

from tests.security.helpers import World


@pytest.fixture
def world(tmp_path):
    return World.build(tmp_path)
