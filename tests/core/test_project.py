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

"""Test basic using project."""

from copy import deepcopy
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ansys.speos.core import Body, Face, GeoRef, Part, Project, Speos
from ansys.speos.core.component import LightBox, LightBoxFileInstance
from ansys.speos.core.fast_transmission_gathering import FastTransmissionGathering
from ansys.speos.core.generic.parameters import (
    IrradianceSensorParameters,
    RadianceSensorParameters,
)
from ansys.speos.core.generic.version_checker import server_version_checker
from ansys.speos.core.kernel.sensor_template_v2 import ProtoSensorTemplateV2, SensorTemplateLinkV2
from ansys.speos.core.opt_prop import OptProp
from ansys.speos.core.sensor import (
    Sensor3DIrradiance,
    SensorCamera,
    SensorIrradiance,
    SensorObserver,
    SensorPolarIntensity,
    SensorRadiance,
    SensorXMPIntensity,
)
from ansys.speos.core.simulation import SimulationDirect, SimulationInverse
from ansys.speos.core.source import (
    SourceAmbientEnvironment,
    SourceAmbientNaturalLight,
    SourceDisplay,
    SourceLuminaire,
    SourceRayFile,
    SourceSurface,
    SourceThermic,
)
from tests.conftest import test_path
from tests.helper import clean_all_dbs


def test_find_feature(speos: Speos):
    """Test find a feature in project."""
    # Create an empty project
    p = Project(speos=speos)
    assert len(p._features) == 0
    assert p.root_part is None

    # Create a luminaire source in the project
    source1 = p.create_source(name="Source.1", feature_type=SourceLuminaire)
    source1.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    assert len(p._features) == 1
    assert len(p.sources) == 1
    assert p.sources[0] == source1
    assert p.sources[0].get(key="name") == "Source.1"
    source1.commit()
    assert len(p.scene_link.get().sources) == 1

    # Create an irradiance sensor in the project
    sensor1 = p.create_sensor(name="Sensor.1", feature_type=SensorIrradiance)
    sensor1.commit()
    assert len(p._features) == 2
    assert len(p.sensors) == 1
    assert p.sensors[0].get(key="name") == "Sensor.1"
    assert p.sensors[0] == sensor1
    assert len(p.scene_link.get().sensors) == 1

    # Create an radiance sensor in the project
    sensor2 = p.create_sensor(name="Sensor.2", feature_type=SensorRadiance)
    sensor2.commit()
    assert len(p._features) == 3
    assert len(p.sensors) == 2
    assert p.sensors[1].get(key="name") == "Sensor.2"
    assert p.sensors[1] == sensor2
    assert len(p.scene_link.get().sensors) == 2

    # Create an radiance sensor in the project
    sensor3 = p.create_sensor(name="Sensor.3", feature_type=SensorRadiance)
    sensor3.set_layer_type_source()
    sensor3.commit()
    assert len(p._features) == 4
    assert len(p.scene_link.get().sensors) == 3

    # Find from name only

    # Wrong name
    features = p.find(name="WrongName")
    assert features == []

    # Existing name
    features = p.find(name="Sensor.2")
    assert len(features) == 1
    assert features[0] == sensor2

    features = p.find(name="Source.1")
    assert len(features) == 1
    assert features[0] == source1

    # Using regex for name
    features = p.find(name=".*2", name_regex=True)
    assert len(features) == 1
    assert features[0] == sensor2

    features = p.find(name=".*8", name_regex=True)
    assert features == []

    # With type filtering

    # Wrong combination name-type
    features = p.find(name="Sensor.3", feature_type=SourceSurface)
    assert features == []

    # Good combination name-type
    features = p.find(name="Sensor.3", feature_type=SensorRadiance)
    assert len(features) == 1
    assert features[0] == sensor3

    # Wrong combination name-type specialized
    features = p.find(name="Sensor.3", feature_type=SensorIrradiance)
    assert features == []

    # Good combination name-type specialized
    features = p.find(name="Sensor.3", feature_type=SensorRadiance)
    assert len(features) == 1
    assert features[0] == sensor3

    # Good combination name-type specialized + regex
    features = p.find(name=r".*sor\.3", name_regex=True, feature_type=SensorRadiance)
    assert len(features) == 1
    assert features[0] == sensor3


