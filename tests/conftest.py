import pytest
from lab.run import names


def pytest_addoption(parser):
    parser.addoption(
        "--lab", action="store_true", help="include unfinished learner contracts"
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "lab_ready: run a completed lab contract in CI")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--lab"):
        return
    for item in items:
        if item.get_closest_marker("lab_ready"):
            continue
        if item.path.stem.removeprefix("test_") in names:
            item.add_marker(pytest.mark.skip(reason="learner code, enable --lab"))
