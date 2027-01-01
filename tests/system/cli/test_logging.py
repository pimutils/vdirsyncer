from __future__ import annotations

import logging

import pytest

from vdirsyncer.cli import setup_logging


@pytest.fixture(autouse=True)
def cli_logging():
    logger = logging.getLogger("vdirsyncer")
    handlers, level = logger.handlers, logger.level
    setup_logging()
    logger.setLevel(logging.DEBUG)
    yield
    logger.handlers = handlers
    logger.setLevel(level)


def test_info_goes_to_stdout(capsys):
    logging.getLogger("vdirsyncer.cli").info("Syncing foo")

    captured = capsys.readouterr()
    assert captured.out == "Syncing foo\n"
    assert captured.err == ""


@pytest.mark.parametrize("level", ["debug", "warning", "error", "critical"])
def test_other_levels_go_to_stderr(capsys, level):
    getattr(logging.getLogger("vdirsyncer.cli"), level)("something")

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "something" in captured.err