def test_find_feature_geom(speos: Speos):
    """Test find a geometry feature in project loaded from speos file."""
    # Create a project from a file
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )

    # Find root part
    feats = p.find(name="", feature_type=Part)
    assert len(feats) == 1
    assert p.root_part == feats[0]
    assert p.root_part._name == "RootPart"

    # Retrieve body with regex
    feats = p.find(name="Solid Body in SOURCE2.*", name_regex=True, feature_type=Part)
    assert len(feats) == 1

    # Retrieve face
    feats = p.find(
        name="Solid Body in GUIDE:1379760262/Face in GUIDE:166",
        feature_type=Part,
    )
    assert len(feats) == 1

    # Retrieve face with regex (regex at body and at face level)
    feats = p.find(name="Solid Body in GUIDE:.*/.*166", name_regex=True, feature_type=Part)
    assert len(feats) == 1

    # RootPart
    # |- Body.01
    # |  |- Face.011
    # |  |- Face.012
    # |- Body.02
    # |  |- Face.021
    # |  |- Face.022
    # |  |- Face.023
    # |- SubPart.1
    # |  |- Body.1
    # |  |  |- Face.11
    # |  |  |- Face.12
    # |  |- SubPart.11
    # |  |  |- Body.11
    # |  |  |  |- Face.111
    # |  |  |  |- Face.112
    # |- SubPart.2
    # |  |- Body.2
    # |  |  |- Face.21
    # |  |  |- Face.22
    # |  |  |- Face.23
    p2 = Project(speos=speos)
    root_part = p2.create_root_part()
    body_01 = root_part.create_body(name="Body.01")
    body_01.create_face(name="Face.011")
    body_01.create_face(name="Face.012")
    root_part.create_body(name="Body.02")
    body_01.create_face(name="Face.021")
    face_022 = body_01.create_face(name="Face.022")
    body_01.create_face(name="Face.023")
    sub_part_1 = root_part.create_sub_part(name="SubPart.1")
    body_1 = sub_part_1.create_body(name="Body.1")
    body_1.create_face(name="Face.11")
    body_1.create_face(name="Face.12")
    sub_part_11 = sub_part_1.create_sub_part(name="SubPart.11")
    body_11 = sub_part_11.create_body(name="Body.11")
    face_111 = body_11.create_face(name="Face.111")
    face_112 = body_11.create_face(name="Face.112")
    sub_part_2 = root_part.create_sub_part(name="SubPart.2")
    body_2 = sub_part_2.create_body(name="Body.2")
    face_21 = body_2.create_face(name="Face.21")
    face_22 = body_2.create_face(name="Face.22")
    body_2.create_face(name="Face.23")

    # Look at first level : 2 Bodies and 2 SubParts
    found_feats = p2.find(name=".*", name_regex=True, feature_type=Part)
    assert len(found_feats) == 4
    assert found_feats[2] == sub_part_1

    found_feats = p2.find(name=".*", name_regex=True, feature_type=Body)
    assert len(found_feats) == 2  # 2 Bodies
    assert found_feats[0] == body_01

    found_feats = p2.find(name=".*", name_regex=True, feature_type=Part.SubPart)
    assert len(found_feats) == 2  # 2 SubParts
    assert found_feats[1] == sub_part_2

    found_feats = p2.find(name=".*", name_regex=True, feature_type=Face)
    assert len(found_feats) == 0  # 0 Face

    # Look at second level : 5 Faces, 2 Bodies, 1 SubPart
    found_feats = p2.find(name=".*/.*", name_regex=True, feature_type=Part)
    assert len(found_feats) == 8
    assert found_feats[7] == body_2

    found_feats = p2.find(name=".*/.*", name_regex=True, feature_type=Face)
    assert len(found_feats) == 5  # 5 Faces
    assert found_feats[3] == face_022

    found_feats = p2.find(name=".*/.*", name_regex=True, feature_type=Body)
    assert len(found_feats) == 2  # 2 Bodies
    assert found_feats[0] == body_1

    found_feats = p2.find(name=".*/.*", name_regex=True, feature_type=Part.SubPart)
    assert len(found_feats) == 1  # 1 SubPart
    assert found_feats[0] == sub_part_11

    # Look at third level : 5 Faces, 1 Body
    found_feats = p2.find(name=".*/.*/.*", name_regex=True, feature_type=Part)
    assert len(found_feats) == 6
    assert found_feats[4] == face_22

    found_feats = p2.find(name=".*/.*/.*", name_regex=True, feature_type=Face)
    assert len(found_feats) == 5  # 5 Faces
    assert found_feats[2] == face_21

    found_feats = p2.find(name=".*/.*/.*", name_regex=True, feature_type=Body)
    assert len(found_feats) == 1  # 1 Body
    assert found_feats[0] == body_11

    # Look at fourth level : 2 Faces
    found_feats = p2.find(name=".*/.*/.*/.*", name_regex=True, feature_type=Part)
    assert len(found_feats) == 2
    assert found_feats[0] == face_111

    found_feats = p2.find(name=".*/.*/.*/.*", name_regex=True, feature_type=Face)
    assert len(found_feats) == 2
    assert found_feats[1] == face_112


def test_find_after_load(speos: Speos):
    """Test find feature in project loaded from speos file."""
    # Create a project from a file
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )

    # Retrieve all surface sources
    src_feats = p.find(name=".*", name_regex=True, feature_type=SourceSurface)
    assert len(src_feats) == 2
    assert src_feats[0]._name == "Dom Source 2 (0) in SOURCE2"
    assert src_feats[1]._name == "Surface Source (0) in SOURCE1"

    # Retrieve all irradiance sensors
    ssr_feats = p.find(name=".*", name_regex=True, feature_type=SensorIrradiance)
    assert len(ssr_feats) == 1
    assert ssr_feats[0]._name == "Dom Irradiance Sensor (0)"

    # Retrieve all direct simulations
    sim_feats = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)
    assert len(sim_feats) == 1
    assert sim_feats[0]._name == "ASSEMBLY1.DS (0)"
    assert len(p.simulations) == 1
    assert p.simulations[0].get(key="name") == "ASSEMBLY1.DS (0)"
    assert p.simulations[0] == sim_feats[0]


def test_create_root_part_after_load(speos: Speos):
    """Test create_root_part feature in project loaded from speos file."""
    # Create a project from a file
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )

    # Retrieve existing root part feature
    # assert p.find(name="", feature_type=Part) is p.create_root_part()
    rp = p.find(name="", feature_type=Part)[0]
    assert rp == p.root_part

    # Try to create root part (but it is already existing) -> the existing root part is returned
    rp2 = p.create_root_part()

    # Check object identity
    assert rp is rp2


def test_delete(speos: Speos):
    """Test delete a project."""
    # Create an empty project
    p = Project(speos=speos)
    assert len(p._features) == 0

    # Create a surface source in the project
    source1 = p.create_source(name="Source.1", feature_type=SourceLuminaire)
    source1.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    assert len(p._features) == 1
    source1.commit()
    assert len(p.scene_link.get().sources) == 1

    # Create an irradiance sensor in the project
    sensor1 = p.create_sensor(name="Sensor.1", feature_type=SensorIrradiance)
    sensor1.commit()
    assert len(p._features) == 2
    assert len(p.scene_link.get().sensors) == 1

    # Delete project
    p.delete()
    assert len(p._features) == 0


