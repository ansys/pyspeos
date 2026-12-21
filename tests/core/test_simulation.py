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

"""Test basic using simulation."""

import datetime
from pathlib import Path
import platform
import re
from threading import Thread
from time import sleep
from types import SimpleNamespace
import uuid

from ansys.api.speos.job.v2.job_pb2 import Result
from ansys.api.speos.scene.v2 import scene_pb2 as messages
from ansys.api.speos.simulation.v1 import simulation_template_pb2
import pytest

from ansys.speos.core import Body, GeoRef, Project, Speos
from ansys.speos.core.generic.file_transfer import FileTransfer
from ansys.speos.core.generic.general_methods import normalize_vector
from ansys.speos.core.generic.parameters import (
    InverseSimulationParameters,
    OptimizedPropagationAbsoluteParameters,
    OptimizedPropagationRelativeParameters,
    TextureNormalizationTypes,
)
from ansys.speos.core.generic.version_checker import server_version_checker
from ansys.speos.core.sensor import BaseSensor, Sensor3DIrradiance, SensorIrradiance, SensorRadiance
from ansys.speos.core.simulation import (
    BaseSimulation,
    SimulationDirect,
    SimulationInteractive,
    SimulationInverse,
    SimulationVirtualBSDF,
)
from ansys.speos.core.source import SourceLuminaire
from ansys.speos.core.workflow.open_result import export_xmp_to_image
from tests.conftest import IS_DOCKER, local_test_path, test_path
from tests.helper import does_file_exist, remove_file


