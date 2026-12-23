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

"""Unit test for Source Class."""

import datetime
from pathlib import Path

from ansys.api.speos.source.v1 import source_pb2
import pytest

from ansys.speos.core import GeoRef, Intensity, Project, Speos
from ansys.speos.core.generic.constants import (
    ORIGIN,
)
from ansys.speos.core.generic.parameters import (
    AmbientCieStandardGeneralSkyParameters,
    AmbientCieStandardOvercastSkyParameters,
    AmbientEnvironmentParameters,
    AmbientNaturalLightParameters,
    AmbientUniformParameters,
    AmbientUsStandardParameters,
    CieType,
    ColorSpaceType,
    ConstantExitanceParameters,
    DisplayParameters,
    EmissiveFacesParameters,
    FluxFromFileParameters,
    IntensitAsymmetricGaussianParameters,
    IntensityCosParameters,
    IntensityFluxParameters,
    IntensityLambertianParameters,
    IntensityLibraryParameters,
    IntensityOrientationAxisSystemParameters,
    IntensityOrientationType,
    IntensitySymmetricGaussianParameters,
    LuminaireSourceParameters,
    LuminousFluxParameters,
    ManualSunParameters,
    RadiantFluxParameters,
    RayFileSourceParameters,
    SopLibraryParameters,
    SopMirrorParameters,
    SpectrumBlackBodyParameters,
    SpectrumLibraryParameters,
    SpectrumMonochromaticParameters,
    SpectrumType,
    SurfaceSourceParameters,
    TemperatureFieldParameters,
    ThermicSourceParameters,
    UserDefinedColorSpaceParameters,
    UserDefinedWhitePointParameters,
    VariableExitanceParameters,
    WhitePointType,
)
from ansys.speos.core.kernel.source_template import ProtoSourceTemplate
from ansys.speos.core.simulation import SimulationInverse
from ansys.speos.core.source import (
    BaseSource,
    SourceAmbientCieStandardGeneralSky,
    SourceAmbientCieStandardOvercastSky,
    SourceAmbientEnvironment,
    SourceAmbientNaturalLight,
    SourceAmbientUniform,
    SourceAmbientUsStandard,
    SourceDisplay,
    SourceLuminaire,
    SourceRayFile,
    SourceSurface,
    SourceThermic,
)
from tests.conftest import test_path
from tests.helper import remove_file


def test_flux_value_requires_selected_mode():
    """Accessing an unset source flux should raise an actionable error."""
    flux = BaseSource.Flux(source_pb2.SourceTemplate().luminaire, stable_ctr=True)

    with pytest.raises(ValueError, match="A flux type must be selected"):
        _ = flux.value