def test_commit(speos: Speos):
    """Test committing all project features in one operation."""
    p = Project(speos=speos)

    source = p.create_source(name="Project.Commit.Source", feature_type=SourceLuminaire)
    source.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    sensor = p.create_sensor(name="Project.Commit.Sensor", feature_type=SensorIrradiance)

    # Commit several features at once
    p.commit()

    scene_data = p.scene_link.get()
    assert [source_instance.name for source_instance in scene_data.sources] == [source._name]
    assert [sensor_instance.name for sensor_instance in scene_data.sensors] == [sensor._name]
    sensor_data = speos.client[p.scene_link.get().sensors[0].sensor_guid].get()
    if isinstance(sensor_data, ProtoSensorTemplateV2):
        assert sensor_data.HasField("irradiance")
        assert sensor_data.irradiance.HasField("mode_photometric")
    else:
        assert sensor_data.HasField("irradiance_sensor_template")
        assert sensor_data.irradiance_sensor_template.HasField("sensor_type_photometric")

    # Modify a feature and commit again -
    # this time no scene update is needed (only template change)
    sensor.set_type_colorimetric()
    p.commit()

    sensor_data = speos.client[p.scene_link.get().sensors[0].sensor_guid].get()
    if isinstance(sensor_data, ProtoSensorTemplateV2):
        assert sensor_data.HasField("irradiance")
        assert sensor_data.irradiance.HasField("mode_colorimetric")
    else:
        assert sensor_data.HasField("irradiance_sensor_template")
        assert sensor_data.irradiance_sensor_template.HasField("sensor_type_colorimetric")


def test_from_file(speos: Speos):
    """Test create a project from file."""
    # Create a project from a file
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )

    # Check that scene is filled
    if server_version_checker.is_version_supported(2027, 0, 0):
        assert len(p.scene_link.get().materials) == 3
        assert len(p.optical_properties) == 3
    else:
        assert len(p.scene_link.get().materials) == 4
        assert len(p.optical_properties) == 4
        # Check that ambient mat has no sop
        feat_op_ambients = p.find(name=p.scene_link.get().materials[-1].name)
        assert len(feat_op_ambients) == 1
        assert feat_op_ambients[0].sop_template_link is None
    assert len(p.scene_link.get().sensors) == 1
    assert len(p.sensors) == 1
    assert len(p.scene_link.get().sources) == 2
    assert len(p.sources) == 2
    assert len(p.scene_link.get().simulations) == 1
    assert len(p.simulations) == 1

    feat_sims = p.find(name=p.scene_link.get().simulations[0].name)
    assert len(feat_sims) == 1
    assert type(feat_sims[0]) is SimulationDirect
    assert type(p.simulations[0]) is SimulationDirect

    # Check that feature can be retrieved
    feat_ops = p.find(name=p.scene_link.get().materials[2].name)
    assert len(feat_ops) == 1
    assert isinstance(feat_ops[0], OptProp)

    # And that the feature retrieved has a real impact on the project
    feat_ops[0].set_surface_mirror().reflectance = 60
    feat_ops[0].commit()
    mat2 = p.scene_link.get().materials[2]
    if mat2.HasField("sop_guid"):
        assert speos.client[mat2.sop_guid].get().HasField("mirror")
        assert speos.client[mat2.sop_guid].get().mirror.reflectance == 60
    else:
        assert speos.client[mat2.sop_guids[0]].get().HasField("mirror")
        assert speos.client[mat2.sop_guids[0]].get().mirror.reflectance == 60

    # Retrieve another feature
    feat_ssrs = p.find(name=p.scene_link.get().sensors[0].name)
    assert len(feat_ssrs) == 1
    assert type(feat_ssrs[0]) is SensorIrradiance

    # And that we can modify it (and that other values are not overridden by default values)
    feat_ssrs[0].set_type_colorimetric().set_wavelengths_range().end = 800
    feat_ssrs[0].commit()
    ssr_link = speos.client[p.scene_link.get().sensors[0].sensor_guid]
    ssr_data = ssr_link.get()
    if isinstance(ssr_link, SensorTemplateLinkV2):
        assert ssr_data.HasField("irradiance")
        irradiance_data = ssr_data.irradiance
        colorimetric_data = irradiance_data.mode_colorimetric
        assert irradiance_data.HasField("mode_colorimetric")
    else:
        assert ssr_data.HasField("irradiance_sensor_template")
        irradiance_data = ssr_data.irradiance_sensor_template
        colorimetric_data = irradiance_data.sensor_type_colorimetric
        assert irradiance_data.HasField("sensor_type_colorimetric")
    assert colorimetric_data.wavelengths_range.w_end == 800
    assert colorimetric_data.wavelengths_range.w_sampling == 25
    assert irradiance_data.dimensions.x_sampling == 500


def test_from_file_threads_limited(speos: Speos):
    """Test change Number of threads used."""
    # Create a project from a file
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )

    assert len(p.scene_link.get().simulations) == 1

    feat_sims = p.find(name=p.scene_link.get().simulations[0].name)
    assert len(feat_sims) == 1

    # Choose number of threads
    threads_nb = 8

    # Compute on CPU with the amount of threads selected
    feat_sims[0].compute_CPU(threads_number=threads_nb)
    assert feat_sims[0].simulation_template_link.get().metadata[
        "SimulationSetting::OPTThreadNumber"
    ] == "int::" + str(threads_nb)


