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

"""Test job."""

import pytest

from ansys.speos.core.kernel.job import ProtoJob, messages as job_messages
from ansys.speos.core.speos import Speos
from tests.helper import clean_all_dbs, run_job_and_check_state
from tests.kernel.test_scene import create_basic_scene


class FakeJob:
    """Minimal job stand-in for polling helper tests."""

    def __init__(self, states):
        """Initialize a job with the sequence of states to return."""
        self.states = iter(states)
        self.started = False
        self.key = "fake-job"

    def start(self):
        """Mark the fake job as started."""
        self.started = True

    def get_state(self):
        """Return the next protobuf job state."""
        return job_messages.GetState_Response(state=next(self.states))

    def get_error(self):
        """Return a protobuf error message."""
        return ProtoJob(name="test job failed")


def test_run_job_and_check_state_waits_for_terminal_state():
    """Polling should continue until the job finishes."""
    job = FakeJob([job_messages.Job.State.RUNNING, job_messages.Job.State.FINISHED])

    run_job_and_check_state(job, timeout=1, poll_interval=0)

    assert job.started


def test_run_job_and_check_state_times_out():
    """Polling should stop after its configured timeout."""
    job = FakeJob([job_messages.Job.State.RUNNING])

    with pytest.raises(TimeoutError, match="fake-job.*last state: 1"):
        run_job_and_check_state(job, timeout=0, poll_interval=0)


def test_run_job_and_check_state_reports_job_error():
    """An error state should provide an explicit failure."""
    job = FakeJob([job_messages.Job.State.IN_ERROR])

    with pytest.raises(RuntimeError, match="error state"):
        run_job_and_check_state(job, timeout=1, poll_interval=0)


def test_job(speos: Speos):
    """Test the job creation."""
    assert speos.client.healthy is True

    scene = create_basic_scene(speos)
    assert len(scene.get().simulations) == 4

    speos.client.jobs().create(
        message=ProtoJob(
            name="job_dir",
            scene_guid=scene.key,
            simulation_path=scene.get().simulations[0].name,
            direct_mc_simulation_properties=ProtoJob.DirectMCSimulationProperties(
                stop_condition_rays_number=200000, automatic_save_frequency=1800
            ),
        )
    )

    speos.client.jobs().create(
        message=ProtoJob(
            name="job_inv",
            scene_guid=scene.key,
            simulation_path=scene.get().simulations[2].name,
            inverse_mc_simulation_properties=ProtoJob.InverseMCSimulationProperties(
                optimized_propagation_none=ProtoJob.InverseMCSimulationProperties.OptimizedPropagationNone(
                    stop_condition_passes_number=5
                ),
                automatic_save_frequency=1800,
            ),
        )
    )

    speos.client.jobs().create(
        message=ProtoJob(
            name="job_int",
            scene_guid=scene.key,
            simulation_path=scene.get().simulations[3].name,
            interactive_simulation_properties=ProtoJob.InteractiveSimulationProperties(
                light_expert=False, impact_report=False
            ),
        )
    )

    clean_all_dbs(speos.client)


def test_job_actions(speos: Speos):
    """Test the job actions."""
    assert speos.client.healthy is True

    # Create basic scene
    scene = create_basic_scene(speos)
    assert len(scene.get().simulations) == 4

    # Create CPU job for direct simu
    job_dir = speos.client.jobs().create(
        message=ProtoJob(
            name="job_dir",
            scene_guid=scene.key,
            simulation_path=scene.get().simulations[1].name,
            direct_mc_simulation_properties=ProtoJob.DirectMCSimulationProperties(
                stop_condition_rays_number=200000, automatic_save_frequency=1800
            ),
        )
    )

    run_job_and_check_state(job_dir)

    # Verify that results are generated
    assert len(job_dir.get_results().results) == 3

    clean_all_dbs(speos.client)


@pytest.mark.supported_speos_versions(min=251)
def test_job_actions_interactive_simu(speos: Speos):
    """Test the job actions with interactive simulation."""
    assert speos.client.healthy is True

    # Create basic scene
    scene = create_basic_scene(speos)
    assert len(scene.get().simulations) == 4

    # Create CPU job for interactive simu
    job_int = speos.client.jobs().create(
        message=ProtoJob(
            name="job_int",
            scene_guid=scene.key,
            simulation_path=scene.get().simulations[3].name,
            interactive_simulation_properties=ProtoJob.InteractiveSimulationProperties(
                light_expert=False, impact_report=False
            ),
        )
    )
    run_job_and_check_state(job_int)
    assert len(job_int.get_results().results) == 1

    ray_paths = []
    for ray_path in job_int.get_ray_paths():
        ray_paths.append(ray_path)
    assert (
        len(ray_paths) == 3 * 100
    )  # 100 rays per source and three sources are referenced in this simulation

    clean_all_dbs(speos.client)