def _create_source_group_test_prerequisites(
    p: Project,
) -> tuple[SensorIrradiance, SourceLuminaire, SourceLuminaire]:
    """Create prerequisites for source group simulation tests."""
    root_part = p.create_root_part()
    face_1 = root_part.create_body(name="Body.1").create_face(name="Face.1")
    face_1.vertices = [0, 1, 0, 0, 2, 0, 1, 2, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    opt_prop = p.create_optical_property(name="Material.1")
    opt_prop.set_volume_none().set_surface_mirror()
    opt_prop.geometries = [GeoRef.from_native_link(geopath="Body.1")]
    opt_prop.commit()

    sensor = p.create_sensor(name="Irradiance.1", feature_type=SensorIrradiance)
    sensor.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    sensor.commit()

    source_1 = p.create_source(name="Luminaire.1", feature_type=SourceLuminaire)
    source_1.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    source_1.commit()

    source_2 = p.create_source(name="Luminaire.2", feature_type=SourceLuminaire)
    source_2.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    source_2.commit()

    return sensor, source_1, source_2


@pytest.mark.supported_speos_versions(min=271)
def test_load_saved_job_properties_over_rpc(speos: Speos):
    """Test direct and inverse saved-job restoration through Speos RPC."""
    project_dir = Path(test_path) / f"JobLoad.{uuid.uuid4().hex}"
    projects = []
    try:
        project = Project(
            speos=speos,
            path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
        )
        projects.append(project)

        direct = project.find(name="Prism", feature_type=SimulationDirect)[0]
        direct.stop_condition_rays_number = 123456
        direct.stop_condition_duration = 789
        direct.automatic_save_frequency = 92
        direct_export = project_dir / "direct"
        direct.export(direct_export)
        direct_file = direct_export / "Prism.speos" / "Prism.speos"
        assert does_file_exist(direct_file)

        loaded_direct_project = Project(speos=speos, path=str(direct_file))
        projects.append(loaded_direct_project)
        loaded_direct = loaded_direct_project.find(name="Prism", feature_type=SimulationDirect)[0]
        assert loaded_direct._job_loaded_from_file
        assert loaded_direct._job is loaded_direct_project._loaded_jobs["Prism"]
        assert loaded_direct.job_link is None
        assert loaded_direct.stop_condition_rays_number == 123456
        assert loaded_direct.stop_condition_duration == 789
        assert loaded_direct.automatic_save_frequency == 92

        direct_resave = project_dir / "direct-resave"
        loaded_direct.export(direct_resave)
        direct_resaved_file = direct_resave / "Prism.speos" / "Prism.speos"
        assert does_file_exist(direct_resaved_file)
        roundtrip_project = Project(speos=speos, path=str(direct_resaved_file))
        projects.append(roundtrip_project)
        roundtrip_direct = roundtrip_project.find(name="Prism", feature_type=SimulationDirect)[0]
        assert roundtrip_direct.stop_condition_rays_number == 123456
        assert roundtrip_direct.stop_condition_duration == 789
        assert roundtrip_direct.automatic_save_frequency == 92

        inverse_name = f"Inverse.JobLoad.{uuid.uuid4().hex}"
        inverse = project.create_simulation(inverse_name, feature_type=SimulationInverse)
        inverse.source_paths = [source._name for source in project.sources]
        inverse.sensor_paths = [sensor._name for sensor in project.sensors]
        inverse.stop_condition_duration = 654
        inverse.automatic_save_frequency = 87
        optimized = inverse.set_optimized_propagation_relative()
        optimized.min_pass_number = 23
        optimized.relative_value = 41
        inverse.commit()

        inverse_export = project_dir / "inverse"
        inverse.export(inverse_export)
        inverse_file = inverse_export / f"{inverse_name}.speos" / f"{inverse_name}.speos"
        assert does_file_exist(inverse_file)
        loaded_inverse_project = Project(speos=speos, path=str(inverse_file))
        projects.append(loaded_inverse_project)
        loaded_inverse = loaded_inverse_project.find(
            name=inverse_name, feature_type=SimulationInverse
        )[0]
        assert loaded_inverse._job_loaded_from_file
        assert loaded_inverse._job is loaded_inverse_project._loaded_jobs[inverse_name]
        assert loaded_inverse.stop_condition_passes_number is None
        assert loaded_inverse.stop_condition_duration == 654
        assert loaded_inverse.automatic_save_frequency == 87
        loaded_optimized = loaded_inverse.set_optimized_propagation_relative()
        assert loaded_optimized.min_pass_number == 23
        assert loaded_optimized.relative_value == 41
    finally:
        for loaded_project in reversed(projects):
            loaded_project.delete()
        remove_file(project_dir)


def _validate_source_groups_support_or_skip() -> None:
    """Return the committed simulation or skip if the current server ignores source groups."""
    check_version = server_version_checker.is_version_supported(2026, 1, 2)
    if not check_version:
        pytest.skip("Current Speos server is not supporting source group.")


def test_source_group_api_local_validation(monkeypatch):
    """Test source group API logic in isolation without any Speos server connection."""
    monkeypatch.setattr(server_version_checker, "_version", None)

    sim = BaseSimulation.__new__(BaseSimulation)
    sim._project = None
    sim._simulation_instance = messages.Scene.SimulationInstance(name="Direct.SourceGroups")

    sim.source_paths = ["source.1", "source.2"]

    source_group = sim.add_source_group(name="Group.1", source_paths=["source.1"])
    assert source_group.name == "Group.1"
    assert source_group.source_paths == ["source.1"]
    assert len(sim.source_groups) == 1

    sim.source_groups[0].source_paths = ["source.1", "source.2"]
    assert sim.source_groups[0].source_paths == ["source.1", "source.2"]

    with pytest.raises(ValueError, match="Source group paths must be included"):
        sim.add_source_group(name="Group.2", source_paths=["source.3"])

    with pytest.raises(ValueError, match="Source group paths must be included"):
        sim.source_paths = ["source.1"]
    assert sim.source_paths == ["source.1", "source.2"]

    sim.remove_source_group("Group.1")
    assert sim.source_groups == []

    monkeypatch.setattr(server_version_checker, "_version", "2025.2.0")
    with pytest.raises(
        NotImplementedError, match="needs a Speos Version of 2026 R1 SP2 or higher."
    ):
        sim.add_source_group(name="Group.Unsupported", source_paths=["source.1"])


def test_sensor_paths_local_validation_is_atomic():
    """Reject invalid sensor path values without updating the instance."""
    sim = BaseSimulation.__new__(BaseSimulation)
    sim._simulation_instance = messages.Scene.SimulationInstance(name="Direct.SensorPaths")

    sim.sensor_paths = ["sensor.1"]
    assert sim.sensor_paths == ["sensor.1"]

    class TestSensor(BaseSensor):
        def _fill_parameters(self):
            pass

    sensor = TestSensor.__new__(TestSensor)
    sensor._name = "sensor.2"
    sim.sensor_paths = [sensor]
    assert sim.sensor_paths == ["sensor.2"]

    with pytest.raises(TypeError, match="Sensor_paths values must be strings or BaseSensor"):
        sim.sensor_paths = ["sensor.3", object()]

    assert sim.sensor_paths == ["sensor.2"]


@pytest.mark.supported_speos_versions(min=251)
def test_create_direct(speos: Speos):
    """Test creation of Direct Simulation."""
    p = Project(speos=speos)

    # Default value
    sim1 = p.create_simulation(name="Direct.1")
    assert sim1._simulation_template.HasField("direct_mc_simulation_template")
    simulation_template = sim1._simulation_template.direct_mc_simulation_template
    assert simulation_template.geom_distance_tolerance == 0.01
    assert simulation_template.max_impact == 100
    assert simulation_template.colorimetric_standard == simulation_template_pb2.CIE_1931
    assert simulation_template.dispersion is True
    assert simulation_template.fast_transmission_gathering is False
    assert simulation_template.ambient_material_uri == ""
    assert simulation_template.HasField("weight")
    assert simulation_template.weight.minimum_energy_percentage == 0.005
    assert len(sim1._simulation_instance.sensor_paths) == 0
    assert len(sim1._simulation_instance.source_paths) == 0
    assert len(sim1._simulation_instance.geometries.geo_paths) == 0
    assert sim1._job.HasField("direct_mc_simulation_properties")
    assert sim1._job.direct_mc_simulation_properties.HasField("stop_condition_rays_number")
    assert sim1._job.direct_mc_simulation_properties.stop_condition_rays_number == 200000
    assert sim1._job.direct_mc_simulation_properties.HasField("stop_condition_duration") is False
    assert sim1._job.direct_mc_simulation_properties.automatic_save_frequency == 1800

    assert sim1.set_weight().minimum_energy_percentage == 0.005
    assert sim1.dispersion is True
    assert sim1.ambient_material_file_uri == ""
    assert sim1.stop_condition_rays_number == 200000
    assert sim1.stop_condition_duration is None
    assert sim1.automatic_save_frequency == 1800
    assert sim1.sensor_paths == []
    assert sim1.source_paths == []

    # Change value
    # geom_distance_tolerance
    sim1.geom_distance_tolerance = 0.1
    assert simulation_template.geom_distance_tolerance == 0.1

    # max_impact
    sim1.max_impact = 200
    assert simulation_template.max_impact == 200

    # weight - minimum_energy_percentage
    sim1.set_weight_none()
    assert simulation_template.HasField("weight") is False

    sim1.set_weight().minimum_energy_percentage = 0.7
    assert simulation_template.HasField("weight")
    assert simulation_template.weight.minimum_energy_percentage == 0.7

    # colorimetric_standard
    sim1.set_colorimetric_standard_CIE_1964()
    assert simulation_template.colorimetric_standard == simulation_template_pb2.CIE_1964

    # dispersion
    sim1.dispersion = False
    assert simulation_template.dispersion is False

    # ambient_material_uri
    sim1.ambient_material_file_uri = Path(test_path) / "AIR.material"
    assert simulation_template.ambient_material_uri.endswith("AIR.material")

    # stop_condition_rays_number
    sim1.stop_condition_rays_number = None
    assert sim1._job.direct_mc_simulation_properties.HasField("stop_condition_rays_number") is False

    # stop_condition_duration
    sim1.stop_condition_duration = 600
    assert sim1._job.direct_mc_simulation_properties.HasField("stop_condition_duration")
    assert sim1._job.direct_mc_simulation_properties.stop_condition_duration == 600

    # automatic_save_frequency
    sim1.automatic_save_frequency = 3200
    assert sim1._job.direct_mc_simulation_properties.automatic_save_frequency == 3200

    # sensor_paths
    sim1.sensor_paths = ["sensor.1", "sensor.2"]
    assert sim1._simulation_instance.sensor_paths == ["sensor.1", "sensor.2"]

    # source_paths
    sim1.source_paths = ["source.1"]
    assert sim1._simulation_instance.source_paths == ["source.1"]

    # geometries
    # sim1.set_geometries(
    #    geometries=[
    #        GeoRef.from_native_link(geopath="mybody1"),
    #        GeoRef.from_native_link(geopath="mybody2"),
    #        GeoRef.from_native_link(geopath="mybody3"),
    #    ]
    # )
    # assert sim1._simulation_instance.geometries.geo_paths == ["mybody1", "mybody2", "mybody3"]

    sim1.delete()


@pytest.mark.supported_speos_versions(min=261)
def test_source_groups_commit_and_reset(speos: Speos):
    """Test source groups with commit, validation, and reset."""
    _validate_source_groups_support_or_skip()
    p = Project(speos=speos)
    sensor, source_1, source_2 = _create_source_group_test_prerequisites(p)

    sim = p.create_simulation(name="Direct.SourceGroups", feature_type=SimulationDirect)
    sim.sensor_paths = [sensor]
    sim.source_paths = [source_1, source_2]

    source_group = sim.add_source_group(name="Group.1", source_paths=[source_1])
    assert source_group.name == "Group.1"
    assert source_group.source_paths == [source_1._name]
    assert len(sim.source_groups) == 1
    assert sim.source_groups[0].name == "Group.1"

    sim.source_groups[0].source_paths = [source_1, source_2]
    assert sim.source_groups[0].source_paths == [
        source_1._name,
        source_2._name,
    ]

    with pytest.raises(ValueError, match="Source group paths must be included"):
        sim.add_source_group(name="Group.2", source_paths=["Unknown.Source"])

    sim.commit()
    assert sim.source_groups[0].source_paths == [
        source_1._name,
        source_2._name,
    ]

    sim.clear_source_groups()
    assert sim.source_groups == []

    sim.reset()
    assert len(sim.source_groups) == 1
    assert sim.source_groups[0].name == "Group.1"
    assert sim.source_groups[0].source_paths == [source_1._name, source_2._name]

    with pytest.raises(ValueError, match="Source group paths must be included"):
        sim.source_paths = [source_1._name]

    sim.remove_source_group("Group.1")
    assert sim.source_groups == []
    sim.delete()


@pytest.mark.supported_speos_versions(min=261)
def test_load_source_groups_from_exported_file(speos: Speos):
    """Test loading source groups from an exported simulation file."""
    export_root = Path(test_path) / "source_group_export"
    remove_file(str(export_root))

    try:
        _validate_source_groups_support_or_skip()
        p = Project(speos=speos)
        sensor, source_1, source_2 = _create_source_group_test_prerequisites(p)

        sim = p.create_simulation(name="Direct.SourceGroups.Export", feature_type=SimulationDirect)
        sim.sensor_paths = [sensor]
        sim.source_paths = [source_1, source_2]
        sim.add_source_group(name="Group.Export", source_paths=[source_1, source_2])
        sim.commit()
        sim.export(export_path=export_root)

        exported_path = (
            export_root / f"{sim.get(key='name')}.speos" / f"{sim.get(key='name')}.speos"
        )
        assert does_file_exist(str(exported_path))

        loaded_project = Project(speos=speos, path=str(exported_path))
        loaded_sim = loaded_project.find(
            name="Direct.SourceGroups.Export",
            feature_type=SimulationDirect,
        )[0]

        assert loaded_sim.source_paths == [source_1._name, source_2._name]
        assert len(loaded_sim.source_groups) == 1
        assert loaded_sim.source_groups[0].name == "Group.Export"
        assert loaded_sim.source_groups[0].source_paths == [source_1._name, source_2._name]
    finally:
        remove_file(str(export_root))


@pytest.mark.supported_speos_versions(min=251)
def test_create_inverse(speos: Speos):
    """Test creation of Inverse Simulation."""
    p = Project(speos=speos)

    # Default value
    sim1 = p.create_simulation(name="Inverse.1", feature_type=SimulationInverse)
    assert sim1._simulation_template.HasField("inverse_mc_simulation_template")
    simulation_template = sim1._simulation_template.inverse_mc_simulation_template
    assert simulation_template.geom_distance_tolerance == 0.01
    assert simulation_template.max_impact == 100
    assert simulation_template.colorimetric_standard == simulation_template_pb2.CIE_1931
    assert simulation_template.HasField("weight")
    assert simulation_template.weight.minimum_energy_percentage == 0.005
    assert simulation_template.dispersion is False
    assert simulation_template.splitting is False
    assert simulation_template.number_of_gathering_rays_per_source == 1
    assert simulation_template.maximum_gathering_error == 0
    assert simulation_template.fast_transmission_gathering is False
    assert simulation_template.ambient_material_uri == ""
    assert len(sim1._simulation_instance.sensor_paths) == 0
    assert len(sim1._simulation_instance.source_paths) == 0
    assert len(sim1._simulation_instance.geometries.geo_paths) == 0
    assert sim1._job.HasField("inverse_mc_simulation_properties")
    assert sim1._job.inverse_mc_simulation_properties.HasField("optimized_propagation_none")
    assert (
        sim1._job.inverse_mc_simulation_properties.optimized_propagation_none.stop_condition_passes_number
        == 5
    )
    assert sim1._job.inverse_mc_simulation_properties.HasField("stop_condition_duration") is False
    assert sim1._job.inverse_mc_simulation_properties.automatic_save_frequency == 1800
    assert sim1.set_weight().minimum_energy_percentage == 0.005
    assert sim1.dispersion is False
    assert sim1.splitting is False
    assert sim1.number_of_gathering_rays_per_source == 1
    assert sim1.maximum_gathering_error == 0
    assert sim1.ambient_material_file_uri == ""
    assert sim1.stop_condition_passes_number == 5
    assert sim1.stop_condition_duration is None
    assert sim1.automatic_save_frequency == 1800
    assert sim1.sensor_paths == []
    assert sim1.source_paths == []

    # Change value
    # geom_distance_tolerance
    sim1.geom_distance_tolerance = 0.1
    assert simulation_template.geom_distance_tolerance == 0.1

    # max_impact
    sim1.max_impact = 200
    assert simulation_template.max_impact == 200

    # weight - minimum_energy_percentage
    sim1.set_weight_none()
    assert simulation_template.HasField("weight") is False

    sim1.set_weight().minimum_energy_percentage = 0.7

    assert simulation_template.HasField("weight")
    assert simulation_template.weight.minimum_energy_percentage == 0.7

    # colorimetric_standard
    sim1.set_colorimetric_standard_CIE_1964()
    assert simulation_template.colorimetric_standard == simulation_template_pb2.CIE_1964

    # dispersion
    sim1.dispersion = True
    assert simulation_template.dispersion is True

    # splitting
    sim1.splitting = True
    assert simulation_template.splitting is True

    # number_of_gathering_rays_per_source
    sim1.number_of_gathering_rays_per_source = 2
    assert simulation_template.number_of_gathering_rays_per_source == 2

    # maximum_gathering_error
    sim1.maximum_gathering_error = 3
    assert simulation_template.maximum_gathering_error == 3

    # ambient_material_uri
    sim1.ambient_material_file_uri = Path(test_path) / "AIR.material"
    assert simulation_template.ambient_material_uri.endswith("AIR.material")

    # stop_condition_passes_number
    sim1.stop_condition_passes_number = None
    assert sim1.stop_condition_passes_number is None

    assert sim1._job.inverse_mc_simulation_properties.HasField("optimized_propagation_none") is True
    assert (
        sim1._job.inverse_mc_simulation_properties.optimized_propagation_none.HasField(
            "stop_condition_passes_number"
        )
        is False
    )

    # stop_condition_duration
    sim1.stop_condition_duration = 50
    assert sim1._job.inverse_mc_simulation_properties.HasField("stop_condition_duration")
    assert sim1._job.inverse_mc_simulation_properties.stop_condition_duration == 50

    # automatic_save_frequency
    sim1.automatic_save_frequency = 5000
    assert sim1._job.inverse_mc_simulation_properties.automatic_save_frequency == 5000

    # sensor_paths
    sim1.sensor_paths = ["sensor.1", "sensor.2"]
    assert sim1._simulation_instance.sensor_paths == ["sensor.1", "sensor.2"]

    # source_paths
    sim1.source_paths = ["source.1"]
    assert sim1._simulation_instance.source_paths == ["source.1"]

    # geometries
    # sim1.set_geometries(
    #    geometries=[
    #        GeoRef.from_native_link(geopath="mybody1"),
    #        GeoRef.from_native_link(geopath="mybody2"),
    #        GeoRef.from_native_link(geopath="mybody3"),
    #    ]
    # )
    # assert sim1._simulation_instance.geometries.geo_paths == ["mybody1", "mybody2", "mybody3"]

    sim1.delete()


@pytest.mark.supported_speos_versions(min=251)
def test_create_inverse_simulation_optimized_propagation_settings(speos: Speos):
    """Test the optimized propagation settings for Inverse Simulation."""
    p = Project(speos=speos)
    default_relative_parameters = OptimizedPropagationRelativeParameters()
    default_absolute_parameters = OptimizedPropagationAbsoluteParameters()

    # Default value: no optimized propagation
    sim1 = p.create_simulation(name="Inverse.1", feature_type=SimulationInverse)
    properties = sim1._job.inverse_mc_simulation_properties
    assert properties.HasField("optimized_propagation_none")
    assert sim1.stop_condition_passes_number == 5

    # Switch to relative optimized propagation
    relative = sim1.set_optimized_propagation_relative()
    assert properties.HasField("optimized_propagation_relative")
    assert not properties.HasField("optimized_propagation_none")
    # stop_condition_passes_number is no longer relevant
    assert sim1.stop_condition_passes_number is None

    assert relative.min_pass_number == default_relative_parameters.min_pass_number
    assert relative.relative_value == default_relative_parameters.stop_condition_relative_value
    assert (
        properties.optimized_propagation_relative.min_pass_number
        == default_relative_parameters.min_pass_number
    )
    assert (
        properties.optimized_propagation_relative.stop_condition_relative_value
        == default_relative_parameters.stop_condition_relative_value
    )

    # Values are kept when the setter is called again
    relative.min_pass_number = 42
    relative.relative_value = 7
    assert sim1.set_optimized_propagation_relative().min_pass_number == 42
    assert sim1.set_optimized_propagation_relative().relative_value == 7

    # Switch to absolute optimized propagation
    absolute = sim1.set_optimized_propagation_absolute()
    assert properties.HasField("optimized_propagation_absolute")
    assert not properties.HasField("optimized_propagation_relative")

    assert absolute.min_pass_number == default_absolute_parameters.min_pass_number
    assert absolute.absolute_value == default_absolute_parameters.stop_condition_absolute_value
    assert (
        properties.optimized_propagation_absolute.min_pass_number
        == default_absolute_parameters.min_pass_number
    )
    assert (
        properties.optimized_propagation_absolute.stop_condition_absolute_value
        == default_absolute_parameters.stop_condition_absolute_value
    )

    absolute.min_pass_number = 24
    absolute.absolute_value = 3
    assert sim1.set_optimized_propagation_absolute().min_pass_number == 24
    assert sim1.set_optimized_propagation_absolute().absolute_value == 3

    # Setting the passes number switches back to no optimized propagation
    sim1.stop_condition_passes_number = 12
    assert properties.HasField("optimized_propagation_none")
    assert not properties.HasField("optimized_propagation_absolute")
    assert sim1.stop_condition_passes_number == 12

    sim1.stop_condition_passes_number = 2
    assert properties.HasField("optimized_propagation_none")
    assert properties.optimized_propagation_none.HasField("stop_condition_passes_number") is True

    sim1.delete()

    # Creation with parameter data classes
    default_inverse_parameters = InverseSimulationParameters()
    default_inverse_parameters.stop_condition_passes_number = (
        OptimizedPropagationRelativeParameters(min_pass_number=150, stop_condition_relative_value=5)
    )
    sim2 = p.create_simulation(
        name="Inverse.2", feature_type=SimulationInverse, parameters=default_inverse_parameters
    )
    assert sim2._job.inverse_mc_simulation_properties.HasField("optimized_propagation_relative")
    assert sim2.set_optimized_propagation_relative().min_pass_number == 150
    assert sim2.set_optimized_propagation_relative().relative_value == 5
    sim2.delete()

    default_inverse_parameters.stop_condition_passes_number = (
        OptimizedPropagationAbsoluteParameters(min_pass_number=250, stop_condition_absolute_value=8)
    )
    sim3 = p.create_simulation(
        name="Inverse.3", feature_type=SimulationInverse, parameters=default_inverse_parameters
    )
    assert sim3._job.inverse_mc_simulation_properties.HasField("optimized_propagation_absolute")
    assert sim3.set_optimized_propagation_absolute().min_pass_number == 250
    assert sim3.set_optimized_propagation_absolute().absolute_value == 8
    sim3.delete()

    # Inner classes cannot be instantiated outside of the parent class scope
    with pytest.raises(RuntimeError):
        SimulationInverse.OptimizedPropagationRelative(propagation_relative=None)
    with pytest.raises(RuntimeError):
        SimulationInverse.OptimizedPropagationAbsolute(propagation_absolute=None)


# @pytest.mark.supported_speos_versions(min=271)
# @pytest.mark.parametrize("file_name", ["Inverse_relative", "Inverse_absolute"])
# def test_load_inverse_simulation_optimized_propagation(speos: Speos, file_name: str):
#     """Test loading inverse simulations saved with optimized propagation stop conditions.
#
#     ``Inverse_relative.speos`` and ``Inverse_absolute.speos`` contain a single inverse simulation
#     using respectively the relative and the absolute optimized propagation stop condition
#
#     Notes
#     -----
#     The optimized propagation stop condition belongs to the job, which is not part of the scene.
#     Therefore, loading a ``.speos`` file restores the simulation template and instance, but the
#     stop condition itself has to be set again on the loaded simulation.
#     Starting from 271, the job information related to minimum number of passes used by optimized
#      propagation is kept in the job template.
#     """
#     p = Project(
#         speos=speos,
#         path=str(Path(test_path) / "Inverse_simu.speos" / f"{file_name}.speos"),
#     )
#
#     # The inverse simulation is correctly loaded as a SimulationInverse feature
#     simulations = p.find(name=".*", name_regex=True, feature_type=SimulationInverse)
#     assert len(simulations) == 1
#     sim = simulations[0]
#     assert sim._name == file_name
#     assert sim._simulation_template.HasField("inverse_mc_simulation_template")
#
#     # Starting from 271, the job information is kept in the job
#     properties = sim._job.inverse_mc_simulation_properties
#     if file_name == "Inverse_relative":
#         relative = sim.set_optimized_propagation_relative()
#         assert relative.min_pass_number == 300
#         assert relative.relative_value == 6
#         assert properties.HasField("optimized_propagation_relative")
#         assert not properties.HasField("optimized_propagation_none")
#         assert not properties.HasField("optimized_propagation_absolute")
#         assert properties.optimized_propagation_relative.min_pass_number == 300
#         assert properties.optimized_propagation_relative.stop_condition_relative_value == 6
#     else:
#         absolute = sim.set_optimized_propagation_absolute()
#         assert absolute.min_pass_number == 300
#         assert absolute.absolute_value == 2
#         assert properties.HasField("optimized_propagation_absolute")
#         assert not properties.HasField("optimized_propagation_none")
#         assert not properties.HasField("optimized_propagation_relative")
#         assert properties.optimized_propagation_absolute.min_pass_number == 300
#         assert properties.optimized_propagation_absolute.stop_condition_absolute_value == 2
#
#     # The stop condition is kept when the simulation is committed
#     sim.commit()
#     assert sim._job.inverse_mc_simulation_properties == properties


@pytest.mark.supported_speos_versions(min=251)
def test_create_interactive(speos: Speos):
    """Test creation of Interactive Simulation."""
    p = Project(speos=speos)

    # Default value
    sim1 = p.create_simulation(name="Interactive.1", feature_type=SimulationInteractive)
    assert sim1._simulation_template.HasField("interactive_simulation_template")
    assert sim1._simulation_template.interactive_simulation_template.geom_distance_tolerance == 0.01
    assert sim1._simulation_template.interactive_simulation_template.max_impact == 100
    assert (
        sim1._simulation_template.interactive_simulation_template.colorimetric_standard
        == simulation_template_pb2.CIE_1931
    )
    assert sim1._simulation_template.interactive_simulation_template.HasField("weight")
    assert (
        sim1._simulation_template.interactive_simulation_template.weight.minimum_energy_percentage
        == 0.005
    )
    assert sim1._simulation_template.interactive_simulation_template.ambient_material_uri == ""
    assert len(sim1._simulation_instance.sensor_paths) == 0
    assert len(sim1._simulation_instance.source_paths) == 0
    assert len(sim1._simulation_instance.geometries.geo_paths) == 0
    assert sim1._job.HasField("interactive_simulation_properties")
    assert len(sim1._job.interactive_simulation_properties.rays_number_per_sources) == 0
    assert sim1._job.interactive_simulation_properties.light_expert is False
    assert sim1._job.interactive_simulation_properties.impact_report is False

    assert sim1.set_weight().minimum_energy_percentage == 0.005
    assert sim1.ambient_material_file_uri == ""
    assert sim1.rays_number_per_sources == []
    assert sim1.light_expert is False
    assert sim1.impact_report is False
    assert sim1.sensor_paths == []
    assert sim1.source_paths == []

    # Change value
    # geom_distance_tolerance
    sim1.geom_distance_tolerance = 0.1
    assert sim1._simulation_template.interactive_simulation_template.geom_distance_tolerance == 0.1

    # max_impact
    sim1.max_impact = 200
    assert sim1._simulation_template.interactive_simulation_template.max_impact == 200

    # weight - minimum_energy_percentage
    sim1.set_weight_none()
    assert sim1._simulation_template.interactive_simulation_template.HasField("weight") is False

    sim1.set_weight().minimum_energy_percentage = 0.7

    assert sim1._simulation_template.interactive_simulation_template.HasField("weight")
    assert (
        sim1._simulation_template.interactive_simulation_template.weight.minimum_energy_percentage
        == 0.7
    )

    # colorimetric_standard
    sim1.set_colorimetric_standard_CIE_1964()
    assert (
        sim1._simulation_template.interactive_simulation_template.colorimetric_standard
        == simulation_template_pb2.CIE_1964
    )

    # ambient_material_uri
    sim1.ambient_material_file_uri = Path(test_path) / "AIR.material"

    assert sim1._simulation_template.interactive_simulation_template.ambient_material_uri.endswith(
        "AIR.material"
    )

    # rays_number_per_sources
    sim1.rays_number_per_sources = [
        SimulationInteractive.RaysNumberPerSource(source_path="Source.1", rays_nb=50),
        SimulationInteractive.RaysNumberPerSource(source_path="Source.2", rays_nb=150),
    ]
    assert len(sim1._job.interactive_simulation_properties.rays_number_per_sources) == 2
    assert (
        sim1._job.interactive_simulation_properties.rays_number_per_sources[0].source_path
        == "Source.1"
    )
    assert sim1._job.interactive_simulation_properties.rays_number_per_sources[0].rays_nb == 50
    assert (
        sim1._job.interactive_simulation_properties.rays_number_per_sources[1].source_path
        == "Source.2"
    )
    assert sim1._job.interactive_simulation_properties.rays_number_per_sources[1].rays_nb == 150

    sim1.rays_number_per_sources = []
    assert len(sim1._job.interactive_simulation_properties.rays_number_per_sources) == 0

    # light_expert
    sim1.light_expert = True
    assert sim1._job.interactive_simulation_properties.light_expert is True

    # impact_report
    sim1.impact_report = True
    assert sim1._job.interactive_simulation_properties.impact_report is True

    # sensor_paths
    sim1.sensor_paths = ["sensor.1", "sensor.2"]
    assert sim1._simulation_instance.sensor_paths == ["sensor.1", "sensor.2"]

    # source_paths
    sim1.source_paths = ["source.1"]
    assert sim1._simulation_instance.source_paths == ["source.1"]

    # geometries
    # sim1.set_geometries(
    #    geometries=[
    #        GeoRef.from_native_link(geopath="mybody1"),
    #        GeoRef.from_native_link(geopath="mybody2"),
    #        GeoRef.from_native_link(geopath="mybody3"),
    #    ]
    # )
    # assert sim1._simulation_instance.geometries.geo_paths == ["mybody1", "mybody2", "mybody3"]

    sim1.delete()


@pytest.mark.supported_speos_versions(max=251)
def test_create_virtual_bsdf_bench_unsupported(speos: Speos):
    """Test creation of Virtual BSDF Bench Simulation on unsupported Speos versions."""
    p = Project(speos=speos)
    with pytest.raises(NotImplementedError, match="needs a Speos Version of 25 R2 SP1 or higher."):
        p.create_simulation("virtual_bsdf_bench_1", feature_type=SimulationVirtualBSDF)


@pytest.mark.supported_speos_versions(min=252)
def test_create_virtual_bsdf_bench(speos: Speos):
    """Test creation of Virtual BSDF Bench Simulation."""
    p = Project(speos=speos)
    vbb = p.create_simulation("virtual_bsdf_bench_1", feature_type=SimulationVirtualBSDF)

    # Check default properties
    # Check backend property
    assert vbb._simulation_template.HasField("virtual_bsdf_bench_simulation_template")
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.geom_distance_tolerance
        == 0.01
    )
    assert vbb._simulation_template.virtual_bsdf_bench_simulation_template.max_impact == 100
    assert vbb._simulation_template.virtual_bsdf_bench_simulation_template.HasField("weight")
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.weight.minimum_energy_percentage
        == 0.005
    )
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.colorimetric_standard
        is simulation_template_pb2.CIE_1931
    )
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.wavelengths_range.w_start
        == 400
    )
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.wavelengths_range.w_end
        == 700
    )
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.wavelengths_range.w_sampling
        == 13
    )
    assert vbb._simulation_instance.vbb_properties.axis_system[:] == [
        0,
        0,
        0,
        1,
        0,
        0,
        0,
        1,
        0,
        0,
        0,
        1,
    ]
    assert vbb._simulation_instance.vbb_properties.analysis_x_ratio == 100
    assert vbb._simulation_instance.vbb_properties.analysis_y_ratio == 100

    # Check mode and source settings
    assert vbb._simulation_template.virtual_bsdf_bench_simulation_template.HasField(
        "all_characteristics"
    )
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.all_characteristics
    )
    assert backend_properties.is_bsdf180 is False
    assert backend_properties.sensor_reflection_and_transmission is False
    assert backend_properties.HasField("no_iridescence")
    assert backend_properties.no_iridescence.HasField("isotropic")
    assert backend_properties.no_iridescence.isotropic.HasField("uniform_isotropic")
    assert backend_properties.no_iridescence.isotropic.uniform_isotropic.theta_sampling == 18

    # Check sensor settings
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.sensor.integration_angle
        == 2
    )
    assert vbb._simulation_template.virtual_bsdf_bench_simulation_template.sensor.HasField(
        "uniform"
    )
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.sensor.uniform.theta_sampling
        == 45
    )
    assert (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.sensor.uniform.phi_sampling
        == 180
    )

    # Check frontend property
    assert vbb.geom_distance_tolerance == 0.01
    assert vbb.max_impact == 100
    assert vbb.integration_angle == 2
    assert vbb.axis_system == [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert vbb.analysis_x_ratio == 100
    assert vbb.analysis_y_ratio == 100
    assert vbb.set_wavelengths_range().start == 400
    assert vbb.set_wavelengths_range().end == 700
    assert vbb.set_wavelengths_range().sampling == 13
    assert vbb.set_mode_all_characteristics().is_bsdf180 is False
    assert vbb.set_mode_all_characteristics().reflection_and_transmission is False
    assert (
        vbb.set_mode_all_characteristics()
        .set_non_iridescence()
        .set_isotropic()
        .set_uniform()
        .theta_sampling
        == 18
    )
    assert vbb.set_sensor_sampling_uniform().theta_sampling == 45
    assert vbb.set_sensor_sampling_uniform().phi_sampling == 180

    # Change isotropic adaptive source sampling
    vbb.set_mode_all_characteristics().set_non_iridescence().set_isotropic().set_adaptive()
    # Check backend properties
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.all_characteristics
    )
    assert backend_properties.no_iridescence.isotropic.HasField("adaptive")
    assert backend_properties.no_iridescence.isotropic.adaptive.file_uri == ""
    # Check frontend properties
    assert (
        vbb.set_mode_all_characteristics()
        .set_non_iridescence()
        .set_isotropic()
        .set_adaptive()
        .adaptive_uri
        == ""
    )

    # Check if properties are saved
    vbb.set_mode_all_characteristics().set_non_iridescence().set_isotropic()
    # Check backend properties
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.all_characteristics
    )
    assert backend_properties.no_iridescence.isotropic.HasField("adaptive")
    assert backend_properties.no_iridescence.isotropic.adaptive.file_uri == ""
    # Check frontend properties
    assert (
        vbb.set_mode_all_characteristics()
        .set_non_iridescence()
        .set_isotropic()
        .set_adaptive()
        .adaptive_uri
        == ""
    )

    # Change back to isotropic uniform source sampling
    vbb.set_mode_all_characteristics().set_non_iridescence().set_isotropic().set_uniform()
    # Check backend properties
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.all_characteristics
    )
    assert backend_properties.no_iridescence.isotropic.HasField("uniform_isotropic")
    # Check frontend properties
    assert backend_properties.no_iridescence.isotropic.uniform_isotropic.theta_sampling == 18

    # Change anisotropic uniform
    vbb.set_mode_all_characteristics().set_non_iridescence().set_anisotropic()
    # Check backend properties
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.all_characteristics
    )
    assert backend_properties.no_iridescence.HasField("anisotropic")
    assert backend_properties.no_iridescence.anisotropic.HasField("uniform_anisotropic")
    assert backend_properties.no_iridescence.anisotropic.uniform_anisotropic.theta_sampling == 18
    assert backend_properties.no_iridescence.anisotropic.uniform_anisotropic.phi_sampling == 36
    assert backend_properties.no_iridescence.anisotropic.uniform_anisotropic.symmetry_type == 1
    # Check frontend properties
    assert (
        vbb.set_mode_all_characteristics()
        .set_non_iridescence()
        .set_anisotropic()
        .set_uniform()
        .theta_sampling
        == 18
    )
    assert (
        vbb.set_mode_all_characteristics()
        .set_non_iridescence()
        .set_anisotropic()
        .set_uniform()
        .phi_sampling
        == 36
    )

    # Change anisotropic adaptive
    vbb.set_mode_all_characteristics().set_non_iridescence().set_anisotropic().set_adaptive()
    # Check backend properties
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.all_characteristics
    )
    assert backend_properties.no_iridescence.anisotropic.HasField("adaptive")
    assert backend_properties.no_iridescence.anisotropic.adaptive.file_uri == ""
    # Check frontend properties
    assert (
        vbb.set_mode_all_characteristics()
        .set_non_iridescence()
        .set_anisotropic()
        .set_adaptive()
        .adaptive_uri
        == ""
    )

    # Change color depending on viewing angle
    vbb.set_mode_all_characteristics().set_iridescence()
    # Check backend properties
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.all_characteristics
    )
    assert backend_properties.HasField("iridescence")
    assert backend_properties.iridescence.HasField("uniform_isotropic")
    assert backend_properties.iridescence.uniform_isotropic.theta_sampling == 18
    # Check frontend properties
    assert vbb.set_mode_all_characteristics().set_iridescence().set_uniform().theta_sampling == 18

    # Change color depending on viewing angle with adaptive source sampling
    vbb.set_mode_all_characteristics().set_iridescence().set_adaptive()
    # Check backend properties
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.all_characteristics
    )
    assert backend_properties.iridescence.HasField("adaptive")
    assert backend_properties.iridescence.adaptive.file_uri == ""
    # Check frontend properties
    assert vbb.set_mode_all_characteristics().set_iridescence().set_adaptive().adaptive_uri == ""

    # Change mode to surface roughness only
    vbb.set_mode_roughness_only()
    # Check backend property
    assert not vbb._simulation_template.virtual_bsdf_bench_simulation_template.HasField(
        "all_characteristics"
    )
    assert vbb._simulation_template.virtual_bsdf_bench_simulation_template.HasField(
        "roughness_only"
    )
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.roughness_only
    )
    assert backend_properties.HasField("uniform_isotropic")
    assert backend_properties.uniform_isotropic.theta_sampling == 18
    # Check frontend properties
    assert vbb.set_mode_roughness_only().set_uniform().theta_sampling == 18

    # Change to adaptive source sampling
    vbb.set_mode_roughness_only().set_adaptive()
    # Check backend properties
    backend_properties = (
        vbb._simulation_template.virtual_bsdf_bench_simulation_template.roughness_only
    )
    assert backend_properties.HasField("adaptive")
    assert backend_properties.adaptive.file_uri == ""
    # Check frontend properties
    assert vbb.set_mode_roughness_only().set_adaptive().adaptive_uri == ""

    # Change sensor to automatic
    vbb.set_sensor_sampling_automatic()
    assert vbb._simulation_template.virtual_bsdf_bench_simulation_template.sensor.HasField(
        "automatic"
    )
    vbb.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_load_virtual_bsdf_bench(speos: Speos):
    """Test load of a exported virtual bsdf bench simulation."""
    p = Project(
        speos=speos, path=str(Path(test_path) / "nx_vbb_export.speos" / "nx_vbb_export.speos")
    )
    assert p is not None
    sims = p.find(name=".*", name_regex=True, feature_type=SimulationVirtualBSDF)
    assert len(sims) > 0