@pytest.mark.supported_speos_versions(min=271)
def test_from_gltf_file(speos: Speos):
    """Test create a project from a gltf (binary ``.glb``) file."""
    # Create a project from a gltf file
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "simulations" / "cute-love-heart.glb"),
    )

    scene_data = p.scene_link.get()

    # A gltf file only carries geometry and its materials
    assert scene_data.part_guid != ""
    assert len(scene_data.sources) == 0
    assert len(scene_data.sensors) == 0
    assert len(scene_data.simulations) == 0

    # The gltf scene node is loaded as a sub part of the root part
    root_part_data = speos.client[scene_data.part_guid].get()
    assert len(root_part_data.body_guids) == 0
    assert len(root_part_data.parts) == 1
    assert root_part_data.parts[0].name == "cute-love-heart"

    sub_part_feats = p.find(name=".*", name_regex=True, feature_type=Part)
    assert len(sub_part_feats) == 1
    assert type(sub_part_feats[0]) is Part.SubPart
    assert sub_part_feats[0]._name == "cute-love-heart"

    # The sub part holds the meshed body and its faces
    sub_part_data = speos.client[root_part_data.parts[0].part_guid].get()
    assert len(sub_part_data.body_guids) == 1
    body_data = speos.client[sub_part_data.body_guids[0]].get()
    assert body_data.name == "cute-love-heart"
    assert len(body_data.face_guids) == 1

    body_feats = p.find(name="cute-love-heart/.*", name_regex=True, feature_type=Body)
    assert len(body_feats) == 1
    assert body_feats[0]._name == "cute-love-heart"
    assert type(body_feats[0]) is Body

    face_feats = p.find(
        name="cute-love-heart/cute-love-heart/.*", name_regex=True, feature_type=Face
    )
    assert len(face_feats) == 1
    assert type(face_feats[0]) is Face
    assert len(face_feats[0].vertices_data) != 0

    # The gltf material is loaded as an optical property pointing to a svbrdf file
    assert len(scene_data.materials) == 1
    op_feats = p.find(name=".*", name_regex=True, feature_type=OptProp)
    assert len(op_feats) == 1
    assert op_feats[0]._name == "Material_0_instance"
    # Texture layers are not created: coordinates are stored inside the svbrdf file
    assert op_feats[0].texture is None
    assert op_feats[0].sop_library.file_uri.endswith("gltfsvbrdf")
    # The material is applied on the body loaded from the gltf file
    assert len(op_feats[0].geometries) == 1
    assert op_feats[0].geometries[0].startswith("cute-love-heart/cute-love-heart/")


def test_find_geom(speos: Speos):
    """Test find geometry feature in a project."""
    # Create a project from a file
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )

    # Check that scene is filled
    assert p.scene_link.get().part_guid != ""

    # Check that RootPart feature can be retrieved
    part_data = speos.client[p.scene_link.get().part_guid].get()
    feat_rps = p.find(name="", feature_type=Part)
    assert len(feat_rps) == 1
    assert type(feat_rps[0]) is Part

    # Check that body can be retrieved
    assert len(part_data.body_guids) == 3
    body1_data = speos.client[part_data.body_guids[1]].get()
    feat_bodies = p.find(name=body1_data.name, feature_type=Part)
    assert len(feat_bodies) == 1
    assert type(feat_bodies[0]) is Body

    # Check that face can be retrieved
    assert len(body1_data.face_guids) > 4
    face2_data = speos.client[body1_data.face_guids[2]].get()
    feat_faces = p.find(name=body1_data.name + "/" + face2_data.name, feature_type=Part)
    assert len(feat_faces) == 1
    assert type(feat_faces[0]) is Face

    # Retrieve several features

    # All bodies
    all_bodies = p.find(name=".*", name_regex=True, feature_type=Part)
    assert len(all_bodies) == 3
    assert all_bodies[0]._name == "Solid Body in SOURCE2:2920204960"
    assert all_bodies[1]._name == "Solid Body in SOURCE1:2494956811"
    assert all_bodies[2]._name == "Solid Body in GUIDE:1379760262"

    # All faces of all bodies
    all_faces = p.find(name=".*/.*", name_regex=True, feature_type=Part)
    assert len(all_faces) == 23

    # All faces of specific body
    all_faces = p.find(name="Solid Body in GUIDE.*/.*", name_regex=True, feature_type=Part)
    assert len(all_faces) == 11


