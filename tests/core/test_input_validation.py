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

"""Validation tests for public helpers across core modules."""

from pathlib import Path
from typing import Any, Callable, cast
import uuid

from ansys.api.speos.source.v1 import source_pb2
from ansys.api.speos.spectrum.v1 import spectrum_pb2
import numpy as np
import pytest

from ansys.speos.core import GeoRef, Intensity, Project, Spectrum, Speos
from ansys.speos.core.generic import general_methods
from ansys.speos.core.generic.general_methods import (
    _axis_frame,
    _rotation_matrix,
    _validate_axis_system12,
    _validate_scalar,
    _validate_vector3,
    normalize_vector,
)
from ansys.speos.core.generic.parameters import LuminaireSourceParameters, MeshData
from ansys.speos.core.ground_plane import GroundPlane
from ansys.speos.core.kernel.intensity_template import ProtoIntensityTemplate
from ansys.speos.core.kernel.scene import ProtoScene
from ansys.speos.core.opt_prop import TextureLayer
from ansys.speos.core.sensor import SensorCamera, SensorIrradiance, SensorObserver
from ansys.speos.core.simulation import SimulationDirect, SimulationVirtualBSDF
from ansys.speos.core.source import (
    BaseSource,
    SourceAmbientNaturalLight,
    SourceAmbientUniform,
    SourceDisplay,
    SourceLuminaire,
    SourceSurface,
    SourceThermic,
)
from tests.conftest import test_path
from tests.core.test_opt_prop import create_rect_face


@pytest.mark.parametrize(
    ("value", "error_type", "message"),
    [
        pytest.param(
            "bad", TypeError, "A white point must be a list or tuple of two finite numbers."
        ),
        pytest.param([0.31271], ValueError, "A white point must contain exactly two values."),
        pytest.param([True, 0.32902], TypeError, "White point values must be numeric."),
        pytest.param([0.31271, float("inf")], ValueError, "White point values must be finite."),
        pytest.param([0.31271, float("nan")], ValueError, "White point values must be finite."),
        pytest.param([0.31271, 10**1000], ValueError, "White point values must be finite."),
    ],
)
def test_validate_numeric_sequence_rejects_invalid_inputs(value, error_type, message) -> None:
    """Numeric sequence validators should raise precise errors for invalid inputs."""
    with pytest.raises(error_type, match=message):
        general_methods._validate_numeric_sequence(cast(Any, value), 2, "white point")


def test_validate_normalized_vector_rejects_invalid_inputs() -> None:
    """Normalized vector validator should reject non-finite and zero-length vectors."""
    with pytest.raises(ValueError, match="Cannot normalize a zero vector"):
        general_methods.normalize_vector([0.0, 0.0, 0.0])


def test_intensity_exit_geometries_returns_detached_native_paths() -> None:
    """The intensity getter returns copied native paths and an explicit unset value."""
    library = ProtoIntensityTemplate.Library()
    library_props = ProtoScene.SourceInstance.IntensityProperties.LibraryProperties()
    intensity_library = Intensity.Library(library, library_props)

    assert intensity_library.exit_geometries is None

    intensity_library.exit_geometries = [GeoRef.from_native_link("/Body/Face")]
    paths = intensity_library.exit_geometries

    assert paths == ["/Body/Face"]
    paths.append("/Other")
    assert intensity_library.exit_geometries == ["/Body/Face"]


@pytest.mark.parametrize(
    ("metadata", "error_type", "message"),
    [
        ({}, ValueError, "non-empty 'GeoPath'"),
        ({"GeoPath": ""}, ValueError, "non-empty 'GeoPath'"),
        ({"GeoPath": 42}, TypeError, "'GeoPath' metadata must be a string"),
    ],
)
def test_geo_ref_rejects_invalid_native_paths(metadata, error_type, message) -> None:
    """Native-link conversion should report malformed geometry paths clearly."""
    with pytest.raises(error_type, match=message):
        GeoRef("", "", metadata).to_native_link()


def test_geo_ref_native_path_round_trip() -> None:
    """A valid native geometry path is returned unchanged."""
    assert GeoRef.from_native_link("/Body/Face").to_native_link() == "/Body/Face"