@pytest.mark.supported_speos_versions(min=251)
def test_create_luminaire_source(speos: Speos):
    """Test creation of luminaire source."""
    p = Project(speos=speos)

    # Default value
    # source1 = p.create_source(name="Luminaire.1")
    default_parameter = LuminaireSourceParameters()
    source1 = SourceLuminaire(p, "Luminaire.1", default_parameters=default_parameter)
    assert source1._source_template.HasField("luminaire")
    assert (
        source1._source_template.luminaire.intensity_file_uri
        == default_parameter.intensity_file_uri
    )
    assert source1._source_template.luminaire.HasField("flux_from_intensity_file")
    assert source1._spectrum._spectrum._spectrum.HasField("predefined")
    assert source1._spectrum._spectrum._spectrum.predefined.HasField("incandescent")
    assert source1._spectrum._spectrum._spectrum.name == "Luminaire.1.Spectrum"
    assert source1._source_instance.HasField("luminaire_properties")
    assert (
        source1._source_instance.luminaire_properties.axis_system == default_parameter.axis_system
    )
    with pytest.raises(TypeError, match="intensity_file_uri must be a string or Path."):
        source1.intensity_file_uri = 123
    with pytest.raises(
        TypeError,
        match="An axis system must be a list or tuple of twelve finite numbers.",
    ):
        source1.axis_system = "bad-axis"
    with pytest.raises(
        ValueError,
        match="An axis system must contain exactly twelve values.",
    ):
        source1.axis_system = [1, 2, 3]

    # intensity_file_uri
    source1.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    source1.commit()
    assert source1.intensity_file_uri == str(Path(test_path) / "IES_C_DETECTOR.ies")
    assert source1.source_template_link is not None
    assert source1.source_template_link.get().luminaire.intensity_file_uri != ""

    # spectrum
    source1.spectrum.set_halogen()
    source1.commit()
    spectrum = speos.client[source1.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().HasField("predefined")
    assert spectrum.get().predefined.HasField("halogen")

    # flux luminous_flux
    source1.flux.set_luminous()
    source1.flux.value = 650
    # source1.set_flux_luminous().value = 650
    source1.commit()
    assert source1.flux.value == 650
    # assert source1.set_flux_luminous().value == 650
    assert source1.source_template_link.get().luminaire.HasField("luminous_flux")
    assert source1.source_template_link.get().luminaire.luminous_flux.luminous_value == 650

    # flux radiant_flux
    source1.flux.set_radiant()
    source1.flux.value = 1.2
    # source1.set_flux_radiant().value = 1.2
    source1.commit()
    assert source1.flux.value == 1.2
    # assert source1.set_flux_radiant().value == 1.2
    assert source1.source_template_link.get().luminaire.HasField("radiant_flux")
    assert source1.source_template_link.get().luminaire.radiant_flux.radiant_value == 1.2

    # flux_from_intensity_file
    source1.set_flux_from_intensity_file()
    source1.commit()
    assert source1.source_template_link.get().luminaire.HasField("flux_from_intensity_file")

    # Properties : axis_system
    source1.axis_system = [10, 20, 10, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    # source1.set_axis_system(axis_system=[10, 20, 10, 1, 0, 0, 0, 1, 0, 0, 0, 1])
    source1.commit()
    assert source1.axis_system == [10, 20, 10, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert source1._source_instance.HasField("luminaire_properties")
    assert source1._source_instance.luminaire_properties.axis_system == [
        10,
        20,
        10,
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

    assert len(p.scene_link.get().sources) == 1
    assert p.scene_link.get().sources[0].luminaire_properties.axis_system == [
        10,
        20,
        10,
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

    with pytest.raises(RuntimeError, match="Flux class instantiated outside of class scope"):
        SourceLuminaire.Flux(
            flux=source1._source_template.luminaire,
            default_parameters=True,
            stable_ctr=False,
        )

    source1.delete()
    assert len(p.scene_link.get().sources) == 0

    # test parameters
    with pytest.raises(
        TypeError,
        match="Incorrect parameter dataclass provided "
        + f"{str(type(SurfaceSourceParameters()))} instead of LuminaireSourceParameters",
    ):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="Luminaire.2", feature_type=SourceLuminaire, parameters=SurfaceSourceParameters()
        )

    new_default_parameter = LuminaireSourceParameters()
    new_default_parameter.flux_type = RadiantFluxParameters()
    new_default_parameter.spectrum_type = SpectrumType.high_pressure_sodium
    new_default_parameter.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    source2 = p.create_source(
        name="Luminaire.2", feature_type=SourceLuminaire, parameters=new_default_parameter
    )
    source2.commit()
    assert source2._source_template.luminaire.HasField("radiant_flux")
    spectrum = speos.client[source2.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().predefined.HasField("highpressuresodium")
    source2.delete()

    new_default_parameter.spectrum_type = SpectrumType.daylight_fluorescent
    source3 = p.create_source(
        name="Luminaire.3", feature_type=SourceLuminaire, parameters=new_default_parameter
    )
    source3.commit()
    spectrum = speos.client[source3.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().predefined.HasField("daylightfluorescent")
    source3.delete()

    new_default_parameter.spectrum_type = SpectrumType.white_led
    source4 = p.create_source(
        name="Luminaire.4", feature_type=SourceLuminaire, parameters=new_default_parameter
    )
    source4.commit()
    spectrum = speos.client[source4.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().predefined.HasField("whiteLED")
    source4.delete()

    new_default_parameter.spectrum_type = SpectrumType.halogen
    source5 = p.create_source(
        name="Luminaire.5", feature_type=SourceLuminaire, parameters=new_default_parameter
    )
    source5.commit()
    spectrum = speos.client[source5.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().predefined.HasField("halogen")
    source5.delete()

    new_default_parameter.spectrum_type = SpectrumType.metal_halide
    source6 = p.create_source(
        name="Luminaire.6", feature_type=SourceLuminaire, parameters=new_default_parameter
    )
    source6.commit()
    spectrum = speos.client[source6.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().predefined.HasField("metalhalide")
    source6.delete()

    new_default_parameter.spectrum_type = SpectrumType.high_pressure_sodium
    source7 = p.create_source(
        name="Luminaire.7", feature_type=SourceLuminaire, parameters=new_default_parameter
    )
    source7.commit()
    spectrum = speos.client[source7.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().predefined.HasField("highpressuresodium")
    source7.delete()

    new_default_parameter.spectrum_type = SpectrumBlackBodyParameters()
    source8 = p.create_source(
        name="Luminaire.8", feature_type=SourceLuminaire, parameters=new_default_parameter
    )
    source8.commit()
    spectrum = speos.client[source8.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().HasField("blackbody")
    source8.delete()

    new_default_parameter.spectrum_type = SpectrumLibraryParameters()
    new_default_parameter.spectrum_type.file_uri = Path(test_path) / "R04.spectrum"
    source9 = p.create_source(
        name="Luminaire.9", feature_type=SourceLuminaire, parameters=new_default_parameter
    )
    source9.commit()
    spectrum = speos.client[source9.source_template_link.get().luminaire.spectrum_guid]
    assert spectrum.get().HasField("library")
    assert source9.spectrum.set_library().file_uri == str(
        new_default_parameter.spectrum_type.file_uri
    )
    source9.delete()

    # test loading
    p = Project(speos=speos, path=Path(test_path) / "Source.speos" / "SourceLuminaireTests.speos")
    source8 = p.find(name="Luminaire.1", name_regex=True, feature_type=SourceLuminaire)[0]
    if source8._source_template.luminaire.HasField("luminous_flux"):
        # version >= 252
        assert source8._source_template.luminaire.luminous_flux.luminous_value == 3966.7947473514782
    else:
        # version 251
        assert source8._source_template.luminaire.HasField("flux_from_intensity_file")
    source9 = p.find(name="Luminaire.2", name_regex=True, feature_type=SourceLuminaire)[0]
    if source9._source_template.luminaire.HasField("luminous_flux"):
        # version >= 252
        assert source9._source_template.luminaire.luminous_flux.luminous_value == 155.2835593364933
    else:
        # version 251
        assert source8._source_template.luminaire.HasField("flux_from_intensity_file")


@pytest.mark.supported_speos_versions(min=252)
def test_create_rayfile_source_validates_inputs(speos: Speos):
    """Validate rayfile source URI and axis setters."""
    p = Project(speos=speos)
    source = SourceRayFile(p, "Ray.1")

    with pytest.raises(TypeError, match="ray_file_uri must be a string or Path."):
        source.ray_file_uri = 123
    with pytest.raises(
        TypeError,
        match="An axis system must be a list or tuple of twelve finite numbers.",
    ):
        source.axis_system = None
    with pytest.raises(
        ValueError,
        match="An axis system must contain exactly twelve values.",
    ):
        source.axis_system = [0, 0, 0]


@pytest.mark.supported_speos_versions(min=251)
def test_create_surface_source(speos: Speos):
    """Test creation of surface source."""
    p = Project(speos=speos)

    root_part = p.create_root_part()
    body_b = root_part.create_body(name="BodyB")
    face_1 = body_b.create_face(name="FaceB1")
    face_1.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_1.commit()
    face_2 = body_b.create_face(name="FaceB2")
    face_2.vertices = [1, 0, 0, 2, 0, 0, 1, 1, 0]
    face_2.facets = [0, 1, 2]
    face_2.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_2.commit()
    root_part.commit()

    # Default value
    source1 = p.create_source(
        name="Surface.1", feature_type=SourceSurface, parameters=SurfaceSourceParameters()
    )
    source1.set_exitance_constant().geometries = [(GeoRef.from_native_link("BodyB"), False)]
    source1.commit()
    assert source1.source_template_link is not None
    assert source1.source_template_link.get().HasField("surface")
    assert source1.source_template_link.get().surface.HasField("exitance_constant")
    assert source1.source_template_link.get().surface.HasField("luminous_flux")
    assert (
        source1.source_template_link.get().surface.luminous_flux.luminous_value
        == SurfaceSourceParameters().flux_type.value
    )
    assert source1.source_template_link.get().surface.HasField("spectrum_guid")
    spectrum = speos.client[source1.source_template_link.get().surface.spectrum_guid]
    assert spectrum.get().name == "Surface.1.Spectrum"
    assert spectrum.get().HasField("monochromatic")
    assert source1.source_template_link.get().surface.intensity_guid != ""
    intensity = speos.client[source1.source_template_link.get().surface.intensity_guid]
    assert intensity.get().HasField("cos")

    # set intensity as library to be able to use flux_from_intensity_file
    source1.intensity.set_library().intensity_file_uri = str(Path(test_path) / "IES_C_DETECTOR.ies")
    source1.set_flux_from_intensity_file()
    source1.commit()
    assert source1.source_template_link.get().surface.HasField("flux_from_intensity_file")
    intensity = speos.client[source1.source_template_link.get().surface.intensity_guid]
    assert intensity.get().HasField("library")
    assert source1._source_instance.HasField("surface_properties")
    surface_properties = source1._source_instance.surface_properties
    assert surface_properties.HasField("intensity_properties")
    assert surface_properties.intensity_properties.HasField("library_properties")
    assert surface_properties.intensity_properties.library_properties.HasField("axis_system")

    # luminous_flux
    source1.flux.set_luminous()
    source1.flux.value = 630
    # source1.set_flux_luminous().value = 630
    source1.commit()
    assert source1.flux.value == 630
    assert source1.source_template_link.get().surface.HasField("luminous_flux")
    assert source1.source_template_link.get().surface.luminous_flux.luminous_value == 630

    # radiant_flux
    source1.flux.set_radiant()
    source1.flux.value = 1.1
    # source1.set_flux_radiant().value = 1.1
    source1.commit()
    assert source1.flux.value == 1.1
    assert source1.source_template_link.get().surface.HasField("radiant_flux")
    assert source1.source_template_link.get().surface.radiant_flux.radiant_value == 1.1

    # luminous_intensity_flux
    source1.flux.set_luminous_intensity()
    source1.flux.value = 5.5
    # source1.set_flux_luminous_intensity().value = 5.5
    source1.commit()
    assert source1.flux.value == 5.5
    # assert source1.set_flux_luminous_intensity().value == 5.5
    assert source1.source_template_link.get().surface.HasField("luminous_intensity_flux")
    assert (
        source1.source_template_link.get().surface.luminous_intensity_flux.luminous_intensity_value
        == 5.5
    )

    # exitance_variable + spectrum_from_xmp_file
    source1.set_exitance_variable().xmp_file_uri = (
        Path(test_path) / "PROJECT.Direct-no-Ray.Irradiance Ray Spectral.xmp"
    )
    source1.set_spectrum_from_xmp_file()
    source1.commit()
    assert source1.set_exitance_variable().xmp_file_uri == str(
        Path(test_path) / "PROJECT.Direct-no-Ray.Irradiance Ray Spectral.xmp"
    )
    assert source1.source_template_link.get().surface.HasField("exitance_variable")
    assert source1.source_template_link.get().surface.exitance_variable.exitance_xmp_file_uri != ""
    assert source1.source_template_link.get().surface.HasField("spectrum_from_xmp_file")
    surface_properties = source1._source_instance.surface_properties
    assert surface_properties.HasField("exitance_variable_properties")
    assert surface_properties.exitance_variable_properties.axis_plane == ORIGIN[:9]

    # Properties
    # exitance_variable axis_plane
    source1.set_exitance_variable().axis_plane = [10, 10, 15, 1, 0, 0, 0, 1, 0]
    source1.commit()
    assert source1.set_exitance_variable().axis_plane == [10, 10, 15, 1, 0, 0, 0, 1, 0]
    assert surface_properties.HasField("exitance_variable_properties")
    assert surface_properties.exitance_variable_properties.axis_plane == [
        10,
        10,
        15,
        1,
        0,
        0,
        0,
        1,
        0,
    ]

    # exitance_constant geometries
    source1.set_exitance_constant().geometries = [
        (GeoRef.from_native_link("BodyB/FaceB1"), False),
        (GeoRef.from_native_link("BodyB/FaceB2"), True),
    ]
    source1.spectrum.set_blackbody()
    source1.commit()
    assert len(source1.set_exitance_constant().geometries) == 2
    assert surface_properties.HasField("exitance_constant_properties")
    assert len(surface_properties.exitance_constant_properties.geo_paths) == 2
    assert surface_properties.exitance_constant_properties.geo_paths[0].geo_path == "BodyB/FaceB1"
    assert surface_properties.exitance_constant_properties.geo_paths[0].reverse_normal is False
    assert surface_properties.exitance_constant_properties.geo_paths[1].geo_path == "BodyB/FaceB2"
    assert surface_properties.exitance_constant_properties.geo_paths[1].reverse_normal is True

    source1.set_exitance_constant().geometries = []  # clear geometries
    assert surface_properties.HasField("exitance_constant_properties")
    assert len(surface_properties.exitance_constant_properties.geo_paths) == 0

    with pytest.raises(RuntimeError, match="Flux class instantiated outside of class scope"):
        SourceSurface.Flux(
            flux=source1._source_template.surface,
            default_parameters=True,
            stable_ctr=False,
        )

    with pytest.raises(
        RuntimeError, match="ExitanceConstant class instantiated outside of class scope"
    ):
        SourceSurface.ExitanceConstant(
            exitance_constant=source1._source_template.surface.exitance_constant,
            exitance_constant_props=source1._source_instance.surface_properties.exitance_constant_properties,
            default_parameters=True,
            stable_ctr=False,
        )

    with pytest.raises(
        RuntimeError, match="ExitanceVariable class instantiated outside of class scope"
    ):
        SourceSurface.ExitanceVariable(
            exitance_variable=source1._source_template.surface.exitance_variable,
            exitance_variable_props=source1._source_instance.surface_properties.exitance_variable_properties,
            default_parameters=True,
            stable_ctr=False,
        )

    source1.delete()

    # test parameters
    with pytest.raises(
        TypeError,
        match="Incorrect parameter dataclass provided "
        + f"{str(type(RayFileSourceParameters()))} instead of SurfaceSourceParameters",
    ):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="Luminaire.2", feature_type=SourceSurface, parameters=RayFileSourceParameters()
        )

    new_default_parameter = SurfaceSourceParameters()
    new_default_parameter.flux_type = RadiantFluxParameters()
    new_default_parameter.spectrum_type = None
    new_default_parameter.intensity_type = IntensityCosParameters()
    new_default_parameter.exitance_type = VariableExitanceParameters()
    new_default_parameter.exitance_type.xmp_file_uri = (
        Path(test_path) / "PROJECT.Direct-no-Ray.Irradiance Ray Spectral.xmp"
    )
    source2 = p.create_source(
        name="Surface.2", feature_type=SourceSurface, parameters=new_default_parameter
    )
    source2.set_spectrum_from_xmp_file()
    source2.commit()
    assert source2.source_template_link.get().surface.HasField("radiant_flux")
    assert source2.source_template_link.get().surface.HasField("exitance_variable")
    assert source2.intensity.set_cos().n == new_default_parameter.intensity_type.n
    assert (
        source2.intensity.set_cos().total_angle == new_default_parameter.intensity_type.total_angle
    )
    source2.delete()

    new_default_parameter.flux_type = IntensityFluxParameters()
    new_default_parameter.spectrum_type = None
    new_default_parameter.intensity_type = IntensitySymmetricGaussianParameters()
    new_default_parameter.exitance_type = VariableExitanceParameters()
    new_default_parameter.exitance_type.xmp_file_uri = (
        Path(test_path) / "PROJECT.Direct-no-Ray.Irradiance Ray Spectral.xmp"
    )
    source3 = p.create_source(
        name="Surface.3", feature_type=SourceSurface, parameters=new_default_parameter
    )
    source3.set_spectrum_from_xmp_file()
    source3.commit()
    assert source3.source_template_link.get().surface.HasField("luminous_intensity_flux")
    assert source3.source_template_link.get().surface.HasField("exitance_variable")
    assert (
        source3.intensity.set_gaussian().fwhm_angle_x == new_default_parameter.intensity_type.fwhm
    )
    assert (
        source3.intensity.set_gaussian().fwhm_angle_y == new_default_parameter.intensity_type.fwhm
    )
    assert (
        source3.intensity.set_gaussian().total_angle
        == new_default_parameter.intensity_type.total_angle
    )
    source3.delete()

    new_default_parameter = SurfaceSourceParameters()
    new_default_parameter.flux_type = FluxFromFileParameters()
    new_default_parameter.spectrum_type = SpectrumLibraryParameters()
    new_default_parameter.spectrum_type.file_uri = Path(test_path) / "R04.spectrum"
    new_default_parameter.intensity_type = IntensityLibraryParameters()
    new_default_parameter.intensity_type.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    new_default_parameter.intensity_type.orientation_type = IntensityOrientationType.normal_to_uv
    new_default_parameter.exitance_type = ConstantExitanceParameters()
    new_default_parameter.exitance_type.emissive_faces = [
        (GeoRef.from_native_link("BodyB/FaceB1"), False),
        (GeoRef.from_native_link("BodyB/FaceB2"), True),
    ]
    source4 = p.create_source(
        name="Surface.4", feature_type=SourceSurface, parameters=new_default_parameter
    )
    source4.commit()
    assert source4.source_template_link.get().surface.HasField("flux_from_intensity_file")
    assert source4.source_template_link.get().surface.HasField("exitance_constant")
    assert source4.intensity.set_library().intensity_file_uri == str(
        new_default_parameter.intensity_type.intensity_file_uri
    )
    tmp_intensity_properties = source4._source_instance.surface_properties.intensity_properties
    assert tmp_intensity_properties.library_properties.HasField("normal_to_uv_map")
    source4.delete()

    new_default_parameter.intensity_type.orientation_type = (
        IntensityOrientationType.normal_to_surface
    )
    new_default_parameter.intensity_type.exit_geometries = [body_b]
    source5 = p.create_source(
        name="Surface.5", feature_type=SourceSurface, parameters=new_default_parameter
    )
    source5.commit()
    tmp_intensity_properties = source5._source_instance.surface_properties.intensity_properties
    assert tmp_intensity_properties.library_properties.HasField("normal_to_surface")
    assert len(tmp_intensity_properties.library_properties.exit_geometries.geo_paths) != 0
    assert len(source5.intensity.set_library().exit_geometries) == 1
    source5.delete()

    new_default_parameter.intensity_type.orientation_type = (
        IntensityOrientationAxisSystemParameters()
    )
    source7 = p.create_source(
        name="Surface.7", feature_type=SourceSurface, parameters=new_default_parameter
    )
    source7.commit()
    assert (
        source7.intensity.set_library().orientation_axis_system
        == new_default_parameter.intensity_type.orientation_type.axis_system
    )

    new_default_parameter = SurfaceSourceParameters()
    new_default_parameter.flux_type = LuminousFluxParameters()
    new_default_parameter.spectrum_type = SpectrumBlackBodyParameters()
    new_default_parameter.intensity_type = IntensitAsymmetricGaussianParameters()
    new_default_parameter.exitance_type = ConstantExitanceParameters()
    new_default_parameter.exitance_type.emissive_faces = [
        (GeoRef.from_native_link("BodyB/FaceB1"), False),
        (GeoRef.from_native_link("BodyB/FaceB2"), True),
    ]
    source6 = p.create_source(
        name="Surface.6", feature_type=SourceSurface, parameters=new_default_parameter
    )
    source6.commit()
    assert source6.source_template_link.get().surface.HasField("luminous_flux")
    assert source6.source_template_link.get().surface.HasField("exitance_constant")
    assert (
        source6.intensity.set_gaussian().fwhm_angle_x == new_default_parameter.intensity_type.fwhm_x
    )
    assert (
        source6.intensity.set_gaussian().fwhm_angle_y == new_default_parameter.intensity_type.fwhm_y
    )
    assert (
        source6.intensity.set_gaussian().total_angle
        == new_default_parameter.intensity_type.total_angle
    )
    assert (
        source6.intensity.set_gaussian().axis_system
        == new_default_parameter.intensity_type.axis_system
    )
    source6.delete()

    # test loading
    p = Project(speos, path=Path(test_path) / "Source.speos" / "SourceSurfaceTests.speos")
    source7 = p.find(name="Surface.1", name_regex=True, feature_type=SourceSurface)[0]
    assert source7.flux.value == 1
    assert source7.intensity.set_cos().n == 1
    assert source7.intensity.set_cos().total_angle == 180
    assert source7.spectrum.set_monochromatic().wavelength == 555

    source8 = p.find(name="Surface.2", name_regex=True, feature_type=SourceSurface)[0]
    assert source8.flux.value == 41.275308514008174
    assert source8.intensity.set_cos().n == 3
    assert source8.intensity.set_cos().total_angle == 180
    assert source8.spectrum.set_blackbody().temperature == 2856

    source9 = p.find(name="Surface.3", name_regex=True, feature_type=SourceSurface)[0]
    assert source9.flux.value == 25.545490870386296
    assert source9.intensity.set_library().intensity_file_uri != ""
    assert source9.intensity.set_library().orientation_axis_system == ORIGIN

    source10 = p.find(name="Surface.4", name_regex=True, feature_type=SourceSurface)[0]
    assert source10.flux.value == 5.970438466500728
    assert source10.set_exitance_variable().xmp_file_uri != ""
    assert source10.set_exitance_variable().axis_plane == ORIGIN[:9]
    assert source10.intensity.set_library().intensity_file_uri != ""


@pytest.mark.supported_speos_versions(min=251)
def test_create_rayfile_source(speos: Speos):
    """Test creation of ray file."""
    p = Project(speos=speos)

    root_part = p.create_root_part()
    body_b = root_part.create_body(name="BodyB")
    face_1 = body_b.create_face(name="FaceB1")
    face_1.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_1.commit()
    face_2 = body_b.create_face(name="FaceB2")
    face_2.vertices = [1, 0, 0, 2, 0, 0, 1, 1, 0]
    face_2.facets = [0, 1, 2]
    face_2.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_2.commit()
    body_c = root_part.create_body(name="BodyC")
    face_3 = body_c.create_face(name="FaceC1")
    face_3.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face_3.facets = [0, 1, 2]
    face_3.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_3.commit()
    root_part.commit()

    # Default value : not committed because not valid by default due to ray_file_uri needed
    default_parameter = RayFileSourceParameters()
    source1 = SourceRayFile(
        p,
        name="Ray-file.1",
        default_parameters=default_parameter,
    )
    assert source1._source_instance.HasField("rayfile_properties")
    assert source1._source_instance.rayfile_properties.axis_system == default_parameter.axis_system
    assert source1._source_template.HasField("rayfile")
    assert source1._source_template.rayfile.HasField("flux_from_ray_file")
    assert source1._source_template.rayfile.HasField("spectrum_from_ray_file")
    assert source1._source_template.rayfile.ray_file_uri == default_parameter.ray_file_uri

    # ray_file_uri
    source1.ray_file_uri = Path(test_path) / "Rays.ray"
    source1.commit()
    assert source1.ray_file_uri == str(Path(test_path) / "Rays.ray")
    assert source1.source_template_link is not None
    assert source1.source_template_link.get().HasField("rayfile")
    assert source1.source_template_link.get().rayfile.ray_file_uri != ""
    assert source1.source_template_link.get().rayfile.HasField("flux_from_ray_file")
    assert source1.source_template_link.get().rayfile.HasField("spectrum_from_ray_file")

    # luminous_flux
    source1.flux.set_luminous()
    source1.flux.value = 641
    # source1.set_flux_luminous().value = 641
    source1.commit()
    assert source1.flux.value == 641
    # assert source1.set_flux_luminous().value == 641
    assert source1.source_template_link.get().rayfile.HasField("luminous_flux")
    assert source1.source_template_link.get().rayfile.luminous_flux.luminous_value == 641

    # radiant_flux
    source1.flux.set_radiant()
    source1.flux.value = 1.3
    # source1.set_flux_radiant().value = 1.3
    source1.commit()
    assert source1.flux.value == 1.3
    # assert source1.set_flux_radiant().value == 1.3
    assert source1.source_template_link.get().rayfile.HasField("radiant_flux")
    assert source1.source_template_link.get().rayfile.radiant_flux.radiant_value == 1.3

    # flux_from_ray_file
    source1.set_flux_from_ray_file()
    source1.commit()
    assert source1.source_template_link.get().rayfile.HasField("flux_from_ray_file")

    # spectrum (need to change ray file so that it does not contain spectral data)
    source1.ray_file_uri = Path(test_path) / "RaysWithoutSpectralData.RAY"
    # source1.set_ray_file_uri(uri=str(Path(test_path) / "RaysWithoutSpectralData.RAY"))
    source1.spectrum.set_blackbody()
    source1.commit()
    assert source1.source_template_link.get().rayfile.spectrum_guid != ""
    spectrum = speos.client[source1.source_template_link.get().rayfile.spectrum_guid]
    assert spectrum.get().name == "Ray-file.1.Spectrum"
    assert spectrum.get().HasField("blackbody")

    # properties
    # axis_system
    source1.axis_system = [50, 40, 50, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    source1.commit()
    assert source1.axis_system == [50, 40, 50, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert source1._source_instance.HasField("rayfile_properties")
    assert source1._source_instance.rayfile_properties.axis_system == [
        50,
        40,
        50,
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

    # exit_geometries
    source1.set_exit_geometries().geometries = [
        GeoRef.from_native_link("BodyB"),
        body_c,
    ]
    source1.commit()
    assert len(source1.set_exit_geometries().geometries) == 2
    assert source1._source_instance.rayfile_properties.HasField("exit_geometries")
    assert len(source1._source_instance.rayfile_properties.exit_geometries.geo_paths) == 2
    assert source1._source_instance.rayfile_properties.exit_geometries.geo_paths == [
        "BodyB",
        "BodyC",
    ]

    source1.set_exit_geometries().geometries = []  # use default [] to reset exit geometries
    source1.commit()
    assert source1._source_instance.rayfile_properties.HasField("exit_geometries") is False

    with pytest.raises(
        RuntimeError, match="ExitGeometries class instantiated outside of class scope"
    ):
        SourceRayFile.ExitGeometries(
            rayfile_props=source1._source_instance.rayfile_properties,
            default_parameters=True,
            stable_ctr=False,
        )

    source1.delete()

    # test parameters
    with pytest.raises(
        TypeError,
        match="Incorrect parameter dataclass provided "
        + f"{str(type(LuminaireSourceParameters()))} instead of RayFileSourceParameters",
    ):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="Luminaire.2", feature_type=SourceRayFile, parameters=LuminaireSourceParameters()
        )

    new_default_parameter = RayFileSourceParameters()
    new_default_parameter.flux_type = RadiantFluxParameters()
    new_default_parameter.spectrum_type = SpectrumBlackBodyParameters()
    new_default_parameter.ray_file_uri = Path(test_path) / "RaysWithoutSpectralData.RAY"
    source2 = p.create_source(
        name="Ray-file.2", feature_type=SourceRayFile, parameters=new_default_parameter
    )
    source2.commit()
    assert source2._source_template.rayfile.HasField("radiant_flux")
    spectrum = speos.client[source2.source_template_link.get().rayfile.spectrum_guid]
    assert spectrum.get().HasField("blackbody")
    source2.delete()

    new_default_parameter.spectrum_type = SpectrumLibraryParameters()
    new_default_parameter.spectrum_type.file_uri = Path(test_path) / "R04.spectrum"
    new_default_parameter.ray_file_uri = Path(test_path) / "RaysWithoutSpectralData.RAY"
    source3 = p.create_source(
        name="Ray-file.3", feature_type=SourceRayFile, parameters=new_default_parameter
    )
    source3.commit()
    spectrum = speos.client[source3.source_template_link.get().rayfile.spectrum_guid]
    assert spectrum.get().HasField("library")
    source3.delete()

    new_default_parameter.spectrum_type = SpectrumMonochromaticParameters()
    new_default_parameter.ray_file_uri = Path(test_path) / "RaysWithoutSpectralData.RAY"
    source4 = p.create_source(
        name="Ray-file.4", feature_type=SourceRayFile, parameters=new_default_parameter
    )
    source4.commit()
    spectrum = speos.client[source4.source_template_link.get().rayfile.spectrum_guid]
    assert spectrum.get().HasField("monochromatic")
    source4.delete()

    # test loading
    p = Project(speos=speos, path=Path(test_path) / "Source.speos" / "SourceRayFileTests.speos")
    source5 = p.find(name="Ray-file.1", name_regex=True, feature_type=SourceRayFile)[0]
    assert source5._source_template.rayfile.HasField("spectrum_from_ray_file")
    assert source5._source_template.rayfile.HasField("flux_from_ray_file")

    source6 = p.find(name="Ray-file.2", name_regex=True, feature_type=SourceRayFile)[0]
    assert source6._source_template.rayfile.HasField("spectrum_from_ray_file")
    assert source6._source_template.rayfile.HasField("radiant_flux")
    assert source6._source_template.rayfile.radiant_flux.radiant_value == 1
    assert source6.flux.value == 1

    source7 = p.find(name="Ray-file.3", name_regex=True, feature_type=SourceRayFile)[0]
    spectrum_info = speos.client[source7.source_template_link.get().rayfile.spectrum_guid]
    assert source7._source_template.rayfile.HasField("flux_from_ray_file")
    assert spectrum_info.get().HasField("library")


@pytest.mark.supported_speos_versions(min=252)
def test_create_natural_light_source(speos: Speos):
    """Test creation of ambient natural light source."""
    from zoneinfo import ZoneInfo

    p = Project(speos=speos)
    cet = ZoneInfo("CET")
    before = datetime.datetime.now(cet)
    source1 = SourceAmbientNaturalLight(
        p,
        name="NaturalLight.1",
        default_parameters=AmbientNaturalLightParameters(),
    )
    after = datetime.datetime.now(cet)
    tmp_natural_light_property = (
        source1._source_instance.ambient_properties.natural_light_properties
    )

    assert source1._source_instance.HasField("ambient_properties")
    assert source1._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]
    assert source1._source_instance.ambient_properties.HasField("natural_light_properties")
    assert tmp_natural_light_property.north_direction == [
        0,
        1,
        0,
    ]
    assert tmp_natural_light_property.HasField("sun_axis_system")
    assert tmp_natural_light_property.sun_axis_system.HasField("automatic_sun")
    # NOTE: Reconstruct the server datetime in CET and verify it falls within the [before, after]
    # window. This avoids flaky failures when the test runs near a minute/hour boundary.
    # This happened in the nightly run which starts at 03:00 UTC.
    auto_sun = tmp_natural_light_property.sun_axis_system.automatic_sun
    server_dt = datetime.datetime(
        year=auto_sun.year,
        month=auto_sun.month,
        day=auto_sun.day,
        hour=auto_sun.hour,
        minute=auto_sun.minute,
        tzinfo=cet,
    )
    assert (
        before - datetime.timedelta(seconds=60)
        <= server_dt
        <= after + datetime.timedelta(seconds=60)
    )
    assert auto_sun.time_zone_uri == "CET"

    assert source1._source_template.HasField("ambient")
    assert source1._source_template.ambient.HasField("natural_light")
    assert source1._source_template.ambient.natural_light.turbidity == 3
    assert source1._source_template.ambient.natural_light.with_sky is True

    # Check property method
    assert source1.zenith_direction == [0, 0, 1]
    assert source1.reverse_zenith_direction is False
    assert source1.north_direction == [0, 1, 0]
    assert source1.reverse_north_direction is False

    source1.zenith_direction = [0, 0, 1]
    source1.reverse_zenith_direction = True
    source1.north_direction = [1, 0, 0]
    source1.reverse_north_direction = True
    source1.turbidity = 4
    source1.with_sky = False
    source1.commit()
    assert source1._source_template.ambient.natural_light.turbidity == 4
    assert source1._source_template.ambient.natural_light.with_sky is False
    assert source1._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]
    assert source1._source_instance.ambient_properties.natural_light_properties.north_direction == [
        1,
        0,
        0,
    ]
    assert (
        source1._source_instance.ambient_properties.natural_light_properties.reverse_north is True
    )
    assert source1._source_instance.ambient_properties.reverse_zenith is True

    source1.set_sun_manual().direction = [0, 0, 1]
    source1.commit()

    # check the backend
    tmp_natural_light_property = (
        source1._source_instance.ambient_properties.natural_light_properties
    )
    assert tmp_natural_light_property.sun_axis_system.HasField("manual_sun")
    assert tmp_natural_light_property.sun_axis_system.manual_sun.sun_direction == [0, 0, 1]
    assert tmp_natural_light_property.sun_axis_system.manual_sun.reverse_sun is False

    # check the property method
    assert source1.turbidity == 4
    assert source1.with_sky is False
    assert source1.set_sun_manual().direction == [0, 0, 1]
    assert source1.set_sun_manual().reverse_sun is False

    source1.set_sun_automatic().year = 2026
    source1.set_sun_automatic().month = 12
    source1.set_sun_automatic().day = 31
    source1.set_sun_automatic().hour = 12
    source1.set_sun_automatic().minute = 23
    source1.set_sun_automatic().longitude = 10
    source1.set_sun_automatic().latitude = 45
    source1.set_sun_automatic().time_zone = "CST"
    source1.commit()

    # check the backend
    tmp_natural_light_property = (
        source1._source_instance.ambient_properties.natural_light_properties
    )
    assert tmp_natural_light_property.sun_axis_system.HasField("automatic_sun")
    assert tmp_natural_light_property.sun_axis_system.automatic_sun.year == 2026
    assert tmp_natural_light_property.sun_axis_system.automatic_sun.month == 12
    assert tmp_natural_light_property.sun_axis_system.automatic_sun.day == 31
    assert tmp_natural_light_property.sun_axis_system.automatic_sun.hour == 12
    assert tmp_natural_light_property.sun_axis_system.automatic_sun.minute == 23
    assert tmp_natural_light_property.sun_axis_system.automatic_sun.longitude == 10
    assert tmp_natural_light_property.sun_axis_system.automatic_sun.latitude == 45
    assert tmp_natural_light_property.sun_axis_system.automatic_sun.time_zone_uri == "CST"

    # check property methods
    assert source1.set_sun_automatic().year == 2026
    assert source1.set_sun_automatic().month == 12
    assert source1.set_sun_automatic().day == 31
    assert source1.set_sun_automatic().hour == 12
    assert source1.set_sun_automatic().minute == 23
    assert source1.set_sun_automatic().longitude == 10
    assert source1.set_sun_automatic().latitude == 45
    assert source1.set_sun_automatic().time_zone == "CST"

    source1.delete()

    before2 = datetime.datetime.now(cet)
    source2 = p.create_source(name="NaturalLight.2", feature_type=SourceAmbientNaturalLight)
    after2 = datetime.datetime.now(cet)
    assert source2._source_instance.HasField("ambient_properties")
    assert source2._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]
    assert source2._source_instance.ambient_properties.HasField("natural_light_properties")
    tmp_natural_light_property = (
        source2._source_instance.ambient_properties.natural_light_properties
    )
    assert tmp_natural_light_property.north_direction == [
        0,
        1,
        0,
    ]
    assert tmp_natural_light_property.HasField("sun_axis_system")
    assert tmp_natural_light_property.sun_axis_system.HasField("automatic_sun")
    # NOTE: Reconstruct the server datetime in CET and verify it falls within the [before, after]
    # window. This avoids flaky failures when the test runs near a minute/hour boundary.
    # This happened in the nightly run which starts at 03:00 UTC.
    auto_sun2 = tmp_natural_light_property.sun_axis_system.automatic_sun
    server_dt2 = datetime.datetime(
        year=auto_sun2.year,
        month=auto_sun2.month,
        day=auto_sun2.day,
        hour=auto_sun2.hour,
        minute=auto_sun2.minute,
        tzinfo=cet,
    )
    assert (
        before2 - datetime.timedelta(seconds=60)
        <= server_dt2
        <= after2 + datetime.timedelta(seconds=60)
    )
    assert auto_sun2.time_zone_uri == "CET"

    assert source2._source_template.HasField("ambient")
    assert source2._source_template.ambient.HasField("natural_light")
    assert source2._source_template.ambient.natural_light.turbidity == 3
    assert source2._source_template.ambient.natural_light.with_sky is True

    source2.delete()

    # test parameters
    with pytest.raises(
        TypeError,
        match="Incorrect parameter dataclass provided "
        + f"{str(type(LuminaireSourceParameters()))} instead of AmbientNaturalLightParameters",
    ):
        p.create_source(
            name="Luminaire.2",
            feature_type=SourceAmbientNaturalLight,
            parameters=LuminaireSourceParameters(),
        )

    new_default_parameters = AmbientNaturalLightParameters()
    new_default_parameters.sun_type = ManualSunParameters()
    source3 = p.create_source(
        name="NaturalLight.3",
        feature_type=SourceAmbientNaturalLight,
        parameters=new_default_parameters,
    )
    tmp_natural_light_property = (
        source3._source_instance.ambient_properties.natural_light_properties
    )
    assert tmp_natural_light_property.north_direction == [
        0,
        1,
        0,
    ]
    assert tmp_natural_light_property.sun_axis_system.HasField("manual_sun")
    assert source3.set_sun_manual().direction == new_default_parameters.sun_type.direction
    source3.delete()

    # test loading
    p = Project(speos, path=Path(test_path) / "Source.speos" / "SourceNaturalLightTests.speos")
    source4 = p.find(
        name="Natural Light.1", name_regex=True, feature_type=SourceAmbientNaturalLight
    )[0]
    assert source4.turbidity == 3
    assert source4.with_sky is True
    assert source4.north_direction == [0, 1, 0]
    assert source4.zenith_direction == [0, 0, 1]
    assert source4.set_sun_automatic().year == 2026
    assert source4.set_sun_automatic().month == 2
    assert source4.set_sun_automatic().day == 13
    assert source4.set_sun_automatic().hour == 19

    source5 = p.find(
        name="Natural Light.2", name_regex=True, feature_type=SourceAmbientNaturalLight
    )[0]
    assert source5.turbidity == 3
    assert source5.with_sky is False
    assert source5.north_direction == [1, 0, 0]
    assert source5.set_sun_manual().direction == [0.7071067811865476, 0.0, 0.7071067811865475]


@pytest.mark.supported_speos_versions(min=252)
def test_create_cie_standard_general_sky_source(speos: Speos):
    """Test creation of ambient CIE general standard sky source."""
    from zoneinfo import ZoneInfo

    p = Project(speos=speos)
    cet = ZoneInfo("CET")
    proto_enum = source_pb2.SourceTemplate.Ambient.CieGeneral.CieType
    before = datetime.datetime.now(cet)
    source1 = SourceAmbientCieStandardGeneralSky(
        p,
        name="CieGeneral.1",
        default_parameters=AmbientCieStandardGeneralSkyParameters(),
    )
    after = datetime.datetime.now(cet)
    assert source1._source_instance.ambient_properties.HasField("cie_general_properties")
    tmp_cie_general_prop = source1._source_instance.ambient_properties.cie_general_properties

    assert source1._source_instance.HasField("ambient_properties")
    assert source1._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]

    assert tmp_cie_general_prop.north_direction == [
        0,
        1,
        0,
    ]
    assert tmp_cie_general_prop.HasField("sun_axis_system")
    assert tmp_cie_general_prop.sun_axis_system.HasField("automatic_sun")
    # NOTE: Reconstruct the server datetime in CET and verify it falls within the [before, after]
    # window. This avoids flaky failures when the test runs near a minute/hour boundary.
    # This happened in the nightly run which starts at 03:00 UTC.
    auto_sun = tmp_cie_general_prop.sun_axis_system.automatic_sun
    server_dt = datetime.datetime(
        year=auto_sun.year,
        month=auto_sun.month,
        day=auto_sun.day,
        hour=auto_sun.hour,
        minute=auto_sun.minute,
        tzinfo=cet,
    )
    assert (
        before - datetime.timedelta(seconds=60)
        <= server_dt
        <= after + datetime.timedelta(seconds=60)
    )
    assert auto_sun.time_zone_uri == "CET"

    assert source1._source_template.HasField("ambient")
    assert source1._source_template.ambient.HasField("cie_general")
    assert source1._source_template.ambient.cie_general.luminance == 1000
    # enum wrapper assertion
    assert source1.cie_type == CieType.cloudy_slight_brightening
    # low-level enum assertion
    assert (
        source1._source_template.ambient.cie_general.cie_type
        == proto_enum.cloudy_slight_brightening
    )

    # Check property method
    assert source1.zenith_direction == [0, 0, 1]
    assert source1.reverse_zenith_direction is False
    assert source1.north_direction == [0, 1, 0]
    assert source1.reverse_north_direction is False

    source1.zenith_direction = [0, 0, 1]
    source1.reverse_zenith_direction = True
    source1.north_direction = [1, 0, 0]
    source1.reverse_north_direction = True
    source1.luminance = 1234
    source1.cie_type = CieType.standard_overcast
    source1.commit()

    assert source1.cie_type == CieType.standard_overcast
    assert source1._source_template.ambient.cie_general.cie_type == proto_enum.standard_overcast
    assert source1._source_template.ambient.cie_general.luminance == 1234
    assert source1._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]
    assert source1._source_instance.ambient_properties.cie_general_properties.north_direction == [
        1,
        0,
        0,
    ]
    assert source1._source_instance.ambient_properties.cie_general_properties.reverse_north is True
    assert source1._source_instance.ambient_properties.reverse_zenith is True

    source1.set_sun_manual().direction = [0, 0.707, 0.707]
    source1.commit()

    # check the backend
    tmp_cie_general_prop = source1._source_instance.ambient_properties.cie_general_properties
    assert tmp_cie_general_prop.sun_axis_system.HasField("manual_sun")
    assert tmp_cie_general_prop.sun_axis_system.manual_sun.sun_direction == [0, 0.707, 0.707]
    assert tmp_cie_general_prop.sun_axis_system.manual_sun.reverse_sun is False

    # check the property method
    assert source1.cie_type == CieType.standard_overcast
    assert source1._source_template.ambient.cie_general.cie_type == proto_enum.standard_overcast
    assert source1.luminance == 1234
    assert source1.set_sun_manual().direction == [0, 0.707, 0.707]
    assert source1.set_sun_manual().reverse_sun is False

    source1.set_sun_automatic().year = 2026
    source1.set_sun_automatic().month = 12
    source1.set_sun_automatic().day = 31
    source1.set_sun_automatic().hour = 12
    source1.set_sun_automatic().minute = 23
    source1.set_sun_automatic().longitude = 10
    source1.set_sun_automatic().latitude = 45
    source1.set_sun_automatic().time_zone = "CST"
    source1.commit()

    # check the backend
    tmp_cie_general_prop = source1._source_instance.ambient_properties.cie_general_properties
    assert tmp_cie_general_prop.sun_axis_system.HasField("automatic_sun")
    assert tmp_cie_general_prop.sun_axis_system.automatic_sun.year == 2026
    assert tmp_cie_general_prop.sun_axis_system.automatic_sun.month == 12
    assert tmp_cie_general_prop.sun_axis_system.automatic_sun.day == 31
    assert tmp_cie_general_prop.sun_axis_system.automatic_sun.hour == 12
    assert tmp_cie_general_prop.sun_axis_system.automatic_sun.minute == 23
    assert tmp_cie_general_prop.sun_axis_system.automatic_sun.longitude == 10
    assert tmp_cie_general_prop.sun_axis_system.automatic_sun.latitude == 45
    assert tmp_cie_general_prop.sun_axis_system.automatic_sun.time_zone_uri == "CST"

    # check property methods
    assert source1.set_sun_automatic().year == 2026
    assert source1.set_sun_automatic().month == 12
    assert source1.set_sun_automatic().day == 31
    assert source1.set_sun_automatic().hour == 12
    assert source1.set_sun_automatic().minute == 23
    assert source1.set_sun_automatic().longitude == 10
    assert source1.set_sun_automatic().latitude == 45
    assert source1.set_sun_automatic().time_zone == "CST"

    source1.delete()

    before2 = datetime.datetime.now(cet)
    source2 = p.create_source(name="CieGeneral.2", feature_type=SourceAmbientCieStandardGeneralSky)
    after2 = datetime.datetime.now(cet)
    assert source2._source_instance.HasField("ambient_properties")
    assert source2._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]
    assert source2._source_instance.ambient_properties.HasField("cie_general_properties")
    tmp_cie_general_prop = source2._source_instance.ambient_properties.cie_general_properties
    assert tmp_cie_general_prop.north_direction == [
        0,
        1,
        0,
    ]
    assert tmp_cie_general_prop.HasField("sun_axis_system")
    assert tmp_cie_general_prop.sun_axis_system.HasField("automatic_sun")
    # NOTE: Reconstruct the server datetime in CET and verify it falls within the [before, after]
    # window. This avoids flaky failures when the test runs near a minute/hour boundary.
    # This happened in the nightly run which starts at 03:00 UTC.
    auto_sun2 = tmp_cie_general_prop.sun_axis_system.automatic_sun
    server_dt2 = datetime.datetime(
        year=auto_sun2.year,
        month=auto_sun2.month,
        day=auto_sun2.day,
        hour=auto_sun2.hour,
        minute=auto_sun2.minute,
        tzinfo=cet,
    )
    assert (
        before2 - datetime.timedelta(seconds=60)
        <= server_dt2
        <= after2 + datetime.timedelta(seconds=60)
    )
    assert auto_sun2.time_zone_uri == "CET"

    assert source2._source_template.HasField("ambient")
    assert source2._source_template.ambient.HasField("cie_general")
    assert source2._source_template.ambient.cie_general.luminance == 1000
    assert source2.cie_type == CieType.cloudy_slight_brightening
    assert (
        source2._source_template.ambient.cie_general.cie_type
        == proto_enum.cloudy_slight_brightening
    )

    source2.delete()

    # test parameters
    with pytest.raises(
        TypeError,
        match="Incorrect parameter dataclass provided "
        + f"{str(type(LuminaireSourceParameters()))}"
        + " instead of AmbientCieStandardGeneralSkyParameters",
    ):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="Luminaire.2",
            feature_type=SourceAmbientCieStandardGeneralSky,
            parameters=LuminaireSourceParameters(),
        )

    new_default_parameters = AmbientCieStandardGeneralSkyParameters()
    new_default_parameters.sun_type = ManualSunParameters()
    source3 = p.create_source(
        name="CieGeneral.3",
        feature_type=SourceAmbientCieStandardGeneralSky,
        parameters=new_default_parameters,
    )
    tmp_cie_general_prop = source3._source_instance.ambient_properties.cie_general_properties
    assert tmp_cie_general_prop.north_direction == [
        0,
        1,
        0,
    ]
    assert tmp_cie_general_prop.sun_axis_system.HasField("manual_sun")
    assert source3.set_sun_manual().direction == new_default_parameters.sun_type.direction
    source3.delete()

    # test loading
    p = Project(
        speos, path=Path(test_path) / "Source.speos" / "SourceCieStandardGeneralSkyTests.speos"
    )
    source4 = p.find(
        name="CIE Standard General Sky.1",
        name_regex=True,
        feature_type=SourceAmbientCieStandardGeneralSky,
    )[0]
    assert source4.luminance == 1000
    assert source4.cie_type == CieType.cloudy_slight_brightening
    assert (
        source4._source_template.ambient.cie_general.cie_type
        == proto_enum.cloudy_slight_brightening
    )
    assert source4.north_direction == [0, 1, 0]
    assert source4.zenith_direction == [0, 0, 1]
    assert source4.set_sun_automatic().year == 2026
    assert source4.set_sun_automatic().month == 5
    assert source4.set_sun_automatic().day == 22
    assert source4.set_sun_automatic().hour == 10

    source5 = p.find(
        name="CIE Standard General Sky.2",
        name_regex=True,
        feature_type=SourceAmbientCieStandardGeneralSky,
    )[0]
    assert source5.luminance == 1234
    assert source5.cie_type == CieType.cloudy_obscured_sun
    assert source5._source_template.ambient.cie_general.cie_type == proto_enum.cloudy_obscured_sun
    assert source5.north_direction == [1, 0, 0]
    assert source5.set_sun_manual().direction == [1, 0, 0]


@pytest.mark.supported_speos_versions(min=252)
def test_create_us_standard_source(speos: Speos):
    """Test creation of ambient U.S. Standard source."""
    from zoneinfo import ZoneInfo

    p = Project(speos=speos)
    cet = ZoneInfo("CET")

    before = datetime.datetime.now(cet)
    source1 = SourceAmbientUsStandard(
        p,
        name="UsStandard.1",
        default_parameters=AmbientUsStandardParameters(),
    )
    after = datetime.datetime.now(cet)

    assert source1._source_template.HasField("ambient")
    assert source1._source_template.ambient.HasField("us_standard")
    assert source1._source_instance.HasField("ambient_properties")
    assert source1._source_instance.ambient_properties.HasField("us_standard_properties")
    assert source1._source_instance.ambient_properties.zenith_direction == [0, 0, 1]
    assert source1._source_instance.ambient_properties.us_standard_properties.north_direction == [
        0,
        1,
        0,
    ]

    us_prop = source1._source_instance.ambient_properties.us_standard_properties
    assert us_prop.sun_axis_system.HasField("automatic_sun")

    auto_sun = us_prop.sun_axis_system.automatic_sun
    server_dt = datetime.datetime(
        year=auto_sun.year,
        month=auto_sun.month,
        day=auto_sun.day,
        hour=auto_sun.hour,
        minute=auto_sun.minute,
        tzinfo=cet,
    )
    assert (
        before - datetime.timedelta(seconds=60)
        <= server_dt
        <= after + datetime.timedelta(seconds=60)
    )
    assert auto_sun.time_zone_uri == "CET"

    assert source1.zenith_direction == [0, 0, 1]
    assert source1.reverse_zenith_direction is False
    assert source1.north_direction == [0, 1, 0]
    assert source1.reverse_north_direction is False

    source1.zenith_direction = [0, 1, 0]
    source1.reverse_zenith_direction = True
    source1.north_direction = [1, 0, 0]
    source1.reverse_north_direction = True
    source1.set_sun_manual().direction = [0, 0.707, 0.707]

    us_prop = source1._source_instance.ambient_properties.us_standard_properties
    assert source1._source_instance.ambient_properties.zenith_direction == [0, 1, 0]
    assert source1._source_instance.ambient_properties.reverse_zenith is True
    assert us_prop.north_direction == [1, 0, 0]
    assert us_prop.reverse_north is True
    assert us_prop.sun_axis_system.HasField("manual_sun")
    assert us_prop.sun_axis_system.manual_sun.sun_direction == [0, 0.707, 0.707]
    assert source1.set_sun_manual().direction == [0, 0.707, 0.707]

    source1.set_sun_automatic().year = 2026
    source1.set_sun_automatic().month = 12
    source1.set_sun_automatic().day = 31
    source1.set_sun_automatic().hour = 12
    source1.set_sun_automatic().minute = 23
    source1.set_sun_automatic().longitude = 10
    source1.set_sun_automatic().latitude = 45
    source1.set_sun_automatic().time_zone = "CST"
    source1.commit()

    us_prop = source1._source_instance.ambient_properties.us_standard_properties
    assert us_prop.sun_axis_system.HasField("automatic_sun")
    assert us_prop.sun_axis_system.automatic_sun.year == 2026
    assert us_prop.sun_axis_system.automatic_sun.month == 12
    assert us_prop.sun_axis_system.automatic_sun.day == 31
    assert us_prop.sun_axis_system.automatic_sun.hour == 12
    assert us_prop.sun_axis_system.automatic_sun.minute == 23
    assert us_prop.sun_axis_system.automatic_sun.longitude == 10
    assert us_prop.sun_axis_system.automatic_sun.latitude == 45
    assert us_prop.sun_axis_system.automatic_sun.time_zone_uri == "CST"
    source1.delete()

    source2 = p.create_source(name="UsStandard.2", feature_type=SourceAmbientUsStandard)
    assert source2._source_template.ambient.HasField("us_standard")
    assert source2._source_instance.ambient_properties.HasField("us_standard_properties")
    source2.delete()

    with pytest.raises(
        TypeError,
        match="Incorrect parameter dataclass provided "
        + f"{str(type(LuminaireSourceParameters()))}"
        + " instead of AmbientUsStandardParameters",
    ):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="UsStandard.invalid",
            feature_type=SourceAmbientUsStandard,
            parameters=LuminaireSourceParameters(),
        )

    new_default_parameters = AmbientUsStandardParameters()
    new_default_parameters.sun_type = ManualSunParameters()
    source3 = p.create_source(
        name="UsStandard.3",
        feature_type=SourceAmbientUsStandard,
        parameters=new_default_parameters,
    )
    us_prop = source3._source_instance.ambient_properties.us_standard_properties
    assert us_prop.north_direction == [0, 1, 0]
    assert us_prop.sun_axis_system.HasField("manual_sun")
    assert source3.set_sun_manual().direction == new_default_parameters.sun_type.direction

    source3.commit()
    reloaded_source = p.find(name="UsStandard.3", feature_type=SourceAmbientUsStandard)[0]
    assert isinstance(reloaded_source, SourceAmbientUsStandard)


@pytest.mark.supported_speos_versions(min=252)
def test_create_cie_overcast_source(speos: Speos):
    """Test creation of ambient CIE overcast source."""
    p = Project(speos=speos)

    default_parameter = AmbientCieStandardOvercastSkyParameters()
    source1 = SourceAmbientCieStandardOvercastSky(
        p,
        name="CieOvercast.1",
        default_parameters=default_parameter,
    )

    assert source1._source_template.ambient.HasField("cie_overcast")
    assert source1._source_template.ambient.cie_overcast.luminance == default_parameter.luminance
    assert source1._source_template.ambient.cie_overcast.spectrum_guid == ""
    assert source1._source_instance.HasField("ambient_properties")
    assert source1._source_instance.ambient_properties.HasField("cie_overcast_properties")
    assert source1._source_instance.ambient_properties.zenith_direction == [0, 0, 1]

    assert source1.luminance == 1000
    assert source1.zenith_direction == [0, 0, 1]
    assert source1.reverse_zenith_direction is False
    assert source1.spectrum.set_blackbody().temperature == 2856

    source1.luminance = 765
    source1.zenith_direction = [0, 1, 0]
    source1.reverse_zenith_direction = True
    source1.spectrum.set_blackbody().temperature = 4500
    source1.commit()

    assert source1._source_template.ambient.cie_overcast.luminance == 765
    assert source1._source_template.ambient.cie_overcast.spectrum_guid != ""
    assert source1._source_instance.ambient_properties.zenith_direction == [0, 1, 0]
    assert source1._source_instance.ambient_properties.reverse_zenith is True
    assert source1.luminance == 765
    assert source1.zenith_direction == [0, 1, 0]
    assert source1.reverse_zenith_direction is True
    assert source1.spectrum.set_blackbody().temperature == 4500

    source1.delete()

    source2 = p.create_source(
        name="CieOvercast.2", feature_type=SourceAmbientCieStandardOvercastSky
    )
    assert source2._source_template.ambient.HasField("cie_overcast")
    assert source2._source_instance.ambient_properties.HasField("cie_overcast_properties")
    assert source2.luminance == 1000
    assert source2.zenith_direction == [0, 0, 1]
    p.create_root_part().commit()
    source2.commit()
    p.remove_mesh_protection()
    reloaded_source = p.find(
        name="CieOvercast.2", feature_type=SourceAmbientCieStandardOvercastSky
    )[0]
    assert isinstance(reloaded_source, SourceAmbientCieStandardOvercastSky)
    assert reloaded_source.luminance == 1000
    assert reloaded_source.zenith_direction == [0, 0, 1]

    with pytest.raises(
        TypeError,
        match="Incorrect parameter dataclass provided "
        + f"{str(type(LuminaireSourceParameters()))}"
        + " instead of AmbientCieStandardOvercastSkyParameters",
    ):
        p.create_source(
            name="CieOvercast.3",
            feature_type=SourceAmbientCieStandardOvercastSky,
            parameters=LuminaireSourceParameters(),
        )

    new_default_parameter = AmbientCieStandardOvercastSkyParameters(
        luminance=4321,
        zenith_direction=[1, 0, 0],
        spectrum_type=SpectrumLibraryParameters(file_uri=Path(test_path) / "R04.spectrum"),
    )
    source3 = p.create_source(
        name="CieOvercast.4",
        feature_type=SourceAmbientCieStandardOvercastSky,
        parameters=new_default_parameter,
    )
    source3.commit()

    assert source3.luminance == 4321
    assert source3.zenith_direction == [1, 0, 0]
    assert source3._source_template.ambient.cie_overcast.spectrum_guid != ""
    assert source3.spectrum.set_library().file_uri == str(Path(test_path) / "R04.spectrum")

    source3.reset()
    assert source3.luminance == 4321
    assert source3.zenith_direction == [1, 0, 0]

    source3.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_load_us_standard_source(speos: Speos):
    """Test loading ambient U.S. Standard source from SPEOS file."""
    # test loading
    p = Project(speos=speos, path=Path(test_path) / "Source.speos" / "SourceUsStandardTests.speos")
    # Find sources using regex to match the names with unique ID suffixes
    sources = p.find(
        name="U.S. Standard.*",
        name_regex=True,
        feature_type=SourceAmbientUsStandard,
    )
    assert len(sources) >= 2

    # Find and verify first source
    source1 = next((s for s in sources if "1976.1" in s._name), None)
    assert source1 is not None
    assert source1.zenith_direction == [0, 0, 1]
    assert source1.reverse_zenith_direction is False
    assert source1.north_direction == [0, 1, 0]
    assert source1.reverse_north_direction is False

    # Find and verify second source
    source2 = next((s for s in sources if "1976.2" in s._name), None)
    assert source2 is not None
    assert source2.zenith_direction == [0, 0, 1]
    assert source2.north_direction == [1, 0, 0]


@pytest.mark.supported_speos_versions(min=252)
def test_create_environment_source(speos: Speos):
    """Test creation of ambient environment source."""
    p = Project(speos=speos)

    # Default value :
    source1 = SourceAmbientEnvironment(
        p,
        name="Environment.1",
        default_parameters=AmbientEnvironmentParameters(),
    )

    #
    assert source1._source_template.ambient.environment_map.image_uri == ""
    assert source1._source_instance.HasField("ambient_properties")
    assert source1._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]
    assert source1._source_instance.ambient_properties.HasField("environment_map_properties")
    tmp_environment_property = (
        source1._source_instance.ambient_properties.environment_map_properties
    )
    assert tmp_environment_property.north_direction == [
        0,
        1,
        0,
    ]

    # Check property method
    assert source1.image_file_uri == ""
    assert source1.zenith_direction == [0, 0, 1]
    assert source1.reverse_zenith_direction is False
    assert source1.north_direction == [0, 1, 0]
    assert source1.reverse_north_direction is False
    assert source1.luminance == 1000

    image_file_uri = str(Path(test_path) / "stars.exr")
    source1.image_file_uri = image_file_uri
    source1.zenith_direction = [0, 0, 1]
    source1.reverse_zenith_direction = True
    source1.north_direction = [1, 0, 0]
    source1.reverse_north_direction = True
    source1.commit()

    assert source1._source_template.ambient.environment_map.image_uri == image_file_uri
    assert source1._source_instance.ambient_properties.reverse_zenith is True
    assert source1._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]
    assert (
        source1._source_instance.ambient_properties.environment_map_properties.reverse_north is True
    )
    assert (
        source1._source_instance.ambient_properties.environment_map_properties.north_direction
        == [
            1,
            0,
            0,
        ]
    )

    source1.delete()

    source2 = p.create_source(name="Environment.2", feature_type=SourceAmbientEnvironment)
    source2.image_file_uri = image_file_uri
    assert source2._source_instance.HasField("ambient_properties")
    assert source2._source_instance.ambient_properties.zenith_direction == [
        0,
        0,
        1,
    ]
    assert source2._source_instance.ambient_properties.HasField("environment_map_properties")
    tmp_environment_property = (
        source2._source_instance.ambient_properties.environment_map_properties
    )
    assert tmp_environment_property.north_direction == [
        0,
        1,
        0,
    ]

    source2.set_predefined_color_space().set_color_space_adobergb()
    assert source2.color_space is not None
    assert isinstance(source2.color_space, SourceAmbientEnvironment.PredefinedColorSpace)
    tmp_environment_property = source2._source_template.ambient.environment_map
    assert tmp_environment_property.predefined_color_space.color_space_type == 1

    source2.set_predefined_color_space().set_color_space_srgb()
    assert tmp_environment_property.predefined_color_space.color_space_type == 0

    source2.set_userdefined_color_space().set_white_point_type_d50()
    assert (
        tmp_environment_property.user_defined_rgb_space.pre_defined_white_point.white_point_type
        == 1
    )
    assert isinstance(source2.set_userdefined_color_space().red_spectrum, dict)
    assert isinstance(source2.set_userdefined_color_space().green_spectrum, dict)
    assert isinstance(source2.set_userdefined_color_space().blue_spectrum, dict)
    source2.set_userdefined_color_space().red_spectrum = str(
        Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "Red Spectrum.spectrum"
    )
    source2.set_userdefined_color_space().blue_spectrum = str(
        Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "Blue Spectrum.spectrum"
    )
    source2.set_userdefined_color_space().green_spectrum = str(
        Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "Blue Spectrum.spectrum"
    )
    source2.commit()
    source2.set_userdefined_color_space().set_white_point_type_d65()
    assert source2.set_userdefined_color_space().white_point_type is not None
    assert (
        tmp_environment_property.user_defined_rgb_space.pre_defined_white_point.white_point_type
        == 2
    )
    source2.set_userdefined_color_space().set_white_point_type_c()
    source2.set_userdefined_color_space().set_white_point_type_e()
    source2.set_userdefined_color_space().set_white_point_type_user_defined()
    assert (
        source2.set_userdefined_color_space().set_white_point_type_user_defined().white_point
        == [0.31271, 0.32902]
    )
    source2.reset()

    gp = p.create_ground_plane()
    assert gp._ground.zenith_direction == [0, 0, 1]
    assert gp._ground.ground_origin == [0, 0, 0]
    assert gp._ground.ground_height == 1000
    assert gp.ground_zenith == [0, 0, 1]
    assert gp.ground_origin == [0, 0, 0]
    assert gp.ground_height == 1000
    gp.commit()
    assert p.scene_link.get().HasField("ground")
    assert p.scene_link.get().ground.ground_height == 1000
    gp2 = p.create_ground_plane()
    gp2.ground_height = 2000
    gp2.commit()
    assert (
        p.scene_link.get().ground.ground_height == 2000
    )  # overwrite the previous ground plane value

    gp2.ground_origin = [50, 50, 50]
    assert gp2._ground.ground_origin == [50, 50, 50]
    assert gp2.ground_origin == [50, 50, 50]
    gp2.reset()
    assert gp2.ground_origin == [0, 0, 0]  # expected [2, 1, 2]
    assert gp2._ground.ground_origin == [0, 0, 0]  # expected [2, 1, 2]

    gp2.delete()

    source2.delete()

    # test parameters
    with pytest.raises(
        TypeError,
        match="Incorrect parameter dataclass provided "
        + f"{str(type(LuminaireSourceParameters()))} instead of AmbientEnvironmentParameters",
    ):
        p.create_source(  # ty: ignore[no-matching-overload]
            name="Luminaire.2",
            feature_type=SourceAmbientEnvironment,
            parameters=LuminaireSourceParameters(),
        )

    new_default_parameters = AmbientEnvironmentParameters()
    new_default_parameters.color_space_type = ColorSpaceType.adobe_rgb
    source3 = p.create_source(
        name="Environment.3",
        feature_type=SourceAmbientEnvironment,
        parameters=new_default_parameters,
    )
    assert (
        source3._source_template.ambient.environment_map.predefined_color_space.color_space_type
        == 1
    )
    source3.delete()

    new_default_parameters.color_space_type = UserDefinedColorSpaceParameters()
    source4 = p.create_source(
        name="Environment.4",
        feature_type=SourceAmbientEnvironment,
        parameters=new_default_parameters,
    )
    assert (
        source4._source_template.ambient.environment_map.user_defined_rgb_space.pre_defined_white_point.white_point_type
        == 2
    )
    source4.delete()

    new_default_parameters.color_space_type = UserDefinedColorSpaceParameters()
    new_default_parameters.color_space_type.white_point_type = WhitePointType.d50
    source5 = p.create_source(
        name="Environment.5",
        feature_type=SourceAmbientEnvironment,
        parameters=new_default_parameters,
    )
    assert (
        source5._source_template.ambient.environment_map.user_defined_rgb_space.pre_defined_white_point.white_point_type
        == 1
    )
    source5.delete()

    new_default_parameters.color_space_type.white_point_type = WhitePointType.c
    source6 = p.create_source(
        name="Environment.6",
        feature_type=SourceAmbientEnvironment,
        parameters=new_default_parameters,
    )
    assert (
        source6._source_template.ambient.environment_map.user_defined_rgb_space.pre_defined_white_point.white_point_type
        == 0
    )
    source6.delete()

    new_default_parameters.color_space_type.white_point_type = WhitePointType.e
    source7 = p.create_source(
        name="Environment.7",
        feature_type=SourceAmbientEnvironment,
        parameters=new_default_parameters,
    )
    assert (
        source7._source_template.ambient.environment_map.user_defined_rgb_space.pre_defined_white_point.white_point_type
        == 3
    )
    source7.delete()

    new_default_parameters.color_space_type.white_point_type = UserDefinedWhitePointParameters()
    source8 = p.create_source(
        name="Environment.8",
        feature_type=SourceAmbientEnvironment,
        parameters=new_default_parameters,
    )
    assert (
        source8._source_template.ambient.environment_map.user_defined_rgb_space.user_defined_white_point.white_point
        == [
            new_default_parameters.color_space_type.white_point_type.x,
            new_default_parameters.color_space_type.white_point_type.y,
        ]
    )
    source8.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_create_uniform_ambient_source(speos: Speos):
    """Test creation of ambient uniform source."""
    p = Project(speos=speos)

    # Default values
    source1 = SourceAmbientUniform(
        p,
        name="Uniform.1",
        default_parameters=AmbientUniformParameters(),
    )

    # Check proto-level defaults
    assert source1._source_template.HasField("ambient")
    assert source1._source_template.ambient.HasField("uniform_ambient")
    assert source1._source_template.ambient.uniform_ambient.luminance == 1000.0
    assert source1._source_template.ambient.uniform_ambient.mirrored_extent is False

    # Check source instance defaults
    assert source1._source_instance.HasField("ambient_properties")
    assert source1._source_instance.ambient_properties.zenith_direction == [0, 0, 1]
    assert source1._source_instance.ambient_properties.HasField("uniform_ambient_properties")

    # Check property methods - default values
    assert source1.luminance == 1000.0
    assert source1.mirrored_extent is False
    assert source1.zenith_direction == [0, 0, 1]
    assert source1.reverse_zenith_direction is False

    # Check spectrum was created with a valid default blackbody spectrum
    assert source1._spectrum._spectrum._spectrum.HasField("blackbody")
    assert source1._spectrum._spectrum._spectrum.blackbody.temperature == 2856
    assert source1._spectrum._spectrum._spectrum.name == "Uniform.1.Spectrum"

    # Set and verify properties
    source1.luminance = 500.0
    source1.mirrored_extent = True
    source1.zenith_direction = [0, 1, 0]
    source1.reverse_zenith_direction = True
    source1.set_sun_manual().direction = [1, 0, 0]
    source1.set_sun_manual().reverse_sun = True
    source1.commit()

    assert source1._source_template.ambient.uniform_ambient.luminance == 500.0
    assert source1._source_template.ambient.uniform_ambient.mirrored_extent is True
    assert source1._source_instance.ambient_properties.zenith_direction == [0, 1, 0]
    assert source1._source_instance.ambient_properties.reverse_zenith is True
    assert (
        source1._source_instance.ambient_properties.uniform_ambient_properties.manual_sun.sun_direction
        == [
            1,
            0,
            0,
        ]
    )
    assert (
        source1._source_instance.ambient_properties.uniform_ambient_properties.manual_sun.reverse_sun
        is True
    )
    assert source1.source_template_link is not None
    assert source1.source_template_link.get().ambient.uniform_ambient.spectrum_guid != ""

    project_scene = p.scene_link.get()
    assert len(project_scene.sources) == 1
    assert project_scene.sources[0].ambient_properties.HasField("uniform_ambient_properties")

    # Verify via property accessors after commit
    assert source1.luminance == 500.0
    assert source1.mirrored_extent is True
    assert source1.zenith_direction == [0, 1, 0]
    assert source1.reverse_zenith_direction is True
    assert source1.set_sun_manual().direction == [1, 0, 0]
    assert source1.set_sun_manual().reverse_sun is True

    serialized = source1.get()
    assert serialized["source"]["ambient"]["uniform_ambient"]["luminance"] == 500.0
    assert serialized["source"]["ambient"]["uniform_ambient"]["mirrored_extent"] is True
    assert source1.get(key="reverse_zenith") is True
    assert source1.get(key="sun_direction") == [1, 0, 0]

    # Test using p.create_source factory
    source2 = p.create_source(name="Uniform.2", feature_type=SourceAmbientUniform)
    assert isinstance(source2, SourceAmbientUniform)
    assert source2._source_template.HasField("ambient")
    assert source2._source_template.ambient.HasField("uniform_ambient")
    source2.luminance = 2000.0
    source2.commit()
    assert source2.luminance == 2000.0
    assert p.find(name="Uniform.2", feature_type=SourceAmbientUniform)[0] is source2

    # Test with blackbody spectrum
    source3 = SourceAmbientUniform(
        p,
        name="Uniform.3",
        default_parameters=AmbientUniformParameters(
            luminance=800.0,
            mirrored_extent=True,
            zenith_direction=[0, 0, 1],
            spectrum_type=SpectrumBlackBodyParameters(temperature=5500),
        ),
    )
    assert source3.luminance == 800.0
    assert source3.mirrored_extent is True
    assert source3._spectrum._spectrum._spectrum.HasField("blackbody")
    assert source3._spectrum._spectrum._spectrum.blackbody.temperature == 5500

    with pytest.raises(ValueError, match="Unsupported spectrum type for ambient uniform source"):
        SourceAmbientUniform(
            p,
            name="Uniform.invalid",
            default_parameters=AmbientUniformParameters(spectrum_type=SpectrumType.incandescent),
        )

    with pytest.raises(TypeError, match="AmbientUniformParameters"):
        p.create_source(
            name="Uniform.invalid.factory",
            feature_type=SourceAmbientUniform,
            parameters=AmbientEnvironmentParameters(),
        )

    # Test delete
    source1.delete()
    source2.delete()
    source3.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_create_thermic_source(speos: Speos):
    """Test creation of thermic source."""
    p = Project(speos=speos)

    root_part = p.create_root_part()
    body_b = root_part.create_body(name="BodyB")
    face_1 = body_b.create_face(name="FaceB1")
    face_1.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_1.commit()
    face_2 = body_b.create_face(name="FaceB2")
    face_2.vertices = [0, 1, 0, 1, 0, 0, 1, 1, 0]
    face_2.facets = [0, 1, 2]
    face_2.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_2.commit()
    root_part.commit()

    op1 = p.create_optical_property(name="Material.1")
    op1.commit()
    op1.set_volume_none()
    op1.set_surface_mirror().reflectance = 0
    op1.commit()
    op1.geometries = [GeoRef.from_native_link("BodyB/FaceB1"), face_2]
    op1.commit()

    source1 = p.create_source(name="Thermic.1", feature_type=SourceThermic)
    source1.set_emissive_faces().geometries = [
        (GeoRef.from_native_link("BodyB/FaceB1"), False),
        (face_2, True),
    ]
    source1.commit()

    assert source1.source_template_link is not None
    assert source1.source_template_link.get().HasField("thermic")
    assert source1.source_template_link.get().thermic.HasField("emissives_faces")
    assert (
        source1.source_template_link.get().thermic.emissives_faces.temperature
        == ThermicSourceParameters().emittance_type.temperature
    )
    intensity = speos.client[source1.source_template_link.get().thermic.intensity_guid]
    assert intensity.get().HasField("cos")

    assert source1._source_instance.HasField("thermic_properties")
    thermic_properties = source1._source_instance.thermic_properties
    assert thermic_properties.HasField("emissive_faces_properties")
    assert thermic_properties.emissive_faces_properties.geo_paths[0].geo_path == "BodyB/FaceB1"
    assert thermic_properties.emissive_faces_properties.geo_paths[0].reverse_normal is False
    assert thermic_properties.emissive_faces_properties.geo_paths[1].geo_path == "BodyB/FaceB2"
    assert thermic_properties.emissive_faces_properties.geo_paths[1].reverse_normal is True

    # change temperature
    source1.emittance_type.temperature = 5000
    source1.commit()
    assert source1.emittance_type.temperature == 5000
    assert source1.source_template_link.get().thermic.HasField("emissives_faces")
    assert source1.source_template_link.get().thermic.emissives_faces.temperature == 5000

    # temperature field
    source1.set_temperature_field().temperature_field_uri = (
        Path(test_path) / "TemperatureField_Tank.OPTTemperatureField"
    )
    source1.commit()
    assert source1.emittance_type.temperature_field_uri == str(
        Path(test_path) / "TemperatureField_Tank.OPTTemperatureField"
    )
    assert source1.source_template_link.get().thermic.HasField("temperature_field")
    assert source1.source_template_link.get().thermic.temperature_field.temperature_field_uri != ""
    assert thermic_properties.HasField("temperature_field_properties")
    assert thermic_properties.temperature_field_properties.axis_plane == ORIGIN[:9]
    assert source1.emittance_type.sop.sop_mirror.reflectance == 0

    # Properties
    # temperature field axis_plane
    source1.emittance_type.axis_plane = [10, 10, 15, 1, 0, 0, 0, 1, 0]
    source1.commit()
    assert source1.emittance_type.axis_plane == [10, 10, 15, 1, 0, 0, 0, 1, 0]
    assert thermic_properties.HasField("temperature_field_properties")
    assert thermic_properties.temperature_field_properties.axis_plane == [
        10,
        10,
        15,
        1,
        0,
        0,
        0,
        1,
        0,
    ]

    # sop properties
    source1.emittance_type.sop.sop_mirror.reflectance = 50
    source1.commit()
    assert source1.emittance_type.sop.sop_mirror.reflectance == 50
    source1.emittance_type.sop.set_surface_library().file_uri = (
        Path(test_path) / "R_test.anisotropicbsdf"
    )
    source1.commit()
    assert source1.emittance_type.sop.sop_library.file_uri == str(
        Path(test_path) / "R_test.anisotropicbsdf"
    )
    source1.delete()

    # test parameters
    new_default_parameter = ThermicSourceParameters()
    new_default_parameter.emittance_type = EmissiveFacesParameters()
    new_default_parameter.emittance_type.emissive_faces = [
        (GeoRef.from_native_link("BodyB"), False)
    ]
    new_default_parameter.emittance_type.temperature = 6000.0
    new_default_parameter.intensity_type = IntensityLambertianParameters()
    source2 = p.create_source(
        name="Thermic.2", feature_type=SourceThermic, parameters=new_default_parameter
    )
    source2.commit()

    assert source2.source_template_link.get().thermic.HasField("emissives_faces")
    assert (
        source2._source_instance.thermic_properties.emissive_faces_properties.geo_paths[0].geo_path
        == "BodyB"
    )
    assert (
        source2._source_instance.thermic_properties.emissive_faces_properties.geo_paths[
            0
        ].reverse_normal
        is False
    )
    # assert source2._intensity.set_cos().n == new_default_parameter.intensity_type.n
    assert (
        source2._intensity.set_cos().total_angle == new_default_parameter.intensity_type.total_angle
    )
    source2.delete()

    # test parameters
    new_default_parameter = ThermicSourceParameters()
    new_default_parameter.emittance_type = TemperatureFieldParameters()
    new_default_parameter.emittance_type.temperature_field_uri = (
        Path(test_path) / "TemperatureField_Tank.OPTTemperatureField"
    )
    new_default_parameter.emittance_type.axis_plane = ORIGIN[0:9]
    new_default_parameter.emittance_type.sop = SopMirrorParameters()
    new_default_parameter.emittance_type.sop.reflectance = 0
    new_default_parameter.intensity_type = IntensityCosParameters()
    new_default_parameter.intensity_type.n = 5
    source3 = p.create_source(
        name="Thermic.3", feature_type=SourceThermic, parameters=new_default_parameter
    )
    source3.commit()

    assert source3.source_template_link.get().thermic.HasField("temperature_field")
    assert (
        source3._source_instance.thermic_properties.temperature_field_properties.axis_plane
        == ORIGIN[0:9]
    )
    assert source3._intensity.set_cos().n == new_default_parameter.intensity_type.n
    assert (
        source3._intensity.set_cos().total_angle == new_default_parameter.intensity_type.total_angle
    )
    source3.delete()

    # test inner class guard: EmissiveFaces and TemperatureField must not be instantiated directly
    with pytest.raises(
        RuntimeError, match="EmissiveFaces class instantiated outside of class scope"
    ):
        SourceThermic.EmissiveFaces(emissive_faces=None, emissive_faces_props=None)
    with pytest.raises(
        RuntimeError, match="TemperatureField class instantiated outside of class scope"
    ):
        SourceThermic.TemperatureField(
            name="x", project=None, temperature_field=None, temperature_field_props=None
        )

    # test TypeError for unsupported geometry type in EmissiveFaces.geometries setter
    source_ef_err = p.create_source(name="Thermic.GeoErr", feature_type=SourceThermic)
    with pytest.raises(TypeError, match="is not supported as Surface Source geometry input"):
        source_ef_err.set_emissive_faces().geometries = [("unsupported_string", False)]
    source_ef_err.delete()

    # test ValueError for invalid emittance type in _fill_parameters
    bad_emittance_params = ThermicSourceParameters()
    bad_emittance_params.emittance_type = IntensityLambertianParameters()
    with pytest.raises(ValueError, match="Unsupported emittance type"):
        p.create_source(
            name="Thermic.BadEmittance", feature_type=SourceThermic, parameters=bad_emittance_params
        )

    # test ValueError for invalid intensity type in _fill_parameters
    bad_intensity_params = ThermicSourceParameters()
    bad_intensity_params.intensity_type = SopMirrorParameters()
    with pytest.raises(ValueError, match="Unsupported intensity type"):
        p.create_source(
            name="Thermic.BadIntensity", feature_type=SourceThermic, parameters=bad_intensity_params
        )

    # test ValueError for unsupported SOP type in TemperatureField._fill_parameters
    source_invalid_sop = p.create_source(name="Thermic.InvalidSop", feature_type=SourceThermic)
    tf_invalid = source_invalid_sop.set_temperature_field()
    invalid_sop_params = TemperatureFieldParameters()
    invalid_sop_params.sop = IntensityLambertianParameters()
    with pytest.raises(ValueError, match="Unsupported SOP type"):
        tf_invalid._fill_parameters(invalid_sop_params)
    source_invalid_sop.delete()

    # test TemperatureFieldParameters with SopLibraryParameters
    sop_lib_params = ThermicSourceParameters()
    sop_lib_params.emittance_type = TemperatureFieldParameters()
    sop_lib_params.emittance_type.temperature_field_uri = (
        Path(test_path) / "TemperatureField_Tank.OPTTemperatureField"
    )
    sop_lib_params.emittance_type.sop = SopLibraryParameters(
        file_uri=Path(test_path) / "R_test.anisotropicbsdf"
    )
    source_sop_lib = p.create_source(
        name="Thermic.SopLib", feature_type=SourceThermic, parameters=sop_lib_params
    )
    source_sop_lib.commit()
    assert source_sop_lib.emittance_type.sop.sop_library.file_uri == str(
        Path(test_path) / "R_test.anisotropicbsdf"
    )
    source_sop_lib.delete()

    # Create + commit a SourceThermic and verify delete
    source_thermic = SourceThermic(
        project=p, name="Thermic.Del", default_parameters=ThermicSourceParameters()
    )
    source_thermic.set_temperature_field().temperature_field_uri = (
        Path(test_path) / "TemperatureField_Tank.OPTTemperatureField"
    )
    source_thermic.commit()
    assert source_thermic.source_template_link is not None
    source_thermic.delete()
    assert source_thermic.source_template_link is None
    assert source_thermic._unique_id is None


@pytest.mark.supported_speos_versions(min=252)
def test_load_thermic_source(speos: Speos):
    """Test loading thermic source."""
    p = Project(speos, path=Path(test_path) / "Source.speos" / "SourceThermicTests.speos")

    source1 = p.find(name="Thermic.1", name_regex=True, feature_type=SourceThermic)[0]
    assert isinstance(source1.intensity.type, Intensity.Cos)
    assert source1.intensity.type.n == 1
    assert source1.intensity.type.total_angle == 180
    assert isinstance(source1.emittance_type, SourceThermic.EmissiveFaces)
    assert source1.emittance_type.temperature == 2000.0
    assert source1.emittance_type.geometries[0].geo_path == "Surface:3875380806/face.1:2856391864"

    source2 = p.find(name="Thermic.2", name_regex=True, feature_type=SourceThermic)[0]
    assert isinstance(source2.intensity.type, Intensity.Cos)
    assert source2.intensity.type.n == 3
    assert source2.intensity.type.total_angle == 180
    assert isinstance(source2.emittance_type, SourceThermic.TemperatureField)
    assert source2.emittance_type.sop.sop_mirror is not None
    assert source2.emittance_type.sop.sop_mirror.reflectance == 45
    assert source2.emittance_type.temperature_field_uri == str(
        Path(test_path) / "Source.speos" / "Square.OPTTemperatureField"
    )
    assert source2.emittance_type.axis_plane == [0, 0, 0, 1, 0, 0, 0, 1, 0]


@pytest.mark.supported_speos_versions(min=252)
def test_thermic_exitance_oneof_switches_cleanly(speos: Speos):
    """Test switching thermic emittance mode."""
    p = Project(speos=speos)

    source: SourceThermic = p.create_source(name="Thermic.Switch", feature_type=SourceThermic)
    source.set_emissive_faces()
    assert source._source_template.thermic.HasField("emissives_faces")
    assert source._source_instance.thermic_properties.HasField("emissive_faces_properties")
    assert isinstance(source.emittance_type, SourceThermic.EmissiveFaces)

    source.set_temperature_field()
    assert source._source_template.thermic.HasField("temperature_field")
    assert source._source_instance.thermic_properties.HasField("temperature_field_properties")
    assert isinstance(source.emittance_type, SourceThermic.TemperatureField)

    source.set_emissive_faces()
    assert source._source_template.thermic.HasField("emissives_faces")
    assert source._source_instance.thermic_properties.HasField("emissive_faces_properties")
    assert isinstance(source.emittance_type, SourceThermic.EmissiveFaces)

    source.delete()

    # THERMIC SOURCE
    source4 = SourceThermic(
        project=p, name="Thermic.1", default_parameters=ThermicSourceParameters()
    )
    source4.set_temperature_field().temperature_field_uri = str(
        Path(test_path) / "Source.speos" / "Square.OPTTemperatureField"
    )
    source4.commit()
    intensity_guid = source4.source_template_link.get().thermic.intensity_guid

    # Modify field type
    source4._intensity.set_cos().n = 5
    source4.commit()
    assert source4.source_template_link.get().thermic.intensity_guid == intensity_guid

    source4.delete()


def test_keep_same_internal_feature(speos: Speos):
    """Test regarding source internal features (like spectrum, intensity).

    The aim is not to pollute server each time a spectrum/intensity is modified in a
    So use better update of the spectrum/intensity instead of create.
    """
    p = Project(speos=speos)

    root_part = p.create_root_part()
    body_b = root_part.create_body(name="BodyB")

    face_1 = body_b.create_face(name="FaceB1")
    face_1.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_1.commit()
    root_part.commit()

    # SURFACE SOURCE
    source1 = SourceSurface(
        project=p, name="Surface.1", default_parameters=SurfaceSourceParameters()
    )
    source1.set_exitance_constant().geometries = [(body_b, False)]
    source1.commit()
    spectrum_guid = source1.source_template_link.get().surface.spectrum_guid
    intensity_guid = source1.source_template_link.get().surface.intensity_guid

    # Modify intensity
    source1.intensity.set_gaussian()
    source1.commit()
    assert source1.source_template_link.get().surface.intensity_guid == intensity_guid

    # Modify spectrum
    source1.spectrum.set_halogen()
    source1.commit()
    assert source1.source_template_link.get().surface.spectrum_guid == spectrum_guid

    # LUMINAIRE SOURCE
    source2 = SourceLuminaire(
        project=p, name="Luminaire.1", default_parameters=LuminaireSourceParameters()
    )
    source2.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    source2.commit()
    spectrum_guid = source2.source_template_link.get().luminaire.spectrum_guid

    # Modify spectrum
    source2.spectrum.set_halogen()
    source2.commit()
    assert source2.source_template_link.get().luminaire.spectrum_guid == spectrum_guid

    # RAY FILE SOURCE
    source3 = SourceRayFile(
        project=p, name="Ray-fiile.1", default_parameters=RayFileSourceParameters()
    )
    source3.ray_file_uri = Path(test_path) / "RaysWithoutSpectralData.RAY"
    source3.spectrum.set_blackbody()
    # source3.set_ray_file_uri(
    #     uri=str(Path(test_path) / "RaysWithoutSpectralData.RAY")
    # ).set_spectrum().set_blackbody()
    source3.commit()
    spectrum_guid = source3.source_template_link.get().rayfile.spectrum_guid

    # Modify spectrum
    source3.spectrum.set_monochromatic()
    source3.commit()
    assert source3.source_template_link.get().rayfile.spectrum_guid == spectrum_guid

    source1.delete()
    source2.delete()
    source3.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_load_source_hydrates_cached_helper_state(speos: Speos):
    """Ensure source helpers are hydrated when a source is reconstructed from scene data."""
    p = Project(speos=speos)

    uniform_source = p.create_source(
        name="Uniform.LoadHydration", feature_type=SourceAmbientUniform
    )
    uniform_source.set_sun_manual().direction = [1.0, 0.0, 0.0]
    uniform_source.commit()

    environment_source = p.create_source(
        name="Environment.LoadHydration", feature_type=SourceAmbientEnvironment
    )
    environment_source.image_file_uri = str(Path(test_path) / "stars.exr")
    environment_source.set_predefined_color_space().set_color_space_adobergb()
    environment_source.commit()

    display_source = p.create_source(name="Display.LoadHydration", feature_type=SourceDisplay)
    display_source.image_file_uri = str(Path(test_path) / "stars.exr")
    display_source.set_pre_defined_color_space().set_color_space_adobergb()
    display_source.commit()

    scene_sources = p.scene_link.get().sources
    uniform_scene = next(item for item in scene_sources if item.name == "Uniform.LoadHydration")
    environment_scene = next(
        item for item in scene_sources if item.name == "Environment.LoadHydration"
    )
    display_scene = next(item for item in scene_sources if item.name == "Display.LoadHydration")

    loaded_uniform = SourceAmbientUniform(
        project=p,
        name=uniform_scene.name,
        source_instance=uniform_scene,
        default_parameters=None,
    )
    loaded_environment = SourceAmbientEnvironment(
        project=p,
        name=environment_scene.name,
        source_instance=environment_scene,
        default_parameters=None,
    )
    loaded_display = SourceDisplay(
        project=p,
        name=display_scene.name,
        source_instance=display_scene,
        default_parameters=None,
    )

    assert loaded_uniform._type is not None
    assert loaded_environment.color_space is not None
    assert loaded_display._type is not None

    uniform_source.delete()
    environment_source.delete()
    display_source.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_load_source_hydrates_userdefined_color_space_helpers(speos: Speos):
    """Ensure user-defined color space helpers are hydrated on source reconstruction."""
    p = Project(speos=speos)

    spectrum_file = str(Path(test_path) / "R04.spectrum")

    environment_source = p.create_source(
        name="Environment.UserDefined.LoadHydration",
        feature_type=SourceAmbientEnvironment,
    )
    environment_source.image_file_uri = str(Path(test_path) / "stars.exr")
    env_color_space = environment_source.set_userdefined_color_space()
    env_color_space.red_spectrum = spectrum_file
    env_color_space.green_spectrum = spectrum_file
    env_color_space.blue_spectrum = spectrum_file
    env_color_space.set_white_point_type_d50()
    environment_source.commit()

    display_source = p.create_source(
        name="Display.UserDefined.LoadHydration",
        feature_type=SourceDisplay,
    )
    display_source.image_file_uri = str(Path(test_path) / "stars.exr")
    display_color_space = display_source.set_userdefined_color_space()
    display_color_space.red_spectrum = spectrum_file
    display_color_space.green_spectrum = spectrum_file
    display_color_space.blue_spectrum = spectrum_file
    display_color_space.set_white_point_type_e()
    display_source.commit()

    scene_sources = p.scene_link.get().sources
    environment_scene = next(
        item for item in scene_sources if item.name == "Environment.UserDefined.LoadHydration"
    )
    display_scene = next(
        item for item in scene_sources if item.name == "Display.UserDefined.LoadHydration"
    )

    loaded_environment = SourceAmbientEnvironment(
        project=p,
        name=environment_scene.name,
        source_instance=environment_scene,
        default_parameters=None,
    )
    loaded_display = SourceDisplay(
        project=p,
        name=display_scene.name,
        source_instance=display_scene,
        default_parameters=None,
    )

    assert loaded_environment._source_template.ambient.environment_map.HasField(
        "user_defined_rgb_space"
    )
    assert loaded_environment.color_space is not None
    assert loaded_environment.set_userdefined_color_space().white_point_type == 1

    assert loaded_display._source_template.display.HasField("user_defined_rbg_space")
    assert loaded_display._type is not None
    assert loaded_display.set_userdefined_color_space().white_point_type == 3

    environment_source.delete()
    display_source.delete()


def test_commit_source(speos: Speos):
    """Test commit of source."""
    p = Project(speos=speos)

    # Create
    source1 = SourceRayFile(
        project=p, name="Ray-file.1", default_parameters=RayFileSourceParameters()
    )
    source1.ray_file_uri = Path(test_path) / "Rays.ray"
    assert source1.source_template_link is None
    assert len(p.scene_link.get().sources) == 0

    # Commit
    source1.commit()
    assert source1.source_template_link is not None
    assert source1.source_template_link.get().HasField("rayfile")
    assert len(p.scene_link.get().sources) == 1
    assert p.scene_link.get().sources[0] == source1._source_instance

    # Change only in local isn't committed
    source1.axis_system = [10, 10, 10, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert p.scene_link.get().sources[0] != source1._source_instance

    source1.delete()


def test_reset_source(speos: Speos):
    """Test reset of a source."""
    p = Project(speos=speos)

    # Create + commit
    source1 = p.create_source(name="1", feature_type=SourceRayFile)
    # source1 = SourceRayFile(project=p, name="1", default_parameters=RayFileSourceParameters())
    source1.ray_file_uri = Path(test_path) / "Rays.ray"
    # source1.set_ray_file_uri(uri=str(Path(test_path) / "Rays.ray"))
    source1.commit()
    assert source1.source_template_link is not None
    assert source1.source_template_link.get().HasField("rayfile")
    assert len(p.scene_link.get().sources) == 1
    assert p.scene_link.get().sources[0].HasField("rayfile_properties")

    # Change local data (on template and on instance)
    source1.flux.set_radiant()
    source1.flux.value = 3.5
    # source1.set_flux_radiant().value = 3.5  # template
    source1.set_exit_geometries().geometries = [
        GeoRef.from_native_link("TheBodyB/TheFaceB1")
    ]  # instance
    assert len(source1.set_exit_geometries().geometries) == 1
    assert source1.source_template_link.get().rayfile.HasField("flux_from_ray_file")
    assert source1._source_template.rayfile.HasField("radiant_flux")  # local template
    assert p.scene_link.get().sources[0].rayfile_properties.exit_geometries.geo_paths == []
    assert source1._source_instance.rayfile_properties.exit_geometries.geo_paths == [
        "TheBodyB/TheFaceB1"
    ]  # local instance

    # Ask for reset
    source1.reset()
    assert source1.source_template_link.get().rayfile.HasField("flux_from_ray_file")
    assert source1._source_template.rayfile.HasField("flux_from_ray_file")  # local template
    assert p.scene_link.get().sources[0].rayfile_properties.exit_geometries.geo_paths == []
    assert (
        source1._source_instance.rayfile_properties.exit_geometries.geo_paths == []
    )  # local instance

    source1.delete()


@pytest.mark.supported_speos_versions(min=251)
def test_luminaire_modify_after_reset(speos: Speos):
    """Test reset of luminaire source, and then modify."""
    p = Project(speos=speos)

    # Create + commit
    source = SourceLuminaire(
        project=p, name="Luminaire.1", default_parameters=LuminaireSourceParameters()
    )
    source.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    source.commit()
    source.flux.set_luminous()
    # source.set_flux_luminous()

    # Ask for reset
    source.reset()

    # Modify after a reset
    # Template
    assert source._source_template.luminaire.HasField("flux_from_intensity_file")
    new_default_parameters = LuminaireSourceParameters(
        flux_type=LuminousFluxParameters(value=900),
        spectrum_type=SpectrumType.warm_white_fluorescent,
        axis_system=[10, 10, 10, 1, 0, 0, 0, 1, 0, 0, 0, 1],
    )
    source = SourceLuminaire(
        project=p, name="Luminaire.2", default_parameters=new_default_parameters
    )
    assert source.flux.value == new_default_parameters.flux_type.value
    assert source.axis_system == new_default_parameters.axis_system
    assert (
        source._source_template.luminaire.luminous_flux.luminous_value
        == new_default_parameters.flux_type.value
    )
    assert (
        source._source_instance.luminaire_properties.axis_system
        == new_default_parameters.axis_system
    )

    source.flux.set_luminous()
    source.flux.value = 500
    # source.set_flux_luminous().value = 500
    assert source._source_template.luminaire.luminous_flux.luminous_value == 500

    # Intermediate class for spectrum
    assert source._spectrum._spectrum._spectrum.HasField("predefined")
    source.spectrum.set_blackbody()
    assert source._spectrum._spectrum._spectrum.HasField("blackbody")

    # Props
    assert source._source_instance.luminaire_properties.axis_system == [
        10,
        10,
        10,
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
    source.axis_system = [50, 20, 10, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert source._source_instance.luminaire_properties.axis_system == [
        50,
        20,
        10,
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

    source.delete()


@pytest.mark.supported_speos_versions(min=251)
def test_rayfile_modify_after_reset(speos: Speos):
    """Test reset of ray file source, and then modify."""
    p = Project(speos=speos)

    # Create + commit
    source = p.create_source(name="1", feature_type=SourceRayFile)
    source.ray_file_uri = Path(test_path) / "RaysWithoutSpectralData.RAY"
    source.spectrum.set_blackbody().temperature = 4000
    source.commit()
    source.flux.set_luminous()
    source.flux.value = 360

    # Ask for reset
    source.reset()

    # Modify after a reset
    # Template
    assert source._source_template.rayfile.HasField("flux_from_ray_file")
    new_default_parameters = RayFileSourceParameters(
        flux_type=LuminousFluxParameters(value=900),
        axis_system=[10, 10, 10, 1, 0, 0, 0, 1, 0, 0, 0, 1],
    )
    source = SourceRayFile(project=p, name="Luminaire.2", default_parameters=new_default_parameters)
    assert source.axis_system == new_default_parameters.axis_system
    assert source.flux.value == new_default_parameters.flux_type.value
    assert (
        source._source_instance.rayfile_properties.axis_system == new_default_parameters.axis_system
    )
    assert (
        source._source_template.rayfile.luminous_flux.luminous_value
        == new_default_parameters.flux_type.value
    )

    source.flux.set_luminous()
    source.flux.value = 500
    # source.set_flux_luminous().value = 500
    assert source._source_template.rayfile.luminous_flux.luminous_value == 500

    # Intermediate class for spectrum
    assert source._spectrum._spectrum._spectrum.HasField("monochromatic")
    source.spectrum.set_blackbody()
    assert source._spectrum._spectrum._spectrum.HasField("blackbody")

    # Props
    assert source._source_instance.rayfile_properties.axis_system == [
        10,
        10,
        10,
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
    source.axis_system = [50, 20, 10, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    assert source._source_instance.rayfile_properties.axis_system == [
        50,
        20,
        10,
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

    source.delete()


@pytest.mark.supported_speos_versions(min=251)
def test_surface_modify_after_reset(speos: Speos):
    """Test reset of surface source, and then modify."""
    p = Project(speos=speos)

    # Create + commit
    source = SourceSurface(
        project=p, name="Surface.2", default_parameters=SurfaceSourceParameters()
    )
    # source.set_flux_luminous()
    source.flux.set_luminous()
    source.set_spectrum_from_xmp_file()
    source.set_exitance_variable().xmp_file_uri = (
        Path(test_path) / "PROJECT.Direct-no-Ray.Irradiance Ray Spectral.xmp"
    )
    source.commit()

    # Ask for reset
    source.reset()

    # Modify after a reset
    # Template
    assert source._source_template.surface.luminous_flux.luminous_value == 683
    source.flux.set_luminous()
    source.flux.value = 500
    # source.set_flux_luminous().value = 500
    assert source._source_template.surface.luminous_flux.luminous_value == 500

    # Intermediate class for spectrum
    assert source._spectrum._spectrum._spectrum.HasField("monochromatic")
    source.spectrum.set_blackbody()
    assert source._spectrum._spectrum._spectrum.HasField("blackbody")

    # Intermediate class for intensity
    assert source._intensity._intensity_template.HasField("cos")
    source.intensity.set_gaussian()
    assert source._intensity._intensity_template.HasField("gaussian")

    # Intermediate class for exitance variable + Props
    assert source._source_instance.surface_properties.exitance_variable_properties.axis_plane == [
        0,
        0,
        0,
        1,
        0,
        0,
        0,
        1,
        0,
    ]
    source.set_exitance_variable().axis_plane = [50, 20, 10, 1, 0, 0, 0, 1, 0]
    assert source._source_instance.surface_properties.exitance_variable_properties.axis_plane == [
        50,
        20,
        10,
        1,
        0,
        0,
        0,
        1,
        0,
    ]

    source.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_thermic_modify_after_reset(speos: Speos):
    """Test reset of thermic source, and then modify."""
    p = Project(speos=speos)

    # Create + commit
    source = SourceThermic(
        project=p, name="Thermic.1", default_parameters=ThermicSourceParameters()
    )
    cos = source.intensity.set_cos()
    cos.n = 2
    cos.total_angle = 170
    tf = source.set_temperature_field()
    tf.temperature_field_uri = Path(test_path) / "Source.speos" / "Square.OPTTemperatureField"
    tf.sop.set_surface_mirror().reflectance = 25
    tf.axis_plane = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    source.commit()

    # Ask for reset
    source.reset()

    # Modify after a reset
    # Modify and check intermediate class for intensity
    assert source._intensity._intensity_template.cos.N == 2
    source.intensity.set_cos().n = 3
    assert source._intensity._intensity_template.cos.N == 3

    # Modify and check intermediate class for exitance: temperature field and sop
    assert source._source_template.thermic.temperature_field.temperature_field_uri == str(
        Path(test_path) / "Source.speos" / "Square.OPTTemperatureField"
    )
    tf_after_reset = source.set_temperature_field()
    tf_after_reset.temperature_field_uri = Path(test_path) / "FakePath" / "File.OPTTemperatureField"
    assert source._source_template.thermic.temperature_field.temperature_field_uri == str(
        Path(test_path) / "FakePath" / "File.OPTTemperatureField"
    )
    assert source._exitance_type._sop._sop_template.mirror.reflectance == 25
    tf_after_reset.sop.set_surface_mirror().reflectance = 50
    assert source._exitance_type._sop._sop_template.mirror.reflectance == 50

    # Modify and check instance properties
    assert source._source_instance.thermic_properties.temperature_field_properties.axis_plane == [
        0,
        0,
        0,
        1,
        0,
        0,
        0,
        1,
        0,
    ]
    tf_after_reset.axis_plane = [50, 50, 50, 1, 0, 0, 0, 0, -1]
    assert source._source_instance.thermic_properties.temperature_field_properties.axis_plane == [
        50,
        50,
        50,
        1,
        0,
        0,
        0,
        0,
        -1,
    ]

    # test now intermediate class for exitance: emissive faces
    # first commit with emissive faces

    # Need to create a body and face for emissive faces
    root_part = p.create_root_part()
    body_b = root_part.create_body(name="BodyB")
    face_1 = body_b.create_face(name="FaceB1")
    face_1.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_2 = body_b.create_face(name="FaceB2")
    face_2.vertices = [10, 10, 10, 11, 10, 10, 10, 11, 10]
    face_2.facets = [0, 1, 2]
    face_2.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    root_part.commit()

    op1 = p.create_optical_property(name="Material.1")
    op1.set_volume_none()
    op1.set_surface_mirror().reflectance = 50
    op1.geometries = [body_b]
    op1.commit()

    ef = source.set_emissive_faces()
    ef.temperature = 3000.0
    ef.geometries = [(face_1, False)]
    source.commit()

    # Ask for reset
    source.reset()

    # Modify after a reset
    # Modify and check intermediate class for exitance: emissive faces
    # template
    ef_after_reset = source.set_emissive_faces()
    assert source._source_template.thermic.emissives_faces.temperature == 3000.0
    ef_after_reset.temperature = 4500.0
    assert source._source_template.thermic.emissives_faces.temperature == 4500.0
    # instance
    gp0 = source._source_instance.thermic_properties.emissive_faces_properties.geo_paths[0]
    assert gp0.geo_path == "BodyB/FaceB1"
    assert not gp0.reverse_normal
    ef_after_reset.geometries = [(face_2, True)]
    gp0 = source._source_instance.thermic_properties.emissive_faces_properties.geo_paths[0]
    assert gp0.geo_path == "BodyB/FaceB2"
    assert gp0.reverse_normal


def test_delete_source(speos: Speos):
    """Test delete of source."""
    p = Project(speos=speos)

    # Create + commit
    source1 = p.create_source(name="1", feature_type=SourceRayFile)
    # source1 = SourceRayFile(project=p, name="1")
    source1.ray_file_uri = Path(test_path) / "Rays.ray"
    source1.commit()
    assert source1.source_template_link.get().HasField("rayfile")
    assert source1._source_template.HasField("rayfile")  # local
    assert len(p.scene_link.get().sources) == 1
    assert p.scene_link.get().sources[0].HasField("rayfile_properties")
    assert source1._source_instance.HasField("rayfile_properties")  # local

    # Delete
    source1.delete()
    assert source1._unique_id is None
    assert len(source1._source_instance.metadata) == 0

    assert source1.source_template_link is None
    assert source1._source_template.HasField("rayfile")  # local

    assert len(p.scene_link.get().sources) == 0
    assert source1._source_instance.HasField("rayfile_properties")  # local


def test_print_source(speos: Speos):
    """Test delete of source."""
    p = Project(speos=speos)

    root_part = p.create_root_part()
    body_b = root_part.create_body(name="BodyB")
    face_1 = body_b.create_face(name="FaceB1")
    face_1.vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    face_1.facets = [0, 1, 2]
    face_1.normals = [0, 0, 1, 0, 0, 1, 0, 0, 1]
    face_1.commit()
    root_part.commit()

    # LUMINAIRE - SPECTRUM
    # Create + commit
    # source = p.create_source(name="Luminaire.1")
    source = SourceLuminaire(
        project=p, name="Luminaire.1", default_parameters=LuminaireSourceParameters()
    )
    source.intensity_file_uri = Path(test_path) / "IES_C_DETECTOR.ies"
    source.commit()

    # Retrieve print
    str_before = str(source)

    # Modify : spectrum type
    # No commit
    source.spectrum.set_blackbody()

    # Check that print is not modified
    str_after = str(source)
    assert str_before == str_after
    source.delete()

    # RAYFILE - SPECTRUM
    # Create + commit
    # source = p.create_source(name="1")
    source = p.create_source(name="1", feature_type=SourceRayFile)
    source.ray_file_uri = Path(test_path) / "RaysWithoutSpectralData.RAY"
    source.spectrum
    source.commit()

    # Retrieve print
    str_before = str(source)

    # Modify : spectrum_from_ray_file
    # No commit
    source.set_spectrum_from_ray_file()

    # Check that print is not modified
    str_after = str(source)
    assert str_before == str_after
    source.delete()

    # SURFACE - SPECTRUM
    source = SourceSurface(
        project=p, name="Surface.1", default_parameters=SurfaceSourceParameters()
    )
    source.set_exitance_constant().geometries = [(GeoRef.from_native_link("BodyB"), False)]
    source.commit()

    # Retrieve print
    str_before = str(source)

    # Modify : spectrum_from_xmp_file
    # No commit
    source.set_spectrum_from_xmp_file()

    # Check that print is not modified
    str_after = str(source)
    assert str_before == str_after
    source.delete()


def test_get_source(speos: Speos, capsys):
    """Test get method of the source class."""
    p = Project(speos=speos)
    source1 = p.create_source(name="rayfile_source", feature_type=SourceRayFile)
    source2 = p.create_source(name="source2", feature_type=SourceLuminaire)
    source3 = p.create_source(name="source4", feature_type=SourceSurface)
    source4 = p.create_source(name="environment_source", feature_type=SourceAmbientEnvironment)
    # test when key exists
    name = source1.get(key="name")
    assert name == "rayfile_source"
    property_info = source2.get(key="axis_system")
    assert property_info is not None
    property_info = source3.get(key="geo_path")
    assert property_info == []
    property_info = source4.get(key="predefined_color_space")
    assert property_info is not None

    # test when key does not exist
    get_result1 = source1.get(key="geometry")
    stdout, stderr = capsys.readouterr()
    assert get_result1 is None
    assert "Used key: geometry not found in key list" in stdout
    get_result2 = source2.get(key="geometry")
    stdout, stderr = capsys.readouterr()
    assert get_result2 is None
    assert "Used key: geometry not found in key list" in stdout
    get_result3 = source3.get(key="geometry")
    stdout, stderr = capsys.readouterr()
    assert get_result3 is None
    assert "Used key: geometry not found in key list" in stdout
    get_result4 = source4.get(key="geometry")
    stdout, stderr = capsys.readouterr()
    assert get_result4 is None
    assert "Used key: geometry not found in key list" in stdout


@pytest.mark.supported_speos_versions(min=252)
def test_create_display_source_basic(speos: Speos):
    """Test basic Display Source."""
    p = Project(speos=speos)
    src = p.create_source(name="Display.1", feature_type=SourceDisplay)
    assert isinstance(src, SourceDisplay)
    assert src._source_template.HasField("display")
    assert src._source_instance.HasField("display_properties")

    src.image_file_uri = str(Path(test_path) / "stars.exr")
    src.luminance = 200.0
    src.set_pre_defined_color_space().set_color_space_adobergb()
    src.axis_system = [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    src.commit()

    tpl = src.source_template_link.get()
    assert tpl.display.image_file_uri != ""
    assert tpl.display.luminous_flux == pytest.approx(200.0)
    assert tpl.display.pre_defined_color_space.color_space_type == 1  # AdobeRGB

    src.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_display_userdefined_color_space_and_intensity_library(speos: Speos):
    """Test display source with userdefined colorspace."""
    p = Project(speos=speos)

    # Create Display with user-defined color space and intensity library via parameters
    display_params = DisplayParameters()
    udcs = UserDefinedColorSpaceParameters()
    udcs.red_spectrum_uri = str(
        Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "Red Spectrum.spectrum"
    )
    udcs.green_spectrum_uri = str(
        Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "Green Spectrum.spectrum"
    )
    udcs.blue_spectrum_uri = str(
        Path(test_path) / "LG_50M_Colorimetric_short.sv5" / "Blue Spectrum.spectrum"
    )
    udcs.white_point_type = UserDefinedWhitePointParameters()
    display_params.color_space_type = udcs

    # intensity library
    ilp = IntensityLibraryParameters()
    ilp.intensity_file_uri = str(Path(test_path) / "IES_C_DETECTOR.ies")
    display_params.intensity_type = ilp

    for i, point in enumerate(WhitePointType):
        display_params.color_space_type.white_point_type = point

        src = p.create_source(
            name=f"Display.UD.{i}", feature_type=SourceDisplay, parameters=display_params
        )
        assert isinstance(src, SourceDisplay)
        usr = src.set_userdefined_color_space()
        match point:
            case WhitePointType.d50:
                assert usr.white_point_type == 1
            case WhitePointType.c:
                assert usr.white_point_type == 0
            case WhitePointType.e:
                assert usr.white_point_type == 3
            case WhitePointType.d65:
                assert usr.white_point_type == 2
        src.delete()

    udcs.white_point_type = UserDefinedWhitePointParameters(x=0.33, y=0.33)
    display_params.color_space_type = udcs
    src = p.create_source(name="Display.1", feature_type=SourceDisplay, parameters=display_params)

    assert isinstance(src, SourceDisplay)
    # access and commit; color space and intensity should be committed and linked
    usr = src.set_userdefined_color_space()
    assert isinstance(usr.red_spectrum, dict)
    assert usr.white_point_type.white_point == pytest.approx([0.33, 0.33], abs=0.00001)
    src.intensity.set_library().intensity_file_uri = ilp.intensity_file_uri
    src.image_file_uri = str(Path(test_path) / "stars.exr")
    src.commit()

    tpl = src.source_template_link.get()
    assert tpl.display.user_defined_rbg_space.red_spectrum_guid != ""
    assert tpl.display.intensity_guid != ""

    # Verify intensity template type on server (library)
    intensity_obj = speos.client[tpl.display.intensity_guid]
    assert intensity_obj.get().HasField("library")

    src.delete()
    display_params.color_space_type = ColorSpaceType.adobe_rgb

    src = p.create_source(name="Display.2", feature_type=SourceDisplay, parameters=display_params)
    assert isinstance(src, SourceDisplay)
    assert src._source_template.display.pre_defined_color_space.color_space_type == 1  # AdobeRGB
    src.delete()


@pytest.mark.supported_speos_versions(min=252)
def test_load_display_source(speos: Speos):
    """Test display source with userdefined colorspace."""
    p = Project(
        speos=speos,
        path=Path(test_path) / "test_display_source.1.speos" / "test_display_source.1.speos",
    )

    for source in p.sources:
        match source._name:
            case "library_contrast50_srgb:430":
                assert isinstance(source, SourceDisplay)
                assert source._source_template.HasField("display")
                assert source._source_instance.HasField("display_properties")
                assert source.image_file_uri.endswith("pyspeos.png")
                assert source.luminance == 200.0
                assert source.contrast_ratio == 50.0
                assert source.x_start == -6
                assert source.x_end == 6
                assert source.y_start == -5
                assert source.y_end == 5
                assert isinstance(source.intensity.type, Intensity.Library)
                assert source._source_instance.display_properties.intensity_properties.HasField(
                    "library_properties"
                )
                assert source.intensity.type.intensity_file_uri.endswith(".ies")
                assert source._source_template.display.HasField("pre_defined_color_space")
                assert (
                    source._source_template.display.pre_defined_color_space.color_space_type == 0
                )  #
                assert source.axis_system == [-10, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
            case "lamber_infinite_srgb:55":
                assert isinstance(source, SourceDisplay)
                assert source._source_template.HasField("display")
                assert source._source_instance.HasField("display_properties")
                assert source.image_file_uri.endswith("pyspeos.png")
                assert source.luminance == 20.0
                assert source.contrast_ratio == 0
                assert source.x_start == -3
                assert source.x_end == 3
                assert source.y_start == -2.5
                assert source.y_end == 2.5
                assert isinstance(source.intensity.type, Intensity.Cos)
                assert source.intensity.type.n == 1
                assert source.intensity.type.total_angle == 180
                assert source._source_template.display.HasField("pre_defined_color_space")
                assert (
                    source._source_template.display.pre_defined_color_space.color_space_type == 1
                )  #
                assert source.axis_system == [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
            case "gausian_contrast500_udrgb:71":
                assert isinstance(source, SourceDisplay)
                assert source._source_template.HasField("display")
                assert source._source_instance.HasField("display_properties")
                assert source.image_file_uri.endswith("pyspeos.png")
                assert source.luminance == 200.0
                assert source.contrast_ratio == 500.0
                assert source.x_start == -6
                assert source.x_end == 6
                assert source.y_start == -5
                assert source.y_end == 5
                assert isinstance(source.intensity.type, Intensity.Gaussian)
                assert source.intensity.type.fwhm_angle_x == 30
                assert source.intensity.type.fwhm_angle_y == 30
                assert source.intensity.type.total_angle == 180
                assert source._source_template.display.HasField("user_defined_rbg_space")
                udcs = source.set_userdefined_color_space()
                assert udcs.red_spectrum["library"]["file_uri"].endswith(".spectrum")
                assert source._source_template.display.user_defined_rbg_space.HasField(
                    "user_defined_white_point"
                )
                assert udcs.white_point_type.white_point == pytest.approx(
                    [0.31271, 0.32902], abs=0.00001
                )
                assert source.axis_system == [10, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]


@pytest.mark.supported_speos_versions(min=252)
def test_load_uniform_ambient_source(speos: Speos):
    """Test loading ambient uniform sources from a SPEOS project."""
    p = Project(
        speos=speos,
        path=Path(test_path) / "Source.speos" / "SourceUniformTests.speos",
    )

    expected_sources = {
        "Default:235": {
            "mirrored_extent": False,
            "sun_direction": [0.0, 0.0, 1.0],
            "spectrum_type": "blackbody",
        },
        "Mirror_True:271": {
            "mirrored_extent": True,
            "sun_direction": [0.0, 0.0, 1.0],
            "spectrum_type": "blackbody",
        },
        "Active_Sun:348": {
            "mirrored_extent": True,
            "sun_direction": [0.0, 0.8660254037844363, 0.5],
            "spectrum_type": "blackbody",
        },
        "Active_Sun.1:485": {
            "mirrored_extent": True,
            "sun_direction": [0.0, 0.8660254037844363, 0.5],
            "spectrum_type": "library",
        },
    }

    assert len(p.sources) == len(expected_sources)

    for source in p.sources:
        assert source._name in expected_sources
        expected = expected_sources[source._name]

        assert isinstance(source, SourceAmbientUniform)

        # Public API checks
        assert source.luminance == 1000.0
        assert source.mirrored_extent is expected["mirrored_extent"]
        assert source.zenith_direction == [0.0, 1.0, 0.0]
        assert source.reverse_zenith_direction is False
        assert source.set_sun_manual().direction == pytest.approx(expected["sun_direction"])
        assert source.set_sun_manual().reverse_sun is False

        # Backend template/instance checks
        assert source._source_template.HasField("ambient")
        assert source._source_template.ambient.HasField("uniform_ambient")
        assert source._source_template.ambient.uniform_ambient.spectrum_guid != ""
        assert source._source_instance.HasField("ambient_properties")
        assert source._source_instance.ambient_properties.HasField("uniform_ambient_properties")
        assert source._source_instance.ambient_properties.uniform_ambient_properties.HasField(
            "manual_sun"
        )

        sun = source._source_instance.ambient_properties.uniform_ambient_properties.manual_sun
        assert sun.sun_direction == pytest.approx(expected["sun_direction"])
        assert sun.reverse_sun is False

        spectrum = speos.client[source._source_template.ambient.uniform_ambient.spectrum_guid].get()
        if expected["spectrum_type"] == "blackbody":
            assert spectrum.HasField("blackbody")
            assert spectrum.blackbody.temperature == 2856.0
        else:
            assert spectrum.HasField("library")
            assert spectrum.library.file_uri.endswith(".spectrum")


@pytest.mark.supported_speos_versions(min=252)
def test_load_cie_standard_overcast_source(speos: Speos):
    """Test loading ambient CIE Standard Overcast Sky sources from SPEOS file."""
    p = Project(
        speos=speos,
        path=Path(test_path) / "Source.speos" / "SourceCieStandardOvercastSkyTests.speos",
    )
    # Find sources using regex to match names with unique ID suffixes
    sources = p.find(
        name="CIE Standard Overcast.*",
        name_regex=True,
        feature_type=SourceAmbientCieStandardOvercastSky,
    )
    assert len(sources) >= 2

    # Find and verify first source (with blackbody spectrum)
    source1 = next((s for s in sources if "Overcast Sky.1" in s._name), None)
    assert source1 is not None
    assert isinstance(source1, SourceAmbientCieStandardOvercastSky)
    assert source1.zenith_direction == [0, 0, 1]
    assert source1.reverse_zenith_direction is False
    assert source1.luminance == 1000.0

    # Verify backend structure
    assert source1._source_template.HasField("ambient")
    assert source1._source_template.ambient.HasField("cie_overcast")
    assert source1._source_template.ambient.cie_overcast.spectrum_guid != ""
    assert source1._source_instance.HasField("ambient_properties")
    assert source1._source_instance.ambient_properties.HasField("cie_overcast_properties")

    # Check spectrum is blackbody
    spectrum1 = speos.client[source1._source_template.ambient.cie_overcast.spectrum_guid].get()
    assert spectrum1.HasField("blackbody")
    assert spectrum1.blackbody.temperature == 2856.0

    # Find and verify second source (with library spectrum)
    source2 = next((s for s in sources if "Overcast Sky.2" in s._name), None)
    assert source2 is not None
    assert isinstance(source2, SourceAmbientCieStandardOvercastSky)
    assert source2.zenith_direction == [0, 0, 1]
    assert source2.reverse_zenith_direction is False
    assert source2.luminance == 1000.0

    # Verify backend structure for source 2
    assert source2._source_template.HasField("ambient")
    assert source2._source_template.ambient.HasField("cie_overcast")
    assert source2._source_template.ambient.cie_overcast.spectrum_guid != ""
    assert source2._source_instance.HasField("ambient_properties")
    assert source2._source_instance.ambient_properties.HasField("cie_overcast_properties")

    # Check spectrum is library
    spectrum2 = speos.client[source2._source_template.ambient.cie_overcast.spectrum_guid].get()
    assert spectrum2.HasField("library")
    assert spectrum2.library.file_uri.endswith(".spectrum")


@pytest.mark.supported_speos_versions(min=261)
def test_source_timeline(speos: Speos):
    """Test source timeline."""
    # Import a speos file (timeline deactivated)
    p = Project(
        speos=speos, path=Path(test_path) / "TimelineExample.speos" / "TimelineExample.speos"
    )

    # Retrieve all sources and check that flux variation file are no set.
    # Then, set flux variation file and relative lag, and commit.
    # The, check that flux variation file and relative lag are correctly set on server
    i = 0
    for source_feat in p.find(name=".*", name_regex=True, feature_type=SourceSurface):
        source_feat: SourceSurface

        # check that no flux variation file is set, neither relative lag
        assert source_feat.flux_variation_file_uri is None
        assert source_feat.relative_lag is None

        # Set flux variation file
        source_feat.flux_variation_file_uri = (
            test_path / "TimelineExample.speos" / "flux_variation.json"
        )

        # Set relative lag
        source_feat.relative_lag = i * 10

        source_feat.commit()

        # Check data on server
        source_on_server: ProtoSourceTemplate = speos.client[
            source_feat.source_template_link.key
        ].get()
        assert source_on_server.HasField("surface")
        assert source_on_server.surface.HasField("timeline")
        assert source_on_server.surface.timeline.flux_variation_file_uri != ""
        assert source_on_server.surface.timeline.relative_lag == i * 10

        i = i + 1

    # Export simulation into .speos file (so that we load it after to check source timelines)
    simu_feat: SimulationInverse = p.find(
        name=".*", name_regex=True, feature_type=SimulationInverse
    )[0]
    simu_feat.stop_condition_passes_number = 5
    simu_feat.commit()
    simu_name = simu_feat._name
    path_for_export = Path(test_path) / "TimelineExample.speos" / "TimelineExample_exported"
    simu_feat.export(export_path=path_for_export)

    # Load exported file and check that timeline data are correctly loaded
    p2 = Project(
        speos=speos, path=path_for_export / (simu_name + ".speos") / (simu_name + ".speos")
    )

    # Retrieve all sources and check that flux variation file and relative lag are set.
    j = 0
    for source_feat in p2.find(name=".*", name_regex=True, feature_type=SourceSurface):
        source_feat: SourceSurface

        # check that flux variation file is set
        assert source_feat.flux_variation_file_uri is not None
        assert source_feat.flux_variation_file_uri != ""

        # check that relative lag is set
        assert source_feat.relative_lag == j * 10

        j = j + 1

    remove_file(str(path_for_export))