def test_commit(speos: Speos):
    """Test commit of simulation."""
    p = Project(speos=speos)

    # Prerequisites: a source and a sensor are needed (bug also a rootpart and optical property)
    root_part = p.create_root_part()
    face_1 = root_part.create_body(name="Body.1").create_face(name="Face.1")
    face_1.vertices = [0, 1, 0, 0, 2, 0, 1, 2, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    opt_prop = p.create_optical_property(name="Material.1")
    opt_prop.set_volume_none().set_surface_mirror()
    opt_prop.geometries = [GeoRef.from_native_link(geopath="Body.1")]
    opt_prop.commit()

    ssr = p.create_sensor(name="Irradiance.1", feature_type=SensorIrradiance)
    ssr.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr.commit()

    ssr2 = p.create_sensor(name="Irradiance.2", feature_type=SensorIrradiance)
    ssr2.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr2.commit()

    src = p.create_source(name="Luminaire.1", feature_type=SourceLuminaire)
    src.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    src.commit()

    # Create
    sim1 = p.create_simulation(name="Direct.1", feature_type=SimulationDirect)
    sim1.sensor_paths = [ssr]
    sim1.source_paths = [src]
    assert sim1.simulation_template_link is None
    assert len(p.scene_link.get().simulations) == 0
    assert sim1.job_link is None
    assert sim1._job.HasField("direct_mc_simulation_properties")  # local

    # Commit
    sim1.commit()
    assert sim1.simulation_template_link is not None
    assert sim1.simulation_template_link.get().HasField("direct_mc_simulation_template")
    assert sim1.job_link is None  # Job will be committed only at compute time

    assert len(p.scene_link.get().simulations) == 1
    assert p.scene_link.get().simulations[0] == sim1._simulation_instance

    # Change only in local not committed (on template, on instance)
    sim1.geom_distance_tolerance = 0.1
    assert sim1.simulation_template_link.get() != sim1._simulation_template
    sim1.sensor_paths = ["Irradiance.1, Irradiance.2"]
    assert p.scene_link.get().simulations[0] != sim1._simulation_instance

    sim1.delete()


def test_reset(speos: Speos):
    """Test reset of simulation."""
    p = Project(speos=speos)

    # Prerequisites: a source and a sensor are needed (bug also a rootpart and optical property)
    root_part = p.create_root_part()
    face_1 = root_part.create_body(name="Body.1").create_face(name="Face.1")
    face_1.vertices = [0, 1, 0, 0, 2, 0, 1, 2, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    opt_prop = p.create_optical_property(name="Material.1")
    opt_prop.set_volume_none().set_surface_mirror()
    opt_prop.geometries = [GeoRef.from_native_link(geopath="Body.1")]
    opt_prop.commit()

    ssr = p.create_sensor(name="Irradiance.1", feature_type=SensorIrradiance)
    ssr.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr.commit()

    ssr2 = p.create_sensor(name="Irradiance.2", feature_type=SensorIrradiance)
    ssr2.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr2.commit()

    src = p.create_source(name="Luminaire.1", feature_type=SourceLuminaire)
    src.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    src.commit()

    # Create + commit

    sim1 = p.create_simulation(name="Direct.1", feature_type=SimulationDirect)
    sim1.sensor_paths = [ssr._name]
    sim1.source_paths = [src._name]
    sim1.commit()
    assert sim1.simulation_template_link is not None
    assert sim1.simulation_template_link.get().HasField("direct_mc_simulation_template")
    assert len(p.scene_link.get().simulations) == 1
    assert sim1.job_link is None  # Job will be committed only at compute time
    assert sim1._job.HasField("direct_mc_simulation_properties")  # local

    # Change local data (on template, on instance)
    sim1.geom_distance_tolerance = 0.1
    assert sim1.simulation_template_link.get() != sim1._simulation_template
    sim1.sensor_paths = ["Irradiance.1, Irradiance.2"]
    assert p.scene_link.get().simulations[0] != sim1._simulation_instance

    # Ask for reset
    sim1.reset()
    assert sim1.simulation_template_link.get() == sim1._simulation_template
    assert p.scene_link.get().simulations[0] == sim1._simulation_instance

    sim1.delete()


@pytest.mark.supported_speos_versions(min=251)
def test_direct_modify_after_reset(speos: Speos):
    """Test reset of direct simulation, and then modify."""
    p = Project(speos=speos)

    # Prerequisites: a source and a sensor are needed (bug also a rootpart and optical property)
    root_part = p.create_root_part()
    face_1 = root_part.create_body(name="Body.1").create_face(name="Face.1")
    face_1.vertices = [0, 1, 0, 0, 2, 0, 1, 2, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    opt_prop = p.create_optical_property(name="Material.1")
    opt_prop.set_volume_none().set_surface_mirror()
    opt_prop.geometries = [GeoRef.from_native_link(geopath="Body.1")]
    opt_prop.commit()

    ssr = p.create_sensor(name="Irradiance.1", feature_type=SensorIrradiance)
    ssr.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr.commit()

    ssr2 = p.create_sensor(name="Irradiance.2", feature_type=SensorIrradiance)
    ssr2.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr2.commit()

    src = p.create_source(name="Luminaire.1", feature_type=SourceLuminaire)
    src.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    src.commit()

    # Create + commit
    sim1 = p.create_simulation(name="Direct.1", feature_type=SimulationDirect)
    sim1.sensor_paths = [ssr._name]
    sim1.source_paths = [src._name]
    sim1.commit()
    assert sim1.stop_condition_duration is None

    # Light expert
    assert sim1.light_expert is False
    with pytest.raises(
        ValueError,
        match=re.escape("value must be bool or List[(sensor/sensor_path, ray_number: int)]"),
    ):
        sim1.light_expert = "test"
    with pytest.raises(ValueError, match="Sensor test not found"):
        sim1.light_expert = [("test", 100)]
    with pytest.raises(
        ValueError, match="First tuple value {'test'} is not a Sensor or Sensor name"
    ):
        sim1.light_expert = [({"test"}, 100)]
    sim1.light_expert = [(ssr._name, 1000)]
    assert sim1.light_expert is True
    for item in sim1._project._features:
        if isinstance(item, BaseSensor) and item._name == ssr._name:
            assert item._sensor_instance.HasField("lxp_properties")
            assert item._sensor_instance.lxp_properties.nb_max_paths == 1000
            assert item.lxp_path_number == 1000

    sim1.light_expert = [(ssr, 1000)]
    for item in sim1._project._features:
        if isinstance(item, BaseSensor) and item._name != ssr._name:
            assert item._sensor_instance.HasField("lxp_properties") is False
            assert item.lxp_path_number is None

    # Ask for reset
    sim1.reset()

    # Modify after a reset
    # Template
    assert sim1._simulation_template.direct_mc_simulation_template.geom_distance_tolerance == 0.01
    sim1.geom_distance_tolerance = 0.05
    assert sim1._simulation_template.direct_mc_simulation_template.geom_distance_tolerance == 0.05

    # Props
    assert sim1._simulation_instance.sensor_paths == [ssr._name]
    sim1.sensor_paths = ["NewSensor"]
    assert sim1._simulation_instance.sensor_paths == ["NewSensor"]

    # Job Props
    assert sim1._job.direct_mc_simulation_properties.stop_condition_rays_number == 200000
    sim1.stop_condition_rays_number = 500
    assert sim1._job.direct_mc_simulation_properties.stop_condition_rays_number == 500

    p.delete()


@pytest.mark.supported_speos_versions(min=251)
def test_inverse_modify_after_reset(speos: Speos):
    """Test reset of inverse simulation, and then modify."""
    p = Project(speos=speos)

    # Prerequisites: a source and a sensor are needed (bug also a rootpart and optical property)
    root_part = p.create_root_part()
    face_1 = root_part.create_body(name="Body.1").create_face(name="Face.1")
    face_1.vertices = [0, 1, 0, 0, 2, 0, 1, 2, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    opt_prop = p.create_optical_property(name="Material.1")
    opt_prop.set_volume_none().set_surface_mirror()
    opt_prop.geometries = [GeoRef.from_native_link(geopath="Body.1")]
    opt_prop.commit()

    ssr = p.create_sensor(name="Irradiance.1", feature_type=SensorIrradiance)
    ssr.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr.set_type_colorimetric()
    ssr.commit()

    ssr2 = p.create_sensor(name="Irradiance.2", feature_type=SensorIrradiance)
    ssr2.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr2.set_type_colorimetric()
    ssr2.commit()

    src = p.create_source(name="Luminaire.1", feature_type=SourceLuminaire)
    src.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    src.commit()

    # Create + commit
    sim1 = p.create_simulation(name="Inverse.1", feature_type=SimulationInverse)
    sim1.sensor_paths = [ssr._name]
    sim1.source_paths = [src._name]
    sim1.commit()
    assert sim1.stop_condition_duration is None

    # Light expert
    assert sim1.light_expert is False
    with pytest.raises(
        ValueError,
        match=re.escape("value must be bool or List[(sensor/sensor_path, ray_number: int)]"),
    ):
        sim1.light_expert = "test"
    with pytest.raises(ValueError, match="Sensor test not found"):
        sim1.light_expert = [("test", 100)]
    with pytest.raises(
        ValueError, match="First tuple value {'test'} is not a Sensor or Sensor name"
    ):
        sim1.light_expert = [({"test"}, 100)]
    sim1.light_expert = [(ssr._name, 1000)]
    assert sim1.light_expert is True
    for item in sim1._project._features:
        if isinstance(item, BaseSensor) and item._name == ssr._name:
            assert item._sensor_instance.HasField("lxp_properties")
            assert item._sensor_instance.lxp_properties.nb_max_paths == 1000
            assert item.lxp_path_number == 1000

    sim1.light_expert = [(ssr, 1000)]
    for item in sim1._project._features:
        if isinstance(item, BaseSensor) and item._name != ssr._name:
            assert item._sensor_instance.HasField("lxp_properties") is False
            assert item.lxp_path_number is None

    sim1.light_expert = True
    for item in sim1._project._features:
        if isinstance(item, BaseSensor):
            assert item._sensor_instance.HasField("lxp_properties")
            assert item.lxp_path_number is not None

    # Ask for reset
    sim1.reset()

    # Modify after a reset
    # Template
    assert sim1._simulation_template.inverse_mc_simulation_template.geom_distance_tolerance == 0.01
    sim1.geom_distance_tolerance = 0.05
    assert sim1._simulation_template.inverse_mc_simulation_template.geom_distance_tolerance == 0.05

    # Props
    assert sim1._simulation_instance.sensor_paths == [ssr._name]
    sim1.sensor_paths = ["NewSensor"]
    assert sim1._simulation_instance.sensor_paths == ["NewSensor"]

    # Job Props
    assert (
        sim1._job.inverse_mc_simulation_properties.optimized_propagation_none.stop_condition_passes_number
        == 5
    )
    sim1.stop_condition_passes_number = 10
    assert (
        sim1._job.inverse_mc_simulation_properties.optimized_propagation_none.stop_condition_passes_number
        == 10
    )

    p.delete()


@pytest.mark.supported_speos_versions(min=251)
def test_interactive_modify_after_reset(speos: Speos):
    """Test reset of interactive simulation, and then modify."""
    p = Project(speos=speos)

    # Prerequisites: a source and a sensor are needed (bug also a rootpart and optical property)
    root_part = p.create_root_part()
    face_1 = root_part.create_body(name="Body.1").create_face(name="Face.1")
    face_1.vertices = [0, 1, 0, 0, 2, 0, 1, 2, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    opt_prop = p.create_optical_property(name="Material.1")
    opt_prop.set_volume_none().set_surface_mirror()
    opt_prop.geometries = [GeoRef.from_native_link(geopath="Body.1")]
    opt_prop.commit()

    ssr = p.create_sensor(name="Irradiance.1", feature_type=SensorIrradiance)
    ssr.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr.set_type_colorimetric()
    ssr.commit()

    ssr2 = p.create_sensor(name="Irradiance.2", feature_type=SensorIrradiance)
    ssr2.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr2.set_type_colorimetric()
    ssr2.commit()

    src = p.create_source(name="Luminaire.1", feature_type=SourceLuminaire)
    src.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    src.commit()

    # Create + commit
    sim1 = p.create_simulation(name="Interactive.1", feature_type=SimulationInteractive)
    sim1.sensor_paths = [ssr._name]
    sim1.source_paths = [src._name]
    sim1.commit()

    # Ask for reset
    sim1.reset()

    # Modify after a reset
    # Template
    assert sim1._simulation_template.interactive_simulation_template.geom_distance_tolerance == 0.01
    sim1.geom_distance_tolerance = 0.05
    assert sim1._simulation_template.interactive_simulation_template.geom_distance_tolerance == 0.05

    # Props
    assert sim1._simulation_instance.sensor_paths == [ssr._name]
    sim1.sensor_paths = ["NewSensor"]
    assert sim1._simulation_instance.sensor_paths == ["NewSensor"]

    # Job Props
    assert sim1._job.interactive_simulation_properties.light_expert is False
    sim1.light_expert = True
    assert sim1._job.interactive_simulation_properties.light_expert is True

    p.delete()


def test_delete(speos: Speos):
    """Test delete of simulation."""
    p = Project(speos=speos)

    # Prerequisites: a source and a sensor are needed (bug also a rootpart and optical property)
    root_part = p.create_root_part()
    face_1 = root_part.create_body(name="Body.1").create_face(name="Face.1")
    face_1.vertices = [0, 1, 0, 0, 2, 0, 1, 2, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    opt_prop = p.create_optical_property(name="Material.1")
    opt_prop.set_volume_none().set_surface_mirror()
    opt_prop.geometries = [GeoRef.from_native_link(geopath="Body.1")]
    opt_prop.commit()

    ssr = p.create_sensor(name="Irradiance.1", feature_type=SensorIrradiance)
    ssr.axis_system = [0, 0, -20, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    ssr.commit()

    src = p.create_source(name="Luminaire.1", feature_type=SourceLuminaire)
    src.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    src.commit()

    # Create + commit
    sim1 = p.create_simulation(name="Direct.1", feature_type=SimulationDirect)
    sim1.sensor_paths = [ssr._name]
    sim1.source_paths = [src._name]
    sim1.commit()
    assert sim1.simulation_template_link.get().HasField("direct_mc_simulation_template")
    assert sim1._simulation_template.HasField("direct_mc_simulation_template")  # local template
    assert len(p.scene_link.get().simulations) == 1
    assert len(p.scene_link.get().simulations[0].sensor_paths) == 1
    assert len(sim1._simulation_instance.sensor_paths) == 1  # local
    assert sim1.job_link is None  # Job will be committed only at compute time
    assert sim1._job.HasField("direct_mc_simulation_properties")  # local

    # Delete
    sim1.delete()
    assert sim1._unique_id is None
    assert len(sim1._simulation_instance.metadata) == 0

    assert sim1.simulation_template_link is None
    assert sim1._simulation_template.HasField("direct_mc_simulation_template")  # local

    assert len(p.scene_link.get().simulations) == 0
    assert len(sim1._simulation_instance.sensor_paths) == 1  # local


def test_get_simulation(speos: Speos, capsys):
    """Test get of a simulation."""
    p = Project(speos=speos)
    sim1 = p.create_simulation(name="Sim.1", feature_type=SimulationDirect)
    sim2 = p.create_simulation(name="Sim.2", feature_type=SimulationInteractive)
    sim3 = p.create_simulation(name="Sim.3", feature_type=SimulationInverse)
    # test when key exists
    name1 = sim1.get(key="name")
    assert name1 == "Sim.1"
    property_info = sim2.get(key="rays_number_per_sources")
    assert property_info is not None
    property_info = sim3.get(key="source_paths")
    assert property_info is not None

    # test when key does not exist
    get_result1 = sim1.get(key="geometry")
    stdout, stderr = capsys.readouterr()
    assert get_result1 is None
    assert "Used key: geometry not found in key list" in stdout
    get_result2 = sim2.get(key="geometry")
    stdout, stderr = capsys.readouterr()
    assert get_result2 is None
    assert "Used key: geometry not found in key list" in stdout
    get_result3 = sim3.get(key="geometry")
    stdout, stderr = capsys.readouterr()
    assert get_result3 is None
    assert "Used key: geometry not found in key list" in stdout


def test_stop_computation(speos: Speos):
    """Test stop of simulation computation."""
    # Create project from a speos file
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )

    # Retrieve simulation feature
    sim_feature = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]

    # Choose the stop condition of 100 s
    sim_feature.stop_condition_duration = 100
    sim_feature.stop_condition_rays_number = None  # No condition about rays number
    sim_feature.commit()

    # Note time now
    before = datetime.datetime.now()

    # Launch the simulation compute in a thread
    compute_thread = Thread(target=sim_feature.compute_CPU)
    compute_thread.start()

    # Wait only 15s
    sleep(15)

    # Ask to interrupt the computation
    sim_feature.stop_computation()
    compute_thread.join()  # join thread

    # Check that the thread is joined much before 60s (due to computation stop)
    after = datetime.datetime.now()
    difference = after - before
    assert difference.seconds < 30


@pytest.mark.supported_speos_versions(min=261)
def test_export(speos: Speos):
    """Test export of simulation."""
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
    )
    sim_first = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    sim_second = p.create_simulation(name="Sim.2", feature_type=SimulationInverse)
    sim_second.sensor_paths = ["Irradiance.1:564"]
    sim_second.source_paths = ["Surface.1:7758"]
    sim_second.commit()
    sim_first.export(export_path=Path(test_path) / "export_test")
    assert does_file_exist(
        str(
            Path(test_path)
            / "export_test"
            / (sim_first.get(key="name") + ".speos")
            / (sim_first.get(key="name") + ".speos")
        )
    )

    if server_version_checker.is_version_supported(2026, 1, 1):  # >= 26r1 sp1
        sim_second.export(export_path=str(Path(test_path) / "export_test"))
        assert does_file_exist(
            str(
                Path(test_path)
                / "export_test"
                / (sim_second.get(key="name") + ".speos")
                / (sim_second.get(key="name") + ".speos")
            )
        )
    else:  # < 26r1 sp1
        with pytest.raises(
            ValueError,
            match="Selected simulation is not the first simulation feature, it can't be exported.",
        ):
            sim_second.export(export_path=str(Path(test_path) / "export_test"))

    remove_file(str(Path(test_path) / "export_test"))


@pytest.mark.supported_speos_versions(min=261)
def test_export_old_version(monkeypatch, tmp_path):
    """Test export legacy branch independently from the detected server version."""
    saved_requests = []

    class FakeActionsStub:
        def SaveFile(self, request):  # noqa: N802
            saved_requests.append(request)

    project = SimpleNamespace(
        _features=[],
        scene_link=SimpleNamespace(
            key="scene-guid",
            stub=SimpleNamespace(_actions_stub=FakeActionsStub()),
        ),
    )

    sim_first = SimulationDirect.__new__(SimulationDirect)
    sim_first._project = project
    sim_first._name = "Sim.1"

    sim_second = SimulationInverse.__new__(SimulationInverse)
    sim_second._project = project
    sim_second._name = "Sim.2"

    project._features = [sim_first, sim_second]

    monkeypatch.setattr(
        server_version_checker, "is_version_supported", lambda *args, **kwargs: False
    )

    warning_message = (
        "Limitation : only the first inverse/direct simulation is exported and"
        " stop conditions are not exported."
    )
    with pytest.warns(UserWarning, match=re.escape(warning_message)):
        sim_first.export(export_path=tmp_path)

    assert len(saved_requests) == 1
    assert saved_requests[0].guid == "scene-guid"
    assert saved_requests[0].file_uri == str(tmp_path / "Sim.1.speos")

    with pytest.warns(UserWarning, match=re.escape(warning_message)):
        with pytest.raises(
            ValueError,
            match="Selected simulation is not the first simulation feature, it can't be exported.",
        ):
            sim_second.export(export_path=tmp_path)


@pytest.mark.supported_speos_versions(max=271)
def test_export_new_version(monkeypatch, tmp_path):
    """Test export newer branch independently from the detected server version."""

    class FakeJobLink:
        def __init__(self, remote_job):
            self._remote_job = remote_job
            self.set_calls = []
            self.saved_paths = []

        def get(self):
            return self._remote_job

        def set(self, data):
            self.set_calls.append(data)
            self._remote_job = data

        def save_file(self, file_path):
            self.saved_paths.append(file_path)

    created_messages = []
    created_job_link = FakeJobLink(remote_job=object())

    class FakeJobs:
        def create(self, message):
            created_messages.append(message)
            return created_job_link

    project = SimpleNamespace(client=SimpleNamespace(jobs=lambda: FakeJobs()))

    monkeypatch.setattr(
        server_version_checker, "is_version_supported", lambda *args, **kwargs: True
    )

    sim_create = SimulationDirect.__new__(SimulationDirect)
    sim_create._project = project
    sim_create._name = "Sim.Create"
    sim_create._job = object()
    sim_create.job_link = None

    sim_create.export(export_path=tmp_path)

    assert created_messages == [sim_create._job]
    assert sim_create.job_link is created_job_link
    assert created_job_link.set_calls == []
    assert created_job_link.saved_paths == [str(tmp_path / "Sim.Create.speos")]

    existing_job_link = FakeJobLink(remote_job=object())
    sim_update = SimulationDirect.__new__(SimulationDirect)
    sim_update._project = project
    sim_update._name = "Sim.Update"
    sim_update._job = object()
    sim_update.job_link = existing_job_link

    sim_update.export(export_path=tmp_path)

    assert created_messages == [sim_create._job]
    assert existing_job_link.set_calls == [sim_update._job]
    assert existing_job_link.saved_paths == [str(tmp_path / "Sim.Update.speos")]


@pytest.mark.skipif(
    IS_DOCKER or platform.system() == "Linux", reason="COM API is only available locally on Windows"
)
@pytest.mark.supported_speos_versions(min=252)
def test_export_vtp(speos: Speos):
    """Test export of xm3 and xmp as vtp files."""
    import numpy as np
    import pyvista as pv

    from ansys.speos.core.workflow.open_result import _Speos3dData

    p = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism_3D.speos"),
    )
    sim = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]

    # ==== test 3d sensor photometric ===
    # verify illuminance, reflection, transmission, absorption are saved in vtp
    # verify the vtp data is same as calculated
    sensor_3d = p.find(name=".*", name_regex=True, feature_type=Sensor3DIrradiance)[0]
    sensor_3d_geos = p.find(name="PrismBody", name_regex=True, feature_type=Body)[0]._geom_features
    sensor_3d_mesh = [sensor_3d_geo._face for sensor_3d_geo in sensor_3d_geos]
    sensor_3d.set_type_photometric()
    sensor_3d.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert does_file_exist(vtp_results[1])

    vtp_data = pv.read(vtp_results[1]).point_data
    assert np.allclose(vtp_data.get("Reflection"), 0.0) is not True
    assert np.allclose(vtp_data.get("Illuminance [lx]"), 0.0) is not True
    assert np.allclose(vtp_data.get("Transmission"), 0.0) is not True
    assert np.allclose(vtp_data.get("Absorption"), 0.0) is True

    export_data_xm3 = [result.path for result in speos_results if result.path.endswith(".xm3")][0]
    export_data_xm3_txt = Path(export_data_xm3).with_suffix(".txt")
    file = export_data_xm3_txt.open("r")
    xm3_data = []
    content = file.readlines()
    for line in content[1:]:
        line_content = line.split()
        xm3_data.append(
            _Speos3dData(
                x=line_content[0],
                y=line_content[1],
                z=line_content[2],
                illuminance=0.0 if "Illuminance" not in content[0] else line_content[3],
                reflection=0.0 if "Reflection" not in content[0] else line_content[4],
                transmission=0.0 if "Transmission" not in content[0] else line_content[5],
                absorption=0.0 if "Absorption" not in content[0] else line_content[6],
            )
        )
    vtp_meshes = None
    for geo in sensor_3d_mesh:
        vertices = np.array(geo.vertices).reshape(-1, 3)
        facets = np.array(geo.facets).reshape(-1, 3)
        temp = np.full(facets.shape[0], 3)
        temp = np.vstack(temp)
        facets = np.hstack((temp, facets))
        if vtp_meshes is None:
            vtp_meshes = pv.PolyData(vertices, facets)
        else:
            vtp_meshes = vtp_meshes.append_polydata(pv.PolyData(vertices, facets))

    vtp_meshes["Illuminance [lx]"] = [item.illuminance for item in xm3_data]
    vtp_meshes["Reflection"] = [item.reflection for item in xm3_data]
    vtp_meshes["Transmission"] = [item.transmission for item in xm3_data]
    vtp_meshes["Absorption"] = [item.absorption for item in xm3_data]
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Illuminance [lx]"),
            vtp_data.get("Illuminance [lx]"),
            rtol=1e-5,
            atol=1e-8,
        )
    )
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Reflection"),
            vtp_data.get("Reflection"),
            rtol=1e-5,
            atol=1e-8,
        )
    )
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Transmission"),
            vtp_data.get("Transmission"),
            rtol=1e-5,
            atol=1e-8,
        )
    )
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Absorption"),
            vtp_data.get("Absorption"),
            rtol=1e-5,
            atol=1e-8,
        )
    )

    # === test 3d sensor photometric with radial integration ===
    # only illuminance value is saved in vtp file
    p2 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism_3D.speos"),
    )
    sim = p2.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]

    sensor_3d = p2.find(name=".*", name_regex=True, feature_type=Sensor3DIrradiance)[0]
    sensor_3d.set_type_photometric().set_integration_radial()
    sensor_3d.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert does_file_exist(vtp_results[1])

    vtp_data = pv.read(vtp_results[1]).point_data
    assert np.allclose(vtp_data.get("Reflection"), 0.0) is True
    assert np.allclose(vtp_data.get("Illuminance [lx]"), 0.0) is not True
    assert np.allclose(vtp_data.get("Irradiance [W/m2]"), 0.0) is True
    assert np.allclose(vtp_data.get("Transmission"), 0.0) is True
    assert np.allclose(vtp_data.get("Absorption"), 0.0) is True

    # ===  test 3d sensor radiometric ===
    # only irradiance, reflection, transmission, absorption value is saved in vtp file
    # verify the vtp results are the same as calculated ones.
    p3 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism_3D.speos"),
    )
    sim = p3.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]

    sensor_3d = p3.find(name=".*", name_regex=True, feature_type=Sensor3DIrradiance)[0]
    sensor_3d_geos = p3.find(name="PrismBody", name_regex=True, feature_type=Body)[0]._geom_features
    sensor_3d_mesh = [sensor_3d_geo._face for sensor_3d_geo in sensor_3d_geos]
    sensor_3d.set_type_radiometric()
    sensor_3d.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert does_file_exist(vtp_results[1])

    vtp_data = pv.read(vtp_results[1]).point_data
    assert np.allclose(vtp_data.get("Reflection"), 0.0) is not True
    assert np.allclose(vtp_data.get("Irradiance [W/m2]"), 0.0) is not True
    assert np.allclose(vtp_data.get("Transmission"), 0.0) is not True
    assert np.allclose(vtp_data.get("Absorption"), 0.0) is True
    assert np.allclose(vtp_data.get("Illuminance [lx]"), 0.0) is True

    export_data_xm3 = [result.path for result in speos_results if result.path.endswith(".xm3")][0]
    export_data_xm3_txt = Path(export_data_xm3).with_suffix(".txt")
    file = export_data_xm3_txt.open("r")
    xm3_data = []
    content = file.readlines()
    for line in content[1:]:
        line_content = line.split()
        xm3_data.append(
            _Speos3dData(
                x=line_content[0],
                y=line_content[1],
                z=line_content[2],
                illuminance=0.0 if "Illuminance" not in content[0] else line_content[3],
                irradiance=0.0 if "Irradiance" not in content[0] else line_content[3],
                reflection=0.0 if "Reflection" not in content[0] else line_content[4],
                transmission=0.0 if "Transmission" not in content[0] else line_content[5],
                absorption=0.0 if "Absorption" not in content[0] else line_content[6],
            )
        )
    vtp_meshes = None
    for geo in sensor_3d_mesh:
        vertices = np.array(geo.vertices).reshape(-1, 3)
        facets = np.array(geo.facets).reshape(-1, 3)
        temp = np.full(facets.shape[0], 3)
        temp = np.vstack(temp)
        facets = np.hstack((temp, facets))
        if vtp_meshes is None:
            vtp_meshes = pv.PolyData(vertices, facets)
        else:
            vtp_meshes = vtp_meshes.append_polydata(pv.PolyData(vertices, facets))

    vtp_meshes["Illuminance [lx]"] = [item.illuminance for item in xm3_data]
    vtp_meshes["Irradiance [W/m2]"] = [item.irradiance for item in xm3_data]
    vtp_meshes["Reflection"] = [item.reflection for item in xm3_data]
    vtp_meshes["Transmission"] = [item.transmission for item in xm3_data]
    vtp_meshes["Absorption"] = [item.absorption for item in xm3_data]
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Illuminance [lx]"),
            vtp_data.get("Illuminance [lx]"),
            rtol=1e-5,
            atol=1e-8,
        )
    )
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Irradiance [W/m2]"),
            vtp_data.get("Irradiance [W/m2]"),
            rtol=1e-5,
            atol=1e-8,
        )
    )
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Reflection"),
            vtp_data.get("Reflection"),
            rtol=1e-5,
            atol=1e-8,
        )
    )
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Transmission"),
            vtp_data.get("Transmission"),
            rtol=1e-5,
            atol=1e-8,
        )
    )
    assert all(
        np.isclose(
            vtp_meshes.point_data.get("Absorption"),
            vtp_data.get("Absorption"),
            rtol=1e-5,
            atol=1e-8,
        )
    )

    #  === test 3d sensor colorimetric ===
    # verify if only illuminate data is saved in vtp
    p4 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism_3D.speos"),
    )
    sim = p4.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]

    sensor_3d = p4.find(name=".*", name_regex=True, feature_type=Sensor3DIrradiance)[0]
    sensor_3d.set_type_colorimetric()
    sensor_3d.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert does_file_exist(vtp_results[1])

    vtp_data = pv.read(vtp_results[1]).point_data
    assert np.allclose(vtp_data.get("Reflection"), 0.0) is True
    assert np.allclose(vtp_data.get("Illuminance [lx]"), 0.0) is not True
    assert np.allclose(vtp_data.get("Irradiance [W/m2]"), 0.0) is True
    assert np.allclose(vtp_data.get("Transmission"), 0.0) is True
    assert np.allclose(vtp_data.get("Absorption"), 0.0) is True

    # === test irradiance xmp photometric ===
    # verify the result is photometric
    p5 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
    )
    sim = p5.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    sensor_irra = p5.find(name=".*", name_regex=True, feature_type=SensorIrradiance)[0]
    dim = sensor_irra.set_dimensions()
    dim.x_sampling = 10
    dim.y_sampling = 10
    sensor_irra.set_type_photometric()
    sensor_irra.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert does_file_exist(vtp_results[0])

    vtp_data = pv.read(vtp_results[0]).point_data
    assert np.allclose(vtp_data.get("Photometric"), 0.0) is not True

    export_data_xmp = [result.path for result in speos_results if result.path.endswith(".xmp")][0]
    export_data_xmp_txt = Path(export_data_xmp).with_suffix(".txt")
    file = export_data_xmp_txt.open("r")
    content = file.readlines()
    file.close()

    resolution_x = 10
    resolution_y = 10
    xmp_data = []
    content = [line.rstrip() for line in content]
    marker = "X\tY\tValue"
    start_idx = content.index(marker) + 1
    for line in content[start_idx:]:
        x, y, value = line.split("\t")
        xmp_data.append(float(value))

    assert np.all(
        np.isclose(
            np.array(xmp_data).reshape((resolution_x, resolution_y)),
            vtp_data.get("Photometric").reshape((resolution_x, resolution_y)).T,
            rtol=1e-5,
            atol=1e-8,
        )
    )

    # === test irradiance xmp radiometric ===
    # verify the result is radiometric
    p6 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
    )
    sim = p6.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    sensor_irra = p6.find(name=".*", name_regex=True, feature_type=SensorIrradiance)[0]
    dim = sensor_irra.set_dimensions()
    dim.x_sampling = 10
    dim.y_sampling = 10
    sensor_irra.set_type_radiometric()
    sensor_irra.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert does_file_exist(vtp_results[0])

    vtp_data = pv.read(vtp_results[0]).point_data
    assert np.allclose(vtp_data.get("Radiometric"), 0.0) is not True

    # === test irradiance colorimetric ===
    # verify it has x, photometric, radiometric, z value in vtp file
    p7 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
    )
    sim = p7.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    sensor_irra = p7.find(name=".*", name_regex=True, feature_type=SensorIrradiance)[0]
    dim = sensor_irra.set_dimensions()
    dim.x_sampling = 10
    dim.y_sampling = 10
    sensor_irra.set_type_colorimetric()
    sensor_irra.commit()

    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert does_file_exist(vtp_results[0])

    vtp_data = pv.read(vtp_results[0]).point_data
    # assert np.allclose(vtp_data.get("X"), 0.0) is not True
    # assert np.allclose(vtp_data.get("Photometric"), 0.0) is not True
    assert np.allclose(vtp_data.get("Radiometric"), 0.0) is not True
    # assert np.allclose(vtp_data.get("Z"), 0.0) is not True

    # === test irradiance spectral ===
    # verify it has x, photometric, radiometric, z value in vtp file
    # verify the summing up per spectral layer
    p8 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
    )
    sim = p8.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    sensor_irra = p8.find(name=".*", name_regex=True, feature_type=SensorIrradiance)[0]
    dim = sensor_irra.set_dimensions()
    dim.x_sampling = 10
    dim.y_sampling = 10
    sensor_irra.set_type_spectral()
    sensor_irra.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert does_file_exist(vtp_results[0])

    vtp_data = pv.read(vtp_results[0]).point_data
    assert np.allclose(vtp_data.get("Radiometric"), 0.0) is not True

    # # test radiance photometric
    p9 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
    )
    sim = p9.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    sensor_irra = p9.find(name=".*", name_regex=True, feature_type=SensorIrradiance)[0]
    sensor_rad = p9.create_sensor("radiance", feature_type=SensorRadiance)
    coord_info = sensor_irra.axis_system
    origin = coord_info[:3]
    x_dir = normalize_vector(coord_info[3:6])
    y_dir = normalize_vector(coord_info[6:9])
    z_dir = normalize_vector(coord_info[9:12])
    sensor_rad.axis_system = [
        origin[0],
        origin[1],
        origin[2],
        -x_dir[0],
        -x_dir[1],
        -x_dir[2],
        y_dir[0],
        y_dir[1],
        y_dir[2],
        z_dir[0],
        z_dir[1],
        z_dir[2],
    ]
    dim = sensor_rad.set_dimensions()
    dim.x_sampling = 10
    dim.y_sampling = 10
    sensor_rad.commit()
    sim.sensor_paths = ["radiance"]
    sim.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)

    vtp_data = pv.read(vtp_results[0]).point_data
    assert np.allclose(vtp_data.get("Photometric"), 0.0) is not True

    # # test radiance radiometric
    sensor_rad.set_type_radiometric()
    sensor_rad.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)

    vtp_data = pv.read(vtp_results[0]).point_data
    assert vtp_data.get("Photometric") is None
    assert np.allclose(vtp_data.get("Radiometric"), 0.0) is not True

    # # test radiance colorimetric
    sensor_rad.set_type_colorimetric()
    sensor_rad.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)

    vtp_data = pv.read(vtp_results[0]).point_data
    assert vtp_data.get("Photometric") is None
    assert np.allclose(vtp_data.get("Radiometric"), 0.0) is not True

    # # test radiance spectral
    sensor_rad.set_type_spectral()
    sensor_rad.commit()
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)

    vtp_data = pv.read(vtp_results[0]).point_data
    assert vtp_data.get("Photometric") is None
    assert np.allclose(vtp_data.get("Radiometric"), 0.0) is not True

    # # test multiple vtp merge
    sim.sensor_paths = ["radiance"]
    p10 = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism_3D.speos"),
    )
    sim = p10.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    speos_results, vtp_results = sim.compute_CPU(export_vtp=True)
    assert len(vtp_results) == 3
    assert vtp_results[2].name == "merged.vtp"