@pytest.mark.parametrize(
    ("value", "error_type", "message"),
    [
        pytest.param(True, TypeError, "A scalar must be a finite number."),
        pytest.param("bad", TypeError, "A scalar must be a finite number."),
        pytest.param(float("inf"), ValueError, "A scalar must be finite."),
        pytest.param(float("nan"), ValueError, "A scalar must be finite."),
        pytest.param(10**1000, ValueError, "A scalar must be finite."),
    ],
)
def test_validate_scalar_rejects_invalid_inputs(value, error_type, message) -> None:
    """Scalar validator should reject unsupported and non-finite values."""
    with pytest.raises(error_type, match=message):
        general_methods._validate_scalar(cast(Any, value))


def test_axis_frame_validates_coordinate_frames() -> None:
    """Axis frame helper should accept rigid frames and reject invalid ones."""
    axis_system = np.array(
        [1.0, 2.0, 3.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
        dtype=float,
    )

    origin, rotation = general_methods._axis_frame(axis_system)

    assert np.allclose(origin, [1.0, 2.0, 3.0])
    assert np.allclose(rotation, np.eye(3))

    with pytest.raises(
        ValueError,
        match="An axis system must contain an orthonormal, right-handed coordinate frame.",
    ):
        general_methods._axis_frame(
            np.array(
                [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0],
                dtype=float,
            )
        )


def test_white_point_and_pathlike_helpers_validate_inputs() -> None:
    """White point and path-like helpers should validate values and preserve valid paths."""
    white_point = BaseSource.UserDefinedColorSpace.UserDefinedWhitePoint(
        userdefined_white_point=source_pb2.SourceTemplate.UserDefinedWhitePoint(),
        stable_ctr=True,
    )

    with pytest.raises(TypeError, match="White point values must be numeric."):
        white_point.white_point = [0.31271, True]

    with pytest.raises(ValueError, match="White point values must be finite."):
        white_point.white_point = [0.31271, float("nan")]

    assert general_methods._validate_pathlike(Path("test.spectrum"), "file_uri") == str(
        Path("test.spectrum")
    )


@pytest.mark.supported_speos_versions(min=252)
def test_source_setters_validate_inputs(speos: Speos, request: pytest.FixtureRequest) -> None:
    """Source setters validate input on features committed through Speos RPC."""
    project = Project(speos=speos)
    sources = []
    request.addfinalizer(lambda: [source.delete() for source in sources])
    luminaire_parameters = LuminaireSourceParameters()
    luminaire_parameters.intensity_file_uri = test_path / "IES_C_DETECTOR.ies"

    luminaire = cast(
        SourceLuminaire,
        project.create_source(
            name=f"Validation.Luminaire.{uuid.uuid4().hex}",
            feature_type=SourceLuminaire,
            parameters=luminaire_parameters,
        ),
    )
    luminaire.commit()
    sources.append(luminaire)
    with pytest.raises(TypeError, match="intensity_file_uri must be a string or Path."):
        luminaire.intensity_file_uri = cast(Any, 123)
    with pytest.raises(ValueError, match="An axis system must contain exactly twelve values."):
        luminaire.axis_system = [0.0] * 11
    with pytest.raises(TypeError, match="A scalar must be a finite number."):
        luminaire.flux.value = cast(Any, True)

    surface = cast(
        SourceSurface,
        project.create_source(
            name=f"Validation.Surface.{uuid.uuid4().hex}",
            feature_type=SourceSurface,
        ),
    )
    with pytest.raises(TypeError, match="flux_variation_file_uri must be a string or Path."):
        surface.flux_variation_file_uri = cast(Any, 12)
    with pytest.raises(TypeError, match="A scalar must be a finite number."):
        surface.relative_lag = cast(Any, "bad")

    thermic = cast(
        SourceThermic,
        project.create_source(
            name=f"Validation.Thermic.{uuid.uuid4().hex}",
            feature_type=SourceThermic,
        ),
    )
    with pytest.raises(TypeError, match="A scalar must be a finite number."):
        thermic.set_emissive_faces().temperature = cast(Any, True)

    ambient = cast(
        SourceAmbientUniform,
        project.create_source(
            name=f"Validation.Ambient.{uuid.uuid4().hex}",
            feature_type=SourceAmbientUniform,
        ),
    )
    ambient.commit()
    sources.append(ambient)
    with pytest.raises(TypeError, match="A scalar must be a finite number."):
        ambient.luminance = cast(Any, False)
    with pytest.raises(
        TypeError, match="A vector must be a list or tuple of three finite numbers."
    ):
        ambient.zenith_direction = cast(Any, "invalid")

    natural_light = cast(
        SourceAmbientNaturalLight,
        project.create_source(
            name=f"Validation.NaturalLight.{uuid.uuid4().hex}",
            feature_type=SourceAmbientNaturalLight,
        ),
    )
    natural_light.commit()
    sources.append(natural_light)
    with pytest.raises(TypeError, match="A scalar must be a finite number."):
        natural_light.turbidity = cast(Any, "bad")

    display = cast(
        SourceDisplay,
        project.create_source(
            name=f"Validation.Display.{uuid.uuid4().hex}",
            feature_type=SourceDisplay,
        ),
    )
    with pytest.raises(TypeError, match="image_file_uri must be a string or Path."):
        display.image_file_uri = cast(Any, 123)
    with pytest.raises(ValueError, match="A scalar must be finite."):
        display.x_start = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="An axis system must contain exactly twelve values."):
        display.axis_system = [0.0] * 11
    with pytest.raises(ValueError, match="Value must be greater than 0."):
        display.contrast_ratio = 0


