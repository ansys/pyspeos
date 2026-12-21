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

"""Unit Test Helper Module.

This module offers some helpers that can be useful in PySpeos unit tests.
For example a method to check file existence depending on if the file is in the docker container or
in local.
"""

from pathlib import Path
import subprocess
import time

import numpy as np

from ansys.speos.core import LOG  # Global logger
from ansys.speos.core.generic.version_checker import server_version_checker
from ansys.speos.core.kernel.job import JobLink, messages as job_messages
from ansys.speos.core.kernel.proto_message_utils import protobuf_message_to_str
from ansys.speos.core.speos import SpeosClient
from tests.conftest import DOCKER_CONTAINER_NAME, IS_DOCKER


def clean_all_dbs(speos_client: SpeosClient):
    """Clean all database entries of a current SpeosRPC client.

    Parameters
    ----------
    speos_client : ansys.speos.core.kernel.client.SpeosClient
        SpeosRPC server client

    Returns
    -------
    None
    """
    for item in (
        speos_client.jobs().list()
        + speos_client.scenes().list()
        + speos_client.simulation_templates().list()
        + speos_client.sensor_templates().list()
        + (
            speos_client.sensor_templates_v2().list()
            if server_version_checker.is_version_supported(2027, 1, 0)
            else []
        )
        + speos_client.source_templates().list()
        + speos_client.intensity_templates().list()
        + speos_client.spectrums().list()
        + speos_client.vop_templates().list()
        + speos_client.sop_templates().list()
        + speos_client.parts().list()
        + speos_client.bodies().list()
        + speos_client.faces().list()
    ):
        item.delete()


def run_job_and_check_state(job: JobLink, timeout: float = 600, poll_interval: float = 2):
    """Run a job and wait for a terminal state.

    Parameters
    ----------
    job:  ansys.speos.core.kernel.job.JobLink
        Job to be run and validated
    timeout : float, optional
        Maximum time to wait for a terminal state, in seconds.
    poll_interval : float, optional
        Time between state checks, in seconds.

    Raises
    ------
    RuntimeError
        If the job enters an error state.
    TimeoutError
        If the job does not reach a terminal state before the timeout.
    """
    job.start()
    deadline = time.monotonic() + timeout
    while True:
        job_state_res = job.get_state()
        LOG.info(protobuf_message_to_str(job_state_res))
        if job_state_res.state in (
            job_messages.Job.State.FINISHED,
            job_messages.Job.State.STOPPED,
        ):
            return
        if job_state_res.state == job_messages.Job.State.IN_ERROR:
            error = job.get_error()
            LOG.error(protobuf_message_to_str(error))
            raise RuntimeError(f"Job entered an error state: {protobuf_message_to_str(error)}")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(
                f"Job {job.key} did not reach a terminal state within {timeout} seconds "
                f"(last state: {job_state_res.state})."
            )
        time.sleep(min(poll_interval, remaining))


def does_file_exist(path):
    """Check file existence.

    Parameters
    ----------
    path (str) - path of the file.

    Returns
    -------
    True if the file exists.

    Return type
    -----------
    bool
    """
    if IS_DOCKER:
        return (
            subprocess.call(
                ["docker", "exec", DOCKER_CONTAINER_NAME, "test", "-f", Path(path).as_posix()]
            )
            == 0
        )
    else:
        return Path(path).exists()


def remove_file(path):
    """Remove file.

    Parameters
    ----------
    path (str) - path of the file.
    """

    def rmtree(f: Path):
        if f.is_file():
            f.unlink()
        else:
            for child in f.iterdir():
                rmtree(child)
            f.rmdir()

    if IS_DOCKER:
        subprocess.call(
            ["docker", "exec", DOCKER_CONTAINER_NAME, "rm", "-rf", Path(path).as_posix()]
        )
    else:
        if Path(path).exists():
            rmtree(Path(path))


def approx_comparison(value1, value2):
    """Approximation comparison for floats."""
    return np.fabs(value1 - value2) < 1e-6


def approx_arrays(value1, values2):
    """Approximation comparison for arrays."""
    return all(np.isclose(value1, values2, atol=1e-4).flatten())