@pytest.mark.supported_speos_versions(min=251)
def test_simulation_nested_classes_errors():
    """Test RuntimeError for nested classes instantiated outside scope."""
    # Test Adaptive
    with pytest.raises(RuntimeError, match="Adaptive class instantiated outside the class scope"):
        BaseSimulation.SourceSampling.Adaptive(None, stable_ctr=False)

    # Test Uniform
    with pytest.raises(RuntimeError, match="Uniform class instantiated outside the class scope"):
        BaseSimulation.SourceSampling.Uniform(None, stable_ctr=False)

    # Test Weight
    weight = simulation_template_pb2.Weight()
    with pytest.raises(RuntimeError, match="Weight class instantiated outside of class scope"):
        BaseSimulation.Weight(weight, stable_ctr=False)

    # Test SourceSampling
    with pytest.raises(
        RuntimeError, match="SourceSampling class instantiated outside of the class scope"
    ):
        BaseSimulation.SourceSampling(None, stable_ctr=False)


@pytest.mark.supported_speos_versions(max=261)
def test_check_job_no_stop_condition_direct(speos: Speos):
    """Test _check_job warns and applies defaults when direct simulation has no stop condition.

    Uses Prism.speos to load a direct simulation. After loading, the job has no
    ``direct_mc_simulation_properties`` set. Setting ``automatic_save_frequency`` creates the
    properties field without any stop condition, simulating the load/commit scenario where job
    properties are created without stop conditions. Verifies that a ``UserWarning`` is emitted and
    default stop conditions are then applied.
    """
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
    )
    sim = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]

    # Touch direct_mc_simulation_properties by setting a non-stop-condition field.
    # This creates the properties message without any stop condition fields.
    sim.automatic_save_frequency = 1800

    # Verify the job properties exist but have no stop conditions
    assert sim._job.HasField("direct_mc_simulation_properties")
    assert not sim._job.direct_mc_simulation_properties.HasField("stop_condition_rays_number")
    assert not sim._job.direct_mc_simulation_properties.HasField("stop_condition_duration")

    # _check_job should warn and restore defaults
    with pytest.warns(UserWarning, match="simulation stop condition"):
        sim._check_job()

    # After _check_job, default stop conditions should be applied
    from ansys.speos.core.generic.parameters import DirectSimulationParameters

    default_params = DirectSimulationParameters()
    assert sim.stop_condition_rays_number == default_params.stop_condition_rays_number
    assert sim.stop_condition_duration == default_params.stop_condition_duration