def test_intensity_setters_validate_inputs() -> None:
    """Intensity helper setters should reject invalid inputs."""
    library = ProtoScene.SourceInstance.IntensityProperties.LibraryProperties()
    helper = Intensity.Library(
        library=ProtoIntensityTemplate.Library(),
        library_props=library,
    )

    with pytest.raises(TypeError, match="intensity_file_uri must be a string or Path."):
        helper.intensity_file_uri = 123

    with pytest.raises(ValueError, match="An axis system must contain exactly twelve values."):
        helper.orientation_axis_system = [0.0] * 11

    gaussian = Intensity.Gaussian(
        gaussian=ProtoIntensityTemplate.Gaussian(),
        gaussian_props=ProtoScene.SourceInstance.IntensityProperties.GaussianProperties(),
    )
    with pytest.raises(ValueError, match="fwhm_angle_x must be greater than or equal to 0."):
        gaussian.fwhm_angle_x = -1
    with pytest.raises(ValueError, match="fwhm_angle_y must be greater than or equal to 0."):
        gaussian.fwhm_angle_y = -1
    with pytest.raises(ValueError, match="total_angle must be in the interval ]0, 360]."):
        gaussian.total_angle = 0
    with pytest.raises(ValueError, match="An axis system must contain exactly twelve values."):
        gaussian.axis_system = [0.0] * 11

    cos = Intensity.Cos(cos=ProtoIntensityTemplate.Cos())
    with pytest.raises(ValueError, match="n must be greater than 0."):
        cos.n = 0
    with pytest.raises(ValueError, match="total_angle must be in the interval ]0, 360]."):
        cos.total_angle = 361


def test_spectrum_setters_validate_inputs() -> None:
    """Spectrum helper setters should reject invalid inputs."""
    monochromatic = Spectrum.Monochromatic(
        monochromatic=spectrum_pb2.Spectrum.Monochromatic(),
        stable_ctr=True,
    )
    with pytest.raises(ValueError, match="wavelength must be greater than 0."):
        monochromatic.wavelength = 0

    blackbody = Spectrum.Blackbody(blackbody=spectrum_pb2.Spectrum.BlackBody(), stable_ctr=True)
    with pytest.raises(ValueError, match="temperature must be greater than 0."):
        blackbody.temperature = -1

    sampled = Spectrum.Sampled(sampled=spectrum_pb2.Spectrum.Sampled(), stable_ctr=True)
    with pytest.raises(TypeError, match="wavelengths must be a list or tuple of finite numbers."):
        sampled.wavelengths = "bad"
    with pytest.raises(ValueError, match="wavelengths must contain only values greater than 0."):
        sampled.wavelengths = [400.0, -1.0]
    with pytest.raises(ValueError, match=r"values must be within \[0, 100\]."):
        sampled.values = [10.0, 150.0]
    with pytest.raises(TypeError, match="values must be a list or tuple of finite numbers."):
        sampled.values = "bad"

    library = Spectrum.Library(library=spectrum_pb2.Spectrum.Library(), stable_ctr=True)
    with pytest.raises(TypeError, match="file_uri must be a string or Path."):
        library.file_uri = 123