@pytest.mark.supported_speos_versions(min=252)
def test_preview_visual_data(speos: Speos):
    """Test preview visualization data inside a project."""
    # preview irradiance sensor data
    p1 = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )
    p1.preview()

    # preview irradiance sensor visual data and camera sensor visual data
    p2 = Project(
        speos=speos,
        path=str(Path(test_path) / "Inverse_SeveralSensors.speos" / "Inverse_SeveralSensors.speos"),
    )
    p2.preview()

    # preview radiance sensor visual data
    p2.create_sensor(name="radiance_sensor", feature_type=SensorRadiance)
    p2.preview()

    # preview luminaire source
    # preview when there is cad
    sr = p2.create_source(name="Luminaire_source", feature_type=SourceLuminaire)
    sr.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    sr.spectrum.set_halogen()
    sr.commit()
    p2.preview()
    # preview when there is no cad
    p3 = Project(speos=speos)
    p3.create_root_part().commit()  # Needed for 251 server.
    sr = p3.create_source(name="Luminaire_source.2", feature_type=SourceLuminaire)
    sr.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    sr.commit()
    p3.preview()

    # preview rayfile source
    sr = p2.create_source(name="Rayfile_source", feature_type=SourceRayFile)
    sr.ray_file_uri = Path(test_path) / "Rays.ray"
    sr.commit()
    p2.preview()

    # preview surface
    # preview from direct creation
    # constant exitance
    p2_root_part = p2.find(name="", feature_type=Part)[0]
    p2_body1 = p2_root_part.create_body(name="TheBodyB").commit()
    face = p2_body1.create_face(name="TheFaceF")
    face.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face.facets = [0, 1, 2]
    face.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face.commit()
    sr = p2.create_source(name="Surface.1", feature_type=SourceSurface)

    sr.set_exitance_constant().geometries = [(GeoRef.from_native_link("TheBodyB/TheFaceF"), False)]
    sr.commit()
    p2.preview()
    # variable exitance
    sr.set_spectrum_from_xmp_file()
    sr.set_exitance_variable().xmp_file_uri = (
        Path(test_path) / "PROJECT.Direct-no-Ray.Irradiance Ray Spectral.xmp"
    )
    sr.commit()
    p2.preview()
    # preview from loaded file
    p4 = Project(
        speos=speos,
        path=str(Path(test_path) / "error_data.speos" / "error_data.speos"),
    )
    p4.preview()

    # preview 3d irradiance sensor
    # test creating 3d irradiance sensor
    p5 = Project(speos=speos, path=str(Path(test_path) / "Prism.speos" / "Prism.speos"))
    ssr_3d = p5.create_sensor(name="Sensor3D", feature_type=Sensor3DIrradiance)
    body = p5.find(name="PrismBody", name_regex=True, feature_type=Body)[0]
    ssr_3d.geometries = [body.geo_path]
    ssr_3d.commit()
    p5.preview()
    # test loading 3d irradiance sensor
    p6 = Project(speos=speos, path=str(Path(test_path) / "Prism.speos" / "Prism_3D.speos"))
    p6.preview()

    # preview cad meshing
    # test reading mesh which is only inside sub-subpart.
    p7 = Project(speos=speos)
    root_part = p7.create_root_part().commit()
    child_part1 = root_part.create_sub_part(name="SubPart.1")
    child_part1.axis_system = [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    child_part1.commit()

    child_part2 = child_part1.create_sub_part(name="SubPart.2")
    child_part2.axis_system = [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    child_part2.commit()

    body1 = child_part2.create_body(name="Body.1")
    face = body1.create_face(name="Face.1")
    face.vertices = [0, 1, 2, 0, 2, 2, 1, 2, 2]
    face.facets = [0, 1, 2]
    face.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face.commit()
    child_part2.commit()
    p7.preview()

    # intensity
    p8 = Project(
        speos=speos,
        path=str(Path(test_path) / "Intensity_test.speos" / "Intensity_test.speos"),
    )
    p8.preview()


@pytest.mark.supported_speos_versions(min=252)
def test_creation_errors(speos: Speos):
    """Test to validate errors on sensor creation."""
    p = Project(speos=speos)

    with pytest.raises(TypeError, match="Requested feature"):
        p.create_sensor(name="test", feature_type=SourceSurface)

    with pytest.raises(TypeError, match="Requested feature"):
        p.create_source(name="test", feature_type=SensorRadiance)  # ty: ignore[no-matching-overload]

    with pytest.raises(TypeError, match="Requested feature"):
        p.create_simulation(name="test", feature_type=SensorIrradiance)

    with pytest.raises(TypeError, match="Irradiance3DSensorParameters"):
        p.create_sensor(
            name="Sensor3D", feature_type=Sensor3DIrradiance, parameters=RadianceSensorParameters()
        )
    with pytest.raises(TypeError, match="RadianceSensorParameters"):
        p.create_sensor(
            name="radiance_sensor",
            feature_type=SensorRadiance,
            parameters=IrradianceSensorParameters(),
        )
    with pytest.raises(TypeError, match="IrradianceSensorParameters"):
        p.create_sensor(
            name="irradiance_sensor",
            feature_type=SensorIrradiance,
            parameters=RadianceSensorParameters(),
        )
    with pytest.raises(TypeError, match="PolarIntensitySensorParameters"):
        p.create_sensor(
            name="irradiance_sensor",
            feature_type=SensorPolarIntensity,
            parameters=RadianceSensorParameters(),
        )
    with pytest.raises(TypeError, match="CameraSensorParameters"):
        p.create_sensor(
            name="irradiance_sensor",
            feature_type=SensorCamera,
            parameters=RadianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="ObserverSensorParameters"):
        p.create_sensor(
            name="irradiance_sensor",
            feature_type=SensorObserver,
            parameters=RadianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="SurfaceSourceParameters"):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="surface_source",
            feature_type=SourceSurface,
            parameters=IrradianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="LuminaireSourceParameters"):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="luminaire_source",
            feature_type=SourceLuminaire,
            parameters=IrradianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="RayFileSourceParameters"):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="rayfile_source",
            feature_type=SourceRayFile,
            parameters=IrradianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="DisplayParameters"):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="display_source",
            feature_type=SourceDisplay,
            parameters=IrradianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="AmbientNaturalLightParameters"):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="ambient_light",
            feature_type=SourceAmbientNaturalLight,
            parameters=IrradianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="AmbientEnvironmentParameters"):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="ambient_light",
            feature_type=SourceAmbientEnvironment,
            parameters=IrradianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="ThermicSourceParameters"):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="thermic_source",
            feature_type=SourceThermic,
            parameters=IrradianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="DirectSimulationParameters"):
        p.create_simulation(
            name="simulation",
            feature_type=SimulationDirect,
            parameters=IrradianceSensorParameters(),
        )

    with pytest.raises(TypeError, match="InverseSimulationParameters"):
        p.create_simulation(
            name="simulation",
            feature_type=SimulationInverse,
            parameters=IrradianceSensorParameters(),
        )


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_unsupported_type(speos: Speos):
    """Test that _create_speos_feature_preview returns the plotter unchanged for unsupported types.

    Covers the early-return branch when the feature is not one of the recognised types
    (e.g. OptProp, SimulationDirect, GroundPlane).
    """
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )

    mock_plotter = MagicMock()

    # OptProp is not a supported type – plotter must come back unchanged
    opt_feature = p.find(name=".*", name_regex=True, feature_type=OptProp)[0]
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=opt_feature, scene_seize=100.0
    )
    assert result is mock_plotter
    mock_plotter.plot.assert_not_called()

    # SimulationDirect is also not a supported type
    sim_feature = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=sim_feature, scene_seize=100.0
    )
    assert result is mock_plotter
    mock_plotter.plot.assert_not_called()


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_sensor_irradiance(speos: Speos):
    """Test _create_speos_feature_preview for SensorIrradiance (case _: branch).

    SensorIrradiance falls through to the default ``case _`` branch which calls
    ``plotter.plot(speos_feature.visual_data.data, ...)``.
    The coordinate-system branch then plots x/y/z axes (3-axis path).
    """
    p = Project(speos=speos)
    sensor = p.create_sensor(name="Irradiance.Preview", feature_type=SensorIrradiance)
    sensor.commit()

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=sensor, scene_seize=100.0
    )

    assert result is mock_plotter
    # visual data plotted + x/y/z coordinate axes = at least 4 calls
    assert mock_plotter.plot.call_count >= 4


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_sensor_radiance(speos: Speos):
    """Test _create_speos_feature_preview for SensorRadiance (case _: branch, 2-axis coords).

    SensorRadiance also uses ``case _`` for the mesh plot, but only x/y axes are drawn
    (SensorRadiance | SourceSurface coordinate branch).
    """
    p = Project(speos=speos)
    sensor = p.create_sensor(name="Radiance.Preview", feature_type=SensorRadiance)
    sensor.commit()

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=sensor, scene_seize=100.0
    )

    assert result is mock_plotter
    # 1 mesh plot + 2 coordinate axes (x=red, y=green) = 3 calls
    assert mock_plotter.plot.call_count >= 3


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_sensor_camera(speos: Speos):
    """Test _create_speos_feature_preview for SensorCamera (case _: branch, 3-axis coords)."""
    p = Project(speos=speos)
    sensor = p.create_sensor(name="Camera.Preview", feature_type=SensorCamera)
    mode_photometric = sensor.set_mode_photometric()
    mode_photometric.transmittance_file_uri = str(
        Path(test_path) / "CameraInputFiles" / "CameraTransmittance.spectrum"
    )
    mode_color = mode_photometric.set_mode_color()
    mode_color.red_spectrum_file_uri = str(
        Path(test_path) / "CameraInputFiles" / "CameraSensitivityRed.spectrum"
    )
    mode_color.green_spectrum_file_uri = str(
        Path(test_path) / "CameraInputFiles" / "CameraSensitivityGreen.spectrum"
    )
    mode_color.blue_spectrum_file_uri = str(
        Path(test_path) / "CameraInputFiles" / "CameraSensitivityBlue.spectrum"
    )
    sensor.commit()

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=sensor, scene_seize=100.0
    )

    assert result is mock_plotter
    # mesh plot(s) + 3 coordinate axes = at least 4 calls
    assert mock_plotter.plot.call_count >= 4


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_sensor_xmp_intensity(speos: Speos):
    """Test _create_speos_feature_preview for SensorXMPIntensity (case _: branch, no coords)."""
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "Intensity_test.speos" / "Intensity_test.speos"),
    )
    intensity_sensors = p.find(name=".*", name_regex=True, feature_type=SensorXMPIntensity)
    assert len(intensity_sensors) >= 1

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=intensity_sensors[0], scene_seize=100.0
    )

    assert result is mock_plotter
    # at least the mesh/data plot call
    assert mock_plotter.plot.call_count >= 1


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_source_luminaire(speos: Speos):
    """Test _create_speos_feature_preview for SourceLuminaire (ray branch, 3-axis coords)."""
    p = Project(speos=speos)
    p.create_root_part().commit()
    sr = p.create_source(name="Luminaire.Preview", feature_type=SourceLuminaire)
    sr.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    sr.spectrum.set_halogen()
    sr.commit()

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=sr, scene_seize=100.0
    )

    assert result is mock_plotter
    # ray arrows + 3 coordinate axes = at least 4 calls
    assert mock_plotter.plot.call_count >= 4


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_source_rayfile(speos: Speos):
    """Test _create_speos_feature_preview for SourceRayFile (ray branch, 3-axis coords)."""
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )
    # Add a ray-file source so the SourceRayFile branch is exercised
    sr = p.create_source(name="RayFile.Preview", feature_type=SourceRayFile)
    sr.ray_file_uri = Path(test_path) / "Rays.ray"
    sr.commit()

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=sr, scene_seize=100.0
    )

    assert result is mock_plotter
    # ray arrows + 3 coordinate axes = at least 4 calls
    assert mock_plotter.plot.call_count >= 4


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_source_surface(speos: Speos):
    """Test _create_speos_feature_preview for SourceSurface (ray branch, 2-axis coords)."""
    p = Project(
        speos=speos,
        path=str(
            Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "LG_50M_Colorimetric_short.sv5"
        ),
    )
    surface_sources = p.find(name=".*", name_regex=True, feature_type=SourceSurface)
    assert len(surface_sources) >= 1

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=surface_sources[0], scene_seize=100.0
    )

    assert result is mock_plotter
    # ray arrows + 2 coordinate axes (x=red, y=green) = at least 3 calls
    assert mock_plotter.plot.call_count >= 3