@pytest.mark.supported_speos_versions(min=271)
@pytest.mark.parametrize(
    ("feature_type", "stop_condition"),
    [
        (SimulationDirect, "stop_condition_rays_number"),
        (SimulationInverse, "stop_condition_passes_number"),
    ],
)
def test_check_job_missing_stop_condition_warning(
    speos: Speos, monkeypatch, feature_type, stop_condition
):
    """Test the warning for explicitly cleared stop conditions using real Speos RPC."""
    project = Project(speos=speos)
    sensor, source, _ = _create_source_group_test_prerequisites(project)
    sensor.set_type_colorimetric()
    sensor.commit()
    sim = project.create_simulation(name="NoStopCondition", feature_type=feature_type)
    sim.sensor_paths = [sensor]
    sim.source_paths = [source]
    sim.commit()
    sim.stop_condition_duration = None
    setattr(sim, stop_condition, None)

    warning_message = (
        "You have not defined a valid simulation stop condition. This creates and "
        "infinite simulation. Please define a stop condition explicitly. Default stop "
        "conditions have been applied so the simulation does not run infinitely."
    )
    with pytest.warns(UserWarning, match=re.escape(warning_message)):
        sim._check_job()

    assert getattr(sim, stop_condition) is not None

    sim.stop_condition_duration = None
    setattr(sim, stop_condition, None)

    warning_message = (
        "Before version 2027R1, simulation stop condition information is lost when "
        "loading a .speos file. Please define a stop condition explicitly. Default "
        "stop conditions have been applied so the simulation does not run infinitely."
    )
    monkeypatch.setattr(server_version_checker, "_version", "2026.1.3")
    with pytest.warns(UserWarning, match=re.escape(warning_message)):
        sim._check_job()

    assert getattr(sim, stop_condition) is not None