def test_ground_plane_setters_validate_inputs() -> None:
    """Ground plane setters should validate vector and scalar inputs."""
    ground = cast(GroundPlane, object.__new__(GroundPlane))
    ground._ground = ProtoScene.GroundPlane()

    with pytest.raises(ValueError, match="A vector must contain exactly three values."):
        ground.ground_origin = [0.0, 0.0]

    with pytest.raises(
        TypeError, match="A vector must be a list or tuple of three finite numbers."
    ):
        ground.ground_zenith = "invalid"

    with pytest.raises(ValueError, match="ground_height must be greater than 0."):
        ground.ground_height = 0


def test_face_setters_validate_inputs(speos: Speos) -> None:
    """Face helpers should validate invalid mesh inputs on real backend objects."""
    project = Project(speos=speos)
    root_part = project.create_root_part()
    body = root_part.create_body(name="Validation.Body")
    face = body.create_face(name="Validation.Face")

    with pytest.raises(TypeError, match="vertices must be a list or tuple of numeric values."):
        face.vertices = cast(Any, "bad")
    with pytest.raises(ValueError, match="vertices length must be a multiple of 3."):
        face.vertices = [0.0, 1.0]
    with pytest.raises(TypeError, match="vertices elements must be int or float."):
        face.vertices = [0.0, 0.0, "x"]

    face.vertices = [0.0, 0.0, 0.0, 1.0, 0.0, 0.0]

    with pytest.raises(TypeError, match="facets must be a list or tuple of integers."):
        face.facets = cast(Any, "bad")
    with pytest.raises(TypeError, match="facets elements must be int."):
        face.facets = [0, 1, 2.5]
    with pytest.raises(
        ValueError,
        match="facets contain index out of range relative to vertices.",
    ):
        face.facets = [0, 1, 2]

    with pytest.raises(TypeError, match="normals must be a list or tuple of numeric values."):
        face.normals = cast(Any, "bad")
    with pytest.raises(ValueError, match="normals length must be a multiple of 3."):
        face.normals = [0.0, 0.0]
    with pytest.raises(TypeError, match="normals elements must be int or float."):
        face.normals = [0.0, 0.0, "z"]
    with pytest.raises(
        ValueError,
        match="normals length must match vertices length when vertices are set.",
    ):
        face.normals = [0.0, 0.0, 1.0]

    with pytest.raises(
        TypeError,
        match="vertices_data must be a list or tuple of MeshData objects.",
    ):
        face.vertices_data = cast(Any, "bad")
    with pytest.raises(TypeError, match="vertices_data items must be MeshData instances."):
        face.vertices_data = cast(Any, ["bad"])
    with pytest.raises(
        ValueError,
        match="vertices_data item names must be non-empty strings.",
    ):
        face.vertices_data = [MeshData(name="", data=[0.0, 1.0, 0.0, 0.0])]