@pytest.mark.supported_speos_versions(min=261)
def test_create_speos_feature_preview_lightbox(speos: Speos):
    """Test _create_speos_feature_preview for LightBox covering both mesh and ray sub-branches.

    The LightBox ``case LightBox()`` branch iterates over visual_data entries:
    - When ``data.data`` is a list → ray arrows are plotted.
    - When ``data.data`` is a PolyData mesh → mesh is plotted with edge/color kwargs.
    The coordinate system (3-axis) is then drawn from the first visual_data entry.
    """
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "lightbox" / "Direct.1.speos"),
    )
    lightboxes = p.find(name=".*", name_regex=True, feature_type=LightBox)
    assert len(lightboxes) >= 1

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=lightboxes[0], scene_seize=100.0
    )

    assert result is mock_plotter
    # at least one plotter.plot call from either ray arrows or mesh data
    assert mock_plotter.plot.call_count >= 1


@pytest.mark.supported_speos_versions(min=261)
def test_create_speos_feature_preview_lightbox_ray_data(speos: Speos):
    """Test _create_speos_feature_preview LightBox branch when visual_data contains ray entries.

    Uses the second lightbox in Direct.1.speos which contains a ray-file source,
    exercising the ``isinstance(data.data, list)`` inner branch.
    """
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "lightbox" / "Direct.1.speos"),
    )
    lightboxes = p.find(name=".*", name_regex=True, feature_type=LightBox)
    assert len(lightboxes) >= 2

    mock_plotter = MagicMock()
    # Iterate over both lightboxes to ensure both mesh and ray sub-branches are hit
    for lb in lightboxes:
        mock_plotter.reset_mock()
        p._create_speos_feature_preview(plotter=mock_plotter, speos_feature=lb, scene_seize=100.0)
        assert mock_plotter.plot.call_count >= 1


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_scene_seize_zero(speos: Speos):
    """Test _create_speos_feature_preview with scene_seize=0 (edge case).

    Ensures that a zero scene size does not cause errors and the plotter is still returned.
    """
    p = Project(speos=speos)
    sensor = p.create_sensor(name="Irradiance.Zero", feature_type=SensorIrradiance)
    sensor.commit()

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=sensor, scene_seize=0.0
    )
    assert result is mock_plotter
    assert mock_plotter.plot.call_count >= 1