@pytest.mark.supported_speos_versions(max=261)
def test_check_job_no_stop_condition_inverse(speos: Speos):
    """Test _check_job warns and applies defaults when inverse simulation has no stop condition.

    Uses Inverse_simu.speos to load an inverse simulation. Setting ``automatic_save_frequency``
    creates the job properties without stop conditions, then verifies that ``_check_job`` emits
    a warning and restores ``InverseSimulationParameters`` defaults.
    """
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "Inverse_simu.speos" / "Inverse_simu.speos"),
    )
    sim = p.find(name=".*", name_regex=True, feature_type=SimulationInverse)[0]

    # Touch inverse_mc_simulation_properties without setting any stop condition
    sim.automatic_save_frequency = 1800

    # Verify the job properties exist but have no stop conditions
    assert sim._job.HasField("inverse_mc_simulation_properties")
    assert not sim._job.inverse_mc_simulation_properties.HasField("stop_condition_duration")
    assert not sim._job.inverse_mc_simulation_properties.HasField("optimized_propagation_none")

    # _check_job should warn and restore defaults
    with pytest.warns(UserWarning, match="simulation stop condition"):
        sim._check_job()

    # After _check_job, default stop conditions should be applied
    from ansys.speos.core.generic.parameters import InverseSimulationParameters

    default_params = InverseSimulationParameters()
    assert sim.stop_condition_passes_number == default_params.stop_condition_passes_number
    assert sim.stop_condition_duration == default_params.stop_condition_duration