def test_sensor_setters_validate_inputs(speos: Speos) -> None:
    """Sensor helpers should validate invalid scalar inputs on real backend objects."""
    project = Project(speos=speos)

    camera = cast(
        SensorCamera,
        cast(object, project.create_sensor(name="Validation.Camera", feature_type=SensorCamera)),
    )
    with pytest.raises(TypeError, match="Value must be an integer."):
        camera.lxp_path_number = cast(Any, 1.5)
    with pytest.raises(ValueError, match="Value must be greater than 0."):
        camera.lxp_path_number = cast(Any, -1)
    camera.lxp_path_number = 2
    camera.lxp_path_number = cast(Any, None)
    assert camera.lxp_path_number is None
    with pytest.raises(ValueError, match="An axis system must contain exactly twelve values."):
        camera.axis_system = [0.0] * 11
    wavelengths_range = camera.set_mode_photometric().set_wavelengths_range()
    with pytest.raises(ValueError, match="A scalar must be finite."):
        wavelengths_range.start = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="start must be greater than 0."):
        wavelengths_range.start = cast(Any, -1.0)
    with pytest.raises(ValueError, match="A scalar must be finite."):
        wavelengths_range.end = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="end must be greater than 0."):
        wavelengths_range.end = cast(Any, -1.0)
    with pytest.raises(TypeError, match="sampling must be an integer."):
        wavelengths_range.sampling = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="sampling must be greater than 0."):
        wavelengths_range.sampling = cast(Any, -1)

    irradiance = cast(
        SensorIrradiance,
        cast(
            object,
            project.create_sensor(name="Validation.Irradiance", feature_type=SensorIrradiance),
        ),
    )
    dimensions = irradiance.set_dimensions()
    with pytest.raises(ValueError, match="A scalar must be finite."):
        dimensions.x_start = cast(Any, float("inf"))
    with pytest.raises(TypeError, match="x_sampling must be an integer."):
        dimensions.x_sampling = cast(Any, True)
    with pytest.raises(ValueError, match="x_sampling must be greater than 0."):
        dimensions.x_sampling = cast(Any, -1)
    with pytest.raises(ValueError, match="A scalar must be finite."):
        dimensions.y_start = cast(Any, float("inf"))
    with pytest.raises(TypeError, match="y_sampling must be an integer."):
        dimensions.y_sampling = cast(Any, True)
    with pytest.raises(ValueError, match="y_sampling must be greater than 0."):
        dimensions.y_sampling = cast(Any, -1)

    wavelengths_range = irradiance.set_type_spectral().set_wavelengths_range()
    with pytest.raises(ValueError, match="A scalar must be finite."):
        wavelengths_range.start = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="start must be greater than 0."):
        wavelengths_range.start = cast(Any, -1.0)
    with pytest.raises(ValueError, match="A scalar must be finite."):
        wavelengths_range.end = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="end must be greater than 0."):
        wavelengths_range.end = cast(Any, -1.0)
    with pytest.raises(TypeError, match="sampling must be an integer."):
        wavelengths_range.sampling = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="sampling must be greater than 0."):
        wavelengths_range.sampling = cast(Any, -1)

    wavelengths_range = irradiance.set_type_colorimetric().set_wavelengths_range()
    with pytest.raises(ValueError, match="A scalar must be finite."):
        wavelengths_range.start = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="start must be greater than 0."):
        wavelengths_range.start = cast(Any, -1.0)
    with pytest.raises(ValueError, match="A scalar must be finite."):
        wavelengths_range.end = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="end must be greater than 0."):
        wavelengths_range.end = cast(Any, -1.0)
    with pytest.raises(TypeError, match="sampling must be an integer."):
        wavelengths_range.sampling = cast(Any, float("nan"))
    with pytest.raises(ValueError, match="sampling must be greater than 0."):
        wavelengths_range.sampling = cast(Any, -1)


@pytest.mark.supported_speos_versions(min=261)
def test_observer_sensor_setters_validate_inputs(speos: Speos) -> None:
    """Observer sensor angular range setters should validate real backend inputs."""
    project = Project(speos=speos)
    observer = cast(
        SensorObserver,
        cast(
            object,
            project.create_sensor(name="Validation.Observer", feature_type=SensorObserver),
        ),
    )
    dimensions = observer.set_angular_range()

    with pytest.raises(ValueError, match="A scalar must be finite."):
        dimensions.x_start = cast(Any, float("inf"))
    with pytest.raises(TypeError, match="x_sampling must be an integer."):
        dimensions.x_sampling = cast(Any, True)
    with pytest.raises(ValueError, match="x_sampling must be greater than 0."):
        dimensions.x_sampling = cast(Any, -1)
    with pytest.raises(ValueError, match="A scalar must be finite."):
        dimensions.y_start = cast(Any, float("inf"))
    with pytest.raises(TypeError, match="y_sampling must be an integer."):
        dimensions.y_sampling = cast(Any, True)
    with pytest.raises(ValueError, match="y_sampling must be greater than 0."):
        dimensions.y_sampling = cast(Any, -1)


@pytest.mark.supported_speos_versions(min=251)
def test_simulation_setters_validate_inputs(speos: Speos) -> None:
    """Simulation helper setters should validate input values on real backend objects."""
    project = Project(speos=speos)
    simulation = cast(
        SimulationDirect,
        cast(
            object,
            project.create_simulation(name="Validation.Direct", feature_type=SimulationDirect),
        ),
    )

    with pytest.raises(TypeError, match="A scalar must be a finite number."):
        simulation.set_weight().minimum_energy_percentage = cast(Any, True)

    with pytest.raises(ValueError, match="minimum_energy_percentage must be between 0 and 1."):
        simulation.set_weight().minimum_energy_percentage = cast(Any, 1.5)