@pytest.mark.supported_speos_versions(min=252)
def test_create_speos_feature_preview_3d_irradiance(speos: Speos):
    """Test _create_speos_feature_preview for Sensor3DIrradiance (case _: branch, no coords).

    Sensor3DIrradiance does not populate a coordinate system, so only the mesh plot is expected.
    """
    p = Project(speos=speos, path=str(Path(test_path) / "Prism.speos" / "Prism.speos"))
    ssr_3d = p.create_sensor(name="Sensor3D.Preview", feature_type=Sensor3DIrradiance)
    body_feat = p.find(name="PrismBody", name_regex=True, feature_type=Body)[0]
    ssr_3d.geometries = [body_feat.geo_path]
    ssr_3d.commit()

    mock_plotter = MagicMock()
    result = p._create_speos_feature_preview(
        plotter=mock_plotter, speos_feature=ssr_3d, scene_seize=100.0
    )

    assert result is mock_plotter
    # At least one plot call for the 3D mesh
    assert mock_plotter.plot.call_count >= 1


@pytest.mark.supported_speos_versions(min=252)
def test_change_loaded_mesh(speos: Speos):
    """Test changed loaded mesh."""
    # load initial file
    p = Project(speos=speos, path=str(Path(test_path) / "MeshChange.speos" / "MeshChange.speos"))
    body_1 = p.find(name=".*", name_regex=True, feature_type=Body)[0]
    assert isinstance(body_1, Body)
    face_1 = body_1._geom_features[0]
    assert isinstance(face_1, Face)

    # store original data
    orig_value = deepcopy(face_1._face)

    # change vertice
    vertices = list(face_1._face.vertices)
    for i, value in enumerate(face_1._face.vertices):
        if (i + 2) % 3 == 0:
            vertices[i] = 1
    face_1._face.vertices[:] = vertices
    face_1.commit()

    # validate change occurred
    assert face_1._face != orig_value

    # export simulation
    sim = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    assert isinstance(sim, SimulationDirect)
    sim.export(Path(test_path) / "changed")

    # clean up
    clean_all_dbs(speos.client)

    # load change model
    p = Project(
        speos=speos,
        path=str(Path(test_path) / "changed" / "MeshChange.speos" / "MeshChange.speos"),
    )
    # remove portection
    p.remove_mesh_protection()

    body_1 = p.find(name=".*", name_regex=True, feature_type=Body)[0]
    assert isinstance(body_1, Body)
    face_1 = body_1._geom_features[0]
    assert isinstance(face_1, Face)

    # no change happened
    # @todo if this fails server side bug has been fixed and temporary remove protection function
    # can be deprecated
    if not server_version_checker.is_version_supported(2026, 1, 3):
        assert face_1._face == orig_value
        vertices = list(face_1._face.vertices)
        for i, value in enumerate(face_1._face.vertices):
            if (i + 2) % 3 == 0:
                vertices[i] = 1
        face_1._face.vertices[:] = vertices
        face_1.commit()
        assert face_1._face != orig_value
        sim = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
        assert isinstance(sim, SimulationDirect)
        sim.export(Path(test_path) / "changed_with_removed_protection")

        # clean up
        clean_all_dbs(speos.client)
        p = Project(
            speos=speos,
            path=str(
                Path(test_path)
                / "changed_with_removed_protection"
                / "MeshChange.speos"
                / "MeshChange.speos"
            ),
        )
        p.remove_mesh_protection()
        body_1 = p.find(name=".*", name_regex=True, feature_type=Body)[0]
        assert isinstance(body_1, Body)
        face_1 = body_1._geom_features[0]
        assert isinstance(face_1, Face)

        # validate that with remove protection change did happen
        assert face_1._face != orig_value
    else:
        assert face_1._face != orig_value


@pytest.mark.supported_speos_versions(min=271)
def test_fast_transmission_gathering(speos: Speos):
    """Test creation of the fast transmission gathering feature."""
    p = Project(speos=speos)
    root_part = p.create_root_part()
    body = root_part.create_body(name="TheBodyB")
    face = body.create_face(name="TheFaceF")
    face.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face.facets = [0, 1, 2]
    face.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]

    body2 = root_part.create_body(name="TheBodyC")
    face = body2.create_face(name="TheFaceG")
    face.vertices = [0, 0, 0, -1, 0, 0, 0, -1, 0]
    face.facets = [0, 1, 2]
    face.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    ftg = p.create_fast_transmission_gathering()
    assert isinstance(ftg, FastTransmissionGathering)
    assert ftg.geometries == []

    # Only one fast transmission gathering feature per project
    assert p.create_fast_transmission_gathering() is ftg
    assert len(p.find(name="", feature_type=FastTransmissionGathering)) == 1

    # Geometries can be given as GeoRef
    ftg.geometries = [GeoRef.from_native_link("TheBodyB"), GeoRef.from_native_link("TheBodyC")]
    assert ftg.geometries == ["TheBodyB", "TheBodyC"]

    # Unsupported geometry input
    with pytest.raises(TypeError, match="is not supported as fast transmission gathering"):
        ftg.geometries = [42]

    # Commit -> the scene is updated
    ftg.commit()
    scene_data = p.scene_link.get()
    assert scene_data.HasField("fast_transmission_gathering")
    assert scene_data.fast_transmission_gathering.geometries.geo_paths == [
        "TheBodyB",
        "TheBodyC",
    ]

    # Clean the geometries -> the geometry field is removed
    ftg.geometries = None
    assert not ftg._fast_transmission_gathering.HasField("geometries")
    assert ftg.geometries is None

    # Local modification then reset -> server data is retrieved back
    ftg.geometries = [GeoRef.from_native_link("TheBodyB")]
    assert ftg.geometries == ["TheBodyB"]
    ftg.reset()
    assert ftg.geometries == ["TheBodyB", "TheBodyC"]

    # get / __str__
    assert ftg.get(key="geo_paths") == ["TheBodyB", "TheBodyC"]
    assert isinstance(str(ftg), str)

    # Delete -> the field is removed from the scene
    ftg.delete()
    assert p.scene_link.get().HasField("fast_transmission_gathering") is False

    # Test export and verify import of a lightbox with fast transmission gathering
    lb = p.create_lightbox(name="Lightbox.FTG")
    lb_root = lb.create_root_part()
    lb_body = lb_root.create_body(name="TheBodyB")
    lb_face = lb_body.create_face(name="TheFaceF")
    lb_face.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    lb_face.facets = [0, 1, 2]
    lb_face.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    lb_root.commit()
    lb_opt = lb.create_optical_property(name="TheOpticalProperty_lightbox")
    lb_opt.geometries = [GeoRef.from_native_link("TheBodyB")]

    lb_ftg = lb.create_fast_transmission_gathering()
    lb_ftg.geometries = [GeoRef.from_native_link("TheBodyB")]
    lb_ftg.commit()
    lb.export(Path(test_path) / "simulations" / "Lightbox_FTG_export.SPEOSLightBox")

    p2 = Project(
        speos=speos,
    )
    lb2 = p2.create_lightbox(
        name="Lightbox.FTG",
        lightbox=LightBoxFileInstance(
            file=Path(test_path)
            / "simulations"
            / "Lightbox_FTG_export.SPEOSLightBox"
            / "Lightbox_FTG_export.SPEOSLightBox"
        ),
    )
    lb2.commit()
    lb2_ftg = lb2.find(name="", feature_type=FastTransmissionGathering)[0]
    assert isinstance(lb2_ftg, FastTransmissionGathering)
    assert len(lb2_ftg.geometries) == 1
    assert "TheBodyB" in str(lb2_ftg.geometries[0])

    clean_all_dbs(speos.client)