@pytest.mark.supported_speos_versions(min=251)
def test_check_job_with_stop_conditions_no_warning(speos: Speos):
    """Test _check_job does not warn when simulations already have stop conditions set.

    Uses Prism.speos (direct) and Inverse_simu.speos (inverse) and ensures no warning is emitted
    when stop conditions are present.
    """
    import warnings

    # --- Direct simulation with stop condition set ---
    p_direct = Project(
        speos=speos,
        path=str(Path(test_path) / "Prism.speos" / "Prism.speos"),
    )
    sim_direct = p_direct.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    # Setting stop_condition_rays_number creates direct_mc_simulation_properties with a valid
    # stop condition
    sim_direct.stop_condition_rays_number = 100000

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        sim_direct._check_job()  # Should not raise

    # --- Inverse simulation with stop condition set ---
    p_inv = Project(
        speos=speos,
        path=str(Path(test_path) / "Inverse_simu.speos" / "Inverse_simu.speos"),
    )
    sim_inv = p_inv.find(name=".*", name_regex=True, feature_type=SimulationInverse)[0]
    # Ensure stop condition via passes number
    sim_inv.stop_condition_passes_number = 5

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        sim_inv._check_job()  # Should not raise


@pytest.mark.supported_speos_versions(min=252)
def test_texture_normalization(speos: Speos):
    """Test texture normalization set methods."""
    p = Project(speos=speos)

    # Default value
    sim1 = p.create_simulation(name="Inverse.1", feature_type=SimulationInverse)
    sim2 = SimulationDirect(project=p, name="Direct.1")

    assert isinstance(sim1, SimulationInverse)
    assert sim1.texture_normalization == TextureNormalizationTypes.unspecified
    assert sim2.texture_normalization == TextureNormalizationTypes.unspecified
    sim1.set_texture_normalization_none()
    sim2.set_texture_normalization_color_from_texture()
    assert sim1.texture_normalization == TextureNormalizationTypes.none
    assert sim2.texture_normalization == TextureNormalizationTypes.color_from_texture
    sim1.set_texture_normalization_color_from_bsdf()
    assert sim1.texture_normalization == TextureNormalizationTypes.color_from_bsdf
    assert (
        sim1._simulation_template.inverse_mc_simulation_template.texture.texture_normalization
        == simulation_template_pb2.Texture.TEXTURE_NORMALIZATION_COLOR_FROM_BSDF
    )