@pytest.mark.supported_speos_versions(min=252)
def test_virtual_bsdf_sampling_setters_validate_inputs(speos: Speos) -> None:
    """Virtual BSDF sampling helpers should validate path and scalar inputs."""
    project = Project(speos=speos)
    simulation = cast(
        SimulationVirtualBSDF,
        cast(
            object,
            project.create_simulation(
                name="Validation.VirtualBSDF",
                feature_type=SimulationVirtualBSDF,
            ),
        ),
    )
    adaptive = simulation.set_mode_all_characteristics().set_non_iridescence().set_anisotropic()

    with pytest.raises(TypeError, match="adaptive_uri must be a string or Path."):
        adaptive.set_adaptive().adaptive_uri = cast(Any, 12)

    with pytest.raises(ValueError, match="Value must be greater than 0."):
        adaptive.set_uniform().theta_sampling = cast(Any, 0)
    with pytest.raises(TypeError, match="Value must be an integer."):
        adaptive.set_uniform().theta_sampling = cast(Any, 89.5)
    with pytest.raises(TypeError, match="Value must be an integer."):
        adaptive.set_uniform().phi_sampling = cast(Any, 89.5)
    with pytest.raises(ValueError, match="Value must be greater than 0."):
        adaptive.set_uniform().phi_sampling = cast(Any, 0)

    sensor_sampling = simulation.set_sensor_sampling_uniform()
    with pytest.raises(ValueError, match="Value must be greater than 0."):
        sensor_sampling.theta_sampling = cast(Any, 0)
    with pytest.raises(TypeError, match="Value must be an integer."):
        sensor_sampling.theta_sampling = cast(Any, "bad")
    with pytest.raises(ValueError, match="Value must be greater than 0."):
        sensor_sampling.phi_sampling = cast(Any, -1)

    with pytest.raises(ValueError, match="An axis system must contain exactly twelve values."):
        simulation.axis_system = [0.0] * 11


def test_opt_prop_setters_validate_inputs(speos: Speos) -> None:
    """Optical property helpers should reject invalid input values on real backend objects."""
    project = Project(speos=speos)
    optical_property = project.create_optical_property(name="Validation.Material")

    sop_library = optical_property.set_surface_library()
    with pytest.raises(TypeError, match="file_uri must be a string or Path."):
        sop_library.file_uri = cast(Any, 42)

    vop_optic = optical_property.set_volume_optic()
    with pytest.raises(TypeError, match="A scalar must be a finite number."):
        vop_optic.index = cast(Any, True)
    with pytest.raises(ValueError, match="index must be greater than 0."):
        vop_optic.index = cast(Any, 0)
    with pytest.raises(ValueError, match="absorption must be greater than or equal to 0."):
        vop_optic.absorption = cast(Any, -0.1)
    with pytest.raises(ValueError, match="constringence must be greater than 0."):
        vop_optic.constringence = cast(Any, 0)

    layer = TextureLayer(optical_property, "Validation.Layer")
    mapping = layer.set_image_texture().set_uv_mapping_planar()
    with pytest.raises(
        ValueError,
        match="An axis system must contain exactly twelve values.",
    ):
        mapping.axis_system = [1.0, 0.0, 0.0]


def test_vector_normalize_rejects_higher_dimensional_inputs() -> None:
    """Vector normalization should reject inputs with more than three dimensions."""
    with pytest.raises(ValueError, match="Input vector must be either 2D or 3D"):
        general_methods.normalize_vector([1.0, 0.0, 0.0, 0.0])


def test_rotation_matrix_contruction() -> None:
    """Test that a valid rotation matrix for right-handed rotation in degrees is created."""
    matrix_rot_60_x = general_methods._rotation_matrix([1.0, 0.0, 0.0], 60.0)
    assert np.allclose(np.linalg.det(matrix_rot_60_x), 1.0)
    assert np.array([[1, 0, 0], [0, 0.5, -0.8660254], [0, 0.8660254, 0.5]]) == pytest.approx(
        matrix_rot_60_x
    )