@pytest.mark.supported_speos_versions(min=271)
def test_load_fast_transmission_gathering(speos: Speos):
    """Test loading of the FTG feature from a speos file or lightbox file."""
    p = Project(
        speos=speos,
        path=Path(test_path) / "simulations" / "Direct_FTG.speos",
    )
    ftg = p.find(name="", feature_type=FastTransmissionGathering)[0]
    assert isinstance(ftg, FastTransmissionGathering)
    assert len(ftg.geometries) == 1
    assert ftg.geometries == ["Solid:3801360539"]
    direct_sim = p.find(name=".*", name_regex=True, feature_type=SimulationDirect)[0]
    assert direct_sim.fast_transmission_gathering is True

    p2 = Project(
        speos=speos,
        path=Path(test_path) / "simulations" / "Inverse_FTG.speos",
    )
    ftg2 = p2.create_fast_transmission_gathering()
    assert isinstance(ftg2, FastTransmissionGathering)
    assert len(ftg2.geometries) == 1
    assert ftg2.geometries == ["Solid:3801360539"]
    inverse_sim = p2.find(name=".*", name_regex=True, feature_type=SimulationInverse)[0]
    assert inverse_sim.fast_transmission_gathering is True
    inverse_sim.fast_transmission_gathering = False
    inverse_sim.commit()
    assert inverse_sim.fast_transmission_gathering is False

    p3 = Project(
        speos=speos,
    )
    lb = p3.create_lightbox(
        name="Lightbox.FTG",
        lightbox=LightBoxFileInstance(
            file=Path(test_path) / "simulations" / "Lightbox_FTG.SPEOSLightBox",
        ),
    )
    lb.commit()
    lb_ftg = lb.find(name="", feature_type=FastTransmissionGathering)[0]
    assert isinstance(lb_ftg, FastTransmissionGathering)
    assert len(lb_ftg.geometries) == 1
    assert lb_ftg.geometries == ["Solid:3801360539"]

    p4 = Project(
        speos=speos,
    )
    lb2 = p4.create_lightbox(
        name="Lightbox_password.FTG",
        lightbox=LightBoxFileInstance(
            file=Path(test_path) / "simulations" / "Lightbox_FTG_123456.SPEOSLightBox",
            password="123456",
        ),
    )
    lb2.commit()
    lb2_ftg = lb2.find(name="", feature_type=FastTransmissionGathering)[0]
    assert isinstance(lb2_ftg, FastTransmissionGathering)
    assert len(lb2_ftg.geometries) == 1
    assert lb2_ftg.geometries == ["Solid:3801360539"]

    clean_all_dbs(speos.client)


@pytest.mark.supported_speos_versions(min=271)
def test_activate_in_simulation(speos: Speos):
    """Test activation of the FTG in a direct and in an inverse simulation."""
    p = Project(speos=speos)

    root_part = p.create_root_part()
    body = root_part.create_body(name="TheBodyB")
    face = body.create_face(name="TheFaceF")
    face.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face.facets = [0, 1, 2]
    face.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    ftg = p.create_fast_transmission_gathering()
    ftg.geometries = [body]
    ftg.commit()

    # A source and a sensor are mandatory to commit a simulation
    source = p.create_source(name="Surface.FTG", feature_type=SourceSurface)
    source.set_exitance_constant().geometries = [(face.geo_path, False)]
    # A polychromatic spectrum is mandatory for the inverse simulation
    source.spectrum.set_halogen()
    source.commit()
    sensor = p.create_sensor(name="Irradiance.FTG", feature_type=SensorIrradiance)
    # A colorimetric sensor is mandatory for the inverse simulation
    sensor.set_type_colorimetric()
    sensor.commit()

    sim = p.create_simulation(name="Simulation.FTG", feature_type=SimulationDirect)
    sim.source_paths = [source._name]
    sim.sensor_paths = [sensor._name]

    # Deactivated by default
    assert sim.fast_transmission_gathering is False

    # Activate and commit
    sim.fast_transmission_gathering = True
    assert sim.fast_transmission_gathering is True
    sim.commit()
    direct_template = sim._simulation_template.direct_mc_simulation_template
    assert direct_template.fast_transmission_gathering is True

    # Deactivate and commit
    sim.fast_transmission_gathering = False
    sim.commit()
    assert direct_template.fast_transmission_gathering is False

    clean_all_dbs(speos.client)
