import pytest
from lab.run import names


def pytest_addoption(parser):
    parser.addoption(
        "--lab", action="store_true", help="include unfinished learner contracts"
    )


def pytest_collection_modifyitems(config, items):
    for item in items:
        if item.path.stem.removeprefix("test_") in names and not config.getoption(
            "--lab"
        ):
            item.add_marker(pytest.mark.skip(reason="learner code, enable --lab"))
