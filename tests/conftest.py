"""Keep the original learner command available. All labs run by default."""


def pytest_addoption(parser):
    parser.addoption(
        "--lab", action="store_true", help="compatibility option for lab commands"
    )


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "lab_ready: learner contract integrated into BuildSet"
    )