@pytest.mark.supported_speos_versions(min=261)
def test_timeline(speos: Speos):
    """Test Inverse Simulation Timeline functionality."""
    p = Project(speos=speos)

    # timeline: initialized defaults
    sim1 = p.create_simulation(name="Inverse.1", feature_type=SimulationInverse)
    assert not sim1._job.inverse_mc_simulation_properties.HasField("timeline")
    assert not sim1.timeline
    assert sim1.start_time is None

    # timeline: enabled defaults
    sim1.timeline = True
    assert sim1.timeline is True
    assert sim1.start_time == 0.0
    assert sim1._job.inverse_mc_simulation_properties.HasField("timeline") is True
    assert sim1._job.inverse_mc_simulation_properties.timeline.start_time == 0.0

    # timeline: adjusting start_time
    sim1.start_time = 0.1
    assert sim1.start_time == 0.1
    assert sim1._job.inverse_mc_simulation_properties.timeline.start_time == 0.1

    # timeline: disabling timeline clears field
    sim1.timeline = False
    assert sim1.timeline is False
    assert sim1._job.inverse_mc_simulation_properties.HasField("timeline") is False
    assert sim1.start_time is None

    # timeline: setting start time with timeline disabled throws error
    with pytest.raises(TypeError, match="Timeline must be enabled to set start_time"):
        sim1.start_time = 0.2

    # timeline: setting start time to None removes field
    sim1.timeline = True
    sim1.start_time = None
    assert sim1.timeline is False
    assert sim1._job.inverse_mc_simulation_properties.HasField("timeline") is False
    assert sim1.start_time is None


@pytest.mark.supported_speos_versions(min=261)
def test_timeline_results(speos: Speos):
    """Test Inverse Simulation Timeline XMP results."""
    # timeline: check simulation results based on timeline setting
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "Timeline.speos" / "Timeline.speos"),
    )
    sim = p.find(name=".*", name_regex=True, feature_type=SimulationInverse)[0]
    sim.stop_condition_passes_number = 3

    # check the png file size
    def _has_nonzero_result(simulation: SimulationInverse, result: Result) -> bool:
        # Retrieve result name (needed to call export_xmp_to_image)
        result_name = ""
        if result.HasField("path"):
            result_name = Path(result.path).name
        elif result.HasField("upload_response"):
            result_name = result.upload_response.info.file_name
        else:
            assert False, "Result does not have a valid path or upload_response field"

        # Export the xmp into image, and check the file size to determine if the result is nonzero
        img_path = export_xmp_to_image(simulation, result_name)
        filesize = None
        if img_path.HasField("path"):
            filesize = Path(img_path.path).stat().st_size
        elif img_path.HasField("upload_response"):
            file_transfer_1 = FileTransfer(speos.client)
            res = file_transfer_1.download_file(
                file_uri=img_path.upload_response.info.uri, download_location=local_test_path
            )
            filesize = res.info.file_size
        else:
            assert False, "Result does not have a valid path or upload_response field"

        if filesize > 2000:
            return True
        else:
            return False

    # the target moves within camera FOV -> nonzero result
    sim.timeline = True
    sim.start_time = 0.5
    speos_results = sim.compute_CPU()
    assert _has_nonzero_result(sim, speos_results[0])

    # the target is outside camera FOV -> zero result
    sim.start_time = 0.0
    speos_results = sim.compute_CPU()
    assert not _has_nonzero_result(sim, speos_results[0])

    # the target is nominally within camera FOV -> nonzero result
    sim.timeline = False
    speos_results = sim.compute_CPU()
    assert _has_nonzero_result(sim, speos_results[0])