@pytest.mark.supported_speos_versions(min=252)
def test_vertices_data_reuse(speos: Speos):
    """Test appending MeshData to existing vertices data, as done in examples/core/texture.py."""
    p = Project(speos=speos)
    rp = p.create_root_part()
    bdy0 = rp.create_body(name="Body0")

    face0_0 = create_rect_face(bdy0, "face0_0", [0, 0, 0], 5, 5)
    uv_0 = MeshData(name="uv_0", data=[0.0, 1.0, 0.0, 0.0, 1.0, 1.0, 1.0, 0.0])
    uv_1 = MeshData(name="uv_1", data=[0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0])
    face0_0.vertices_data = [uv_0]
    rp.commit()

    face0_0.vertices_data = face0_0.vertices_data + [uv_1]
    assert face0_0.vertices_data == [uv_0, uv_1]


@pytest.mark.parametrize(
    ("validator", "value", "error", "message"),
    [
        pytest.param(
            _validate_vector3,
            "1,2,3",
            TypeError,
            "A vector must be a list or tuple of three finite numbers.",
            id="wrong-vector-type",
        ),
        pytest.param(
            _validate_vector3,
            [1, "2", 3],
            TypeError,
            "Vector values must be numeric.",
            id="wrong-vector-values",
        ),
        pytest.param(
            _validate_vector3,
            [1, float("nan"), 3],
            ValueError,
            "Vector values must be finite.",
            id="nan-vector",
        ),
        pytest.param(
            _validate_vector3,
            [10**1000, 0, 0],
            ValueError,
            "Vector values must be finite.",
            id="overflow-vector",
        ),
        pytest.param(
            _validate_axis_system12,
            [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, float("nan")],
            ValueError,
            "Axis system values must be finite.",
            id="nan-axis-system",
        ),
        pytest.param(
            _validate_axis_system12,
            [1, 2, 3, 4],
            ValueError,
            "An axis system must contain exactly twelve values.",
            id="short-axis-system",
        ),
        pytest.param(
            _validate_axis_system12,
            "axis",
            TypeError,
            "An axis system must be a list or tuple of twelve finite numbers.",
            id="wrong-axis-system-type",
        ),
        pytest.param(
            _validate_axis_system12,
            [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, "x"],
            TypeError,
            "Axis system values must be numeric.",
            id="wrong-axis-system-values",
        ),
        pytest.param(
            _validate_axis_system12,
            [10**1000, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1],
            ValueError,
            "Axis system values must be finite.",
            id="overflow-axis-system",
        ),
    ],
)
def test_vector_and_axis_validators_reject_invalid_values(
    validator: Callable[..., np.ndarray], value, error, message
):
    """Cover validator branches for malformed types, lengths, and non-finite values."""
    with pytest.raises(error, match=message):
        validator(value)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(None, id="none"),
        pytest.param(True, id="bool"),
        pytest.param("1", id="string"),
        pytest.param(float("inf"), id="infinity"),
        pytest.param(float("nan"), id="nan"),
        pytest.param(10**1000, id="overflow"),
    ],
)
def test_scalar_validator_rejects_non_finite_or_non_numeric_values(value):
    """Reject scalar values that cannot safely represent a finite number."""
    expected_error = TypeError if value is None or isinstance(value, (bool, str)) else ValueError
    match = (
        "A scalar must be a finite number."
        if expected_error is TypeError
        else "A scalar must be finite."
    )
    with pytest.raises(expected_error, match=match):
        _validate_scalar(cast(float, value))


def test_axis_frame_rejects_left_handed_basis():
    """Reject an axis system whose basis has a negative determinant."""
    left_handed = _validate_axis_system12([0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, -1])
    with pytest.raises(
        ValueError,
        match="An axis system must contain an orthonormal, right-handed coordinate frame.",
    ):
        _axis_frame(left_handed)


def test_transform_math_rejects_zero_norm_and_builds_rotation():
    """Exercise normalized vectors and a basic Rodrigues rotation."""
    with pytest.raises(ValueError, match="Cannot normalize a zero vector"):
        normalize_vector(_validate_vector3([0.0, 0.0, 0.0]))
    np.testing.assert_allclose(
        _rotation_matrix(_validate_vector3([0.0, 0.0, 2.0]), 90),
        [[0, -1, 0], [1, 0, 0], [0, 0, 1]],
        atol=1e-12,
    )
