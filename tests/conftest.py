# Copyright (C) 2021 - 2026 Synopsys, Inc. and ANSYS, Inc. All rights reserved.
# SPDX-License-Identifier: MIT
#
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Unit Test Configuration Module.

This module loads the configuration for PySpeos unit tests.
The configuration can be changed by modifying a file called local_config.json in the same
directory as this module.
"""

import json
import logging
import logging as deflogging  # Default logging
import os
from pathlib import Path
import re

from ansys.api.speos.scene.v2 import scene_pb2 as messages
import pytest

from ansys.speos.core import LOG
from ansys.speos.core.generic.constants import MAX_CLIENT_MESSAGE_SIZE
from ansys.speos.core.generic.version_checker import server_version_checker
from ansys.speos.core.kernel import SceneLink
from ansys.speos.core.kernel.client import default_docker_channel, default_local_channel
from ansys.speos.core.speos import Speos

try:
    import pyvista as pv

    pv.OFF_SCREEN = True
    pv.global_theme.window_size = [500, 500]
except ImportError:
    pass

SENSOR_TEMPLATE_V2_MIN_VERSION = (2027, 1, 0)
IMAGE_RESULTS_DIR = Path(Path(__file__).parent, "image_results")
IS_WINDOWS = os.name == "nt"

# Load the local config file
local_path = Path(os.path.realpath(__file__)).parent
local_config_file = local_path / "local_config.json"
if local_config_file.exists():
    with local_config_file.open() as f:
        config = json.load(f)
else:
    raise ValueError("Missing local_config.json file")

# Check if server is on docker
IS_DOCKER = config.get("SpeosServerOnDocker")
DOCKER_CONTAINER_NAME = ""
if IS_DOCKER:
    DOCKER_CONTAINER_NAME = config.get("SpeosContainerName")
SERVER_PORT = config.get("SpeosServerPort")


@pytest.fixture(scope="session")
def speos():
    """Pytest fixture to create Speos objects for all unit, integration and workflow tests.

    Yields
    ------
    ansys.speos.cor.speos.Speos
        Speos Class instance

    Returns
    -------
    None
    """
    # Log to file - accepts str or Path objects, Path is passed for testing/coverage purposes.
    log_file_path = Path(__file__).absolute().parent / "logs" / "integration_tests_logs.txt"
    Path(log_file_path).unlink(missing_ok=True)

    message_size = MAX_CLIENT_MESSAGE_SIZE * 128
    if IS_DOCKER:
        channel = default_docker_channel(port=SERVER_PORT, message_size=message_size)
    else:
        channel = default_local_channel(port=SERVER_PORT, message_size=message_size)
    speos = Speos(
        logging_level=logging.DEBUG,
        logging_file=log_file_path,
        channel=channel,
    )

    try:
        yield speos
    finally:
        speos.close()


SENSOR_TEMPLATE_VERSIONS = ["V1", "V2"]


@pytest.fixture(params=SENSOR_TEMPLATE_VERSIONS)
def sensor_template_version(request, monkeypatch):
    """Test fixture which forces a test to run with 26R1 version to check sensor template V1."""

    def load_file_v1(scene: SceneLink, file_uri: Path | str, password: str | None = None) -> None:
        """
        Load speos file to fill the scene.

        Parameters
        ----------
        scene : SceneLink
            scene to load
        file_uri : Path | str
            File to be loaded.
        password : str | None, optional
            Password needed to open the speos lightbox file.
            This is only necessary when the user protects the speos light box with a password.
        """
        # remove if to allow older API version but API version is forced by toml
        scene._actions_stub.LoadFile(
            messages.LoadFile_Request(
                guid=scene.key,
                file_uri=str(file_uri),
                password=password,
                force_version={"SensorTemplateVersion": 1},
            )
        )

    version = request.param
    if "V1" == version:
        monkeypatch.setattr(server_version_checker, "_version", "2026.1.3")
        monkeypatch.setattr(SceneLink, "load_file", load_file_v1)
    elif "V2" == version:
        if not server_version_checker.is_version_supported(*SENSOR_TEMPLATE_V2_MIN_VERSION):
            pytest.skip("Template version V2 not yet supported")
    else:
        pytest.fail(f"Unsupported version: {version}")


# set test_path var depending on if we are using the servers in a docker container or not
local_test_path = local_path / "assets"
if IS_DOCKER:
    test_path = Path("/app/assets/")
else:
    test_path = local_test_path


# Define default pytest logging level to DEBUG and stdout

LOG.setLevel(level="DEBUG")
LOG.log_to_stdout()


@pytest.fixture
def fake_record():
    """Emulate logger.

    Returns
    -------
    logger :
        fake logger

    """

    def inner_fake_record(
        logger,
        msg="This is a message",
        instance_name="172.1.1.1:52000",
        handler_index=0,
        name_logger=None,
        level=deflogging.DEBUG,
        filename="fn",
        lno=0,
        args=(),
        exc_info=None,
        extra={},
    ):
        """
        Fake log records using the format from the logger handler.

        Parameters
        ----------
        logger : logging.Logger
            A logger object with at least a handler.
        msg : str, default: "This is a message"
            Message to include in the log record.
        instance_name : str, default: "172.1.1.1:52000"
            Name of the instance.
        handler_index : int, default: 0
            Index of the selected handler in case you want to test a handler different than
            the first one.
        level : int, default: deflogging.DEBUG
            Logging level.
        filename : str, default: fn
            Name of the file name. [FAKE].
        lno : int, default: 0
            Line where the fake log is recorded [FAKE].
        args : tuple, default: ()
            Other arguments.
        exc_info : [type], default: None
            Exception information.
        extra : dict, default: {}
            Extra arguments, one of them should be 'instance_name'.

        Returns
        -------
        str
            The formatted message according to the handler.
        """
        sinfo = None
        if not name_logger:
            name_logger = logger.name

        if "instance_name" not in extra.keys():
            extra["instance_name"] = instance_name

        record = logger.makeRecord(
            name_logger,
            level,
            filename,
            lno,
            msg,
            args=args,
            exc_info=exc_info,
            extra=extra,
            sinfo=sinfo,
        )
        handler = logger.handlers[handler_index]
        return handler.format(record)

    return inner_fake_record


def pytest_addoption(parser):
    """
    Add '--supported-features' command line option.

    Allow to filter tests based on the minimum and maximum supported Speos versions.
    """
    parser.addoption(
        "--supported-features",
        action="store",
        help="Filters tests according to Speos version. '251' denotes Speos 25R1 version",
    )


def _feature_version(version: str) -> int:
    """Convert a Speos image tag or feature-version identifier to an integer."""
    if version.isdecimal():
        return int(version)

    match = re.fullmatch(r"(20\d{2})\.(\d+)(?:\.[\w.-]+)?", version)
    if match:
        return int(f"{match.group(1)[-2:]}{match.group(2)}")

    raise pytest.UsageError(
        "--supported-features must be a feature version such as '271' or a Speos "
        "image tag such as '2027.1.0.42487-beta'."
    )


def pytest_collection_modifyitems(config, items):
    """
    Add 'all_speos_versions' marker to unmarked test.

    Unless specified, every test is applicable to all Speos versions.
    """
    for item in items:
        if not item.own_markers:
            item.add_marker(pytest.mark.all_speos_versions)


def pytest_runtest_setup(item):
    """Filter tests during setup if '--supported-features' option is passed."""
    minimal_absolute = 0
    maximal_absolute = 999

    requested_version_tag = item.config.getoption("--supported-features")
    if requested_version_tag is None:
        return
    requested_version = _feature_version(requested_version_tag)

    supported_versions = item.get_closest_marker("supported_speos_versions")
    if supported_versions:
        min_version = supported_versions.kwargs.get("min", minimal_absolute)
        max_version = supported_versions.kwargs.get("max", maximal_absolute)

        if not (min_version <= int(requested_version) <= max_version):
            message = f"Feature not supported on Speos {requested_version}."

            if min_version != minimal_absolute:
                message += f" Requires at least version {min_version} or higher."

            if max_version != maximal_absolute:
                message += f" Discontinued since version {max_version} and higher."

            pytest.skip(message)
