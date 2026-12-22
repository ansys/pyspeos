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

"""Provides a way to gather Speos features."""

from __future__ import annotations

import copy
from pathlib import Path
import re
from typing import TYPE_CHECKING, List, Mapping, Optional, Union, overload
import uuid
import warnings

from google.protobuf.internal.containers import RepeatedScalarFieldContainer
import numpy as np

import ansys.speos.core.body as body
from ansys.speos.core.component import LightBox, LightBoxFileInstance, Texture3D
import ansys.speos.core.face as face
from ansys.speos.core.fast_transmission_gathering import FastTransmissionGathering
from ansys.speos.core.generic.general_methods import graphics_required
from ansys.speos.core.generic.parameters import (
    AmbientCieStandardGeneralSkyParameters,
    AmbientCieStandardOvercastSkyParameters,
    AmbientEnvironmentParameters,
    AmbientNaturalLightParameters,
    AmbientUniformParameters,
    AmbientUsStandardParameters,
    CameraSensorParameters,
    DirectSimulationParameters,
    DisplayParameters,
    EnergyDensity3DSensorParameters,
    HumanEyeSensorParameters,
    ImmersiveSensorParameters,
    IntensityXMPSensorParameters,
    InteractiveSimulationParameters,
    InverseSimulationParameters,
    Irradiance3DSensorParameters,
    IrradianceSensorParameters,
    LuminaireSourceParameters,
    ObserverSensorParameters,
    OptPropParameters,
    PolarIntensitySensorParameters,
    RadianceSensorParameters,
    RayFileSourceParameters,
    SurfaceSourceParameters,
    Texture3DParameters,
    ThermicSourceParameters,
    VirtualBSDFSimulationParameters,
)
from ansys.speos.core.generic.version_checker import server_version_checker
from ansys.speos.core.generic.visualization_methods import local2absolute
from ansys.speos.core.ground_plane import GroundPlane
from ansys.speos.core.kernel import SpeosClient
from ansys.speos.core.kernel.body import BodyLink
from ansys.speos.core.kernel.job import ProtoJob
from ansys.speos.core.kernel.part import ProtoPart
from ansys.speos.core.kernel.scene import ProtoScene
import ansys.speos.core.opt_prop as opt_prop
import ansys.speos.core.part as part
import ansys.speos.core.proto_message_utils as proto_message_utils
from ansys.speos.core.sensor import (
    BaseSensor,
    Sensor3DEnergyDensity,
    Sensor3DIrradiance,
    SensorCamera,
    SensorHumanEye,
    SensorImmersive,
    SensorIrradiance,
    SensorObserver,
    SensorPolarIntensity,
    SensorRadiance,
    SensorXMPIntensity,
)
from ansys.speos.core.simulation import (
    BaseSimulation,
    SimulationDirect,
    SimulationInteractive,
    SimulationInverse,
    SimulationVirtualBSDF,
)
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
from ansys.speos.core.speos import Speos

try:
    from ansys.speos.core.generic.general_methods import run_if_graphics_required

    run_if_graphics_required(warning=True)
except ImportError as err:  # pragma: no cover
    raise err

if TYPE_CHECKING:  # pragma: no cover
    from ansys.tools.visualization_interface import Plotter
    import pyvista as pv


class Project:
    """A project describes all Speos features.

    This includes optical properties, sources, sensors, simulations that user can fill in.
    Project provides functions to create new feature, find a feature.
    It can be created from empty or loaded from a specific file.

    Parameters
    ----------
    speos : Union[ansys.speos.core.speos.Speos, ansys.speos.core.kernel.client.SpeosClient]
        Speos session (connected to gRPC server).
    path : Optional[Union[str, Path,  ansys.speos.core.component.LightBoxFileInstance]] = None
        The project will be loaded from this speos file, gltf file or lightbox instance.
       By default, ``None``, means create from empty.
    context : Optional[str]
        For internal use only.

    Attributes
    ----------
    scene_link : ansys.speos.core.kernel.scene.SceneLink
        Link object for the scene in database.
    """

    def __init__(
        self,
        speos: Union[Speos, SpeosClient],
        path: Optional[Union[str, Path, LightBoxFileInstance]] = "",
        context: Optional[str] = None,
    ):
        match speos:
            case Speos():
                self.client = speos.client
            case SpeosClient():
                self.client = speos
            case _:
                raise TypeError(f"Incorrect type for speos: {type(speos)}")
        """Speos instance client."""
        self.scene_link = self.client.scenes().create()
        """Link object for the scene in database."""
        self._features = []
        self._loaded_jobs: dict[str, ProtoJob] = {}
        match path:
            case None | "":
                pass
            case str() | Path():
                loaded_job = self.scene_link.load_file(str(path))
                self._warn_if_job_load_is_unsupported(loaded_job)
                if loaded_job is not None:
                    self._loaded_jobs[loaded_job.simulation_path] = loaded_job
                self._fill_features(context=context)
            case LightBoxFileInstance():
                self.scene_link.load_file(file_uri=str(path.file), password=path.password)
                scene_data = self.scene_link.get()
                if scene_data.sources or scene_data.part_guid != "" or scene_data.materials:
                    self._fill_features(context=context)
            case _:
                raise TypeError(f"Unsupported path type: {type(path)}")

    def _warn_if_job_load_is_unsupported(self, job: Optional[ProtoJob]) -> None:
        """Warn when the server cannot return saved job properties."""
        if job is not None or server_version_checker.is_version_supported(2027, 1, 0):
            return
        scene_data = self.scene_link.get()
        if scene_data.simulations:
            warnings.warn(
                "Restoring saved simulation job properties requires Speos 2027 R1 or newer. "
                "This server did not return job properties; configure job options explicitly "
                "if needed.",
                stacklevel=2,
            )

    def remove_mesh_protection(self):
        """Remove mesh protection from the project loaded from *.speos file.

        But this removes all features unsupported by speos rpc server.
        """
        msg = self.scene_link.get()
        self.scene_link = self.client.scenes().create()
        self.scene_link.set(msg)
        self._features = []
        self._fill_features()

    # def list(self):
    #    """Return all feature key as a tree.
    #
    #    Can be used to list all features- Not yet implemented.
    #    """
    #    pass
    @property
    def root_part(self) -> Union[part.Part, None]:
        """Property of root part of the project.

        Returns
        -------
        Union[part.Part, None]
            Project's root part if exists, otherwise None.

        """
        for feature in self._features:
            if isinstance(feature, part.Part):
                return feature
        return None

    @property
    def components(self) -> List[Union[LightBox, Texture3D]]:
        """Property of components inside the project.

        Returns
        -------
        List[Union[ansys.speos.core.light_box.LightBox, ansys.speos.core.texture_3d.Texture3D]]
            List of component features.

        """
        comps = []
        for feature in self._features:
            if isinstance(feature, (LightBox, Texture3D)):
                comps.append(feature)
        return comps

    @property
    def optical_properties(self) -> List[opt_prop.OptProp]:
        """Property of optical properties inside the project.

        Returns
        -------
        List[ansys.speos.core.opt_prop.OptProp]
            List of optical properties features.

        """
        props = []
        for feature in self._features:
            if isinstance(feature, opt_prop.OptProp):
                props.append(feature)
            if isinstance(feature, LightBox):
                props.extend(feature.project.optical_properties)
        return props

    @property
    def sources(
        self,
    ) -> List[
        Union[
            SourceSurface,
            SourceLuminaire,
            SourceRayFile,
            SourceAmbientCieStandardOvercastSky,
            SourceAmbientNaturalLight,
            SourceAmbientUsStandard,
            SourceAmbientEnvironment,
            SourceAmbientUniform,
            SourceThermic,
        ]
    ]:
        """Property of project's sources inside.

        Returns
        -------
        List[Union[ansys.speos.core.source.SourceSurface, \
        ansys.speos.core.source.SourceLuminaire, \
        ansys.speos.core.source.SourceRayFile, \
        ansys.speos.core.source.SourceAmbientNaturalLight, \
        ansys.speos.core.source.SourceAmbientEnvironment, \
        ansys.speos.core.source.SourceAmbientUniform]]
            List of source features.

        """
        srs = []
        for feature in self._features:
            if isinstance(feature, BaseSource):
                srs.append(feature)
            if isinstance(feature, LightBox):
                srs.extend(feature.project.sources)
        return srs

    @property
    def sensors(
        self,
    ) -> List[
        Union[
            Sensor3DEnergyDensity,
            Sensor3DIrradiance,
            SensorCamera,
            SensorHumanEye,
            SensorImmersive,
            SensorIrradiance,
            SensorObserver,
            SensorPolarIntensity,
            SensorRadiance,
            SensorXMPIntensity,
        ]
    ]:
        """Property of project's sensors inside.

        Returns
        -------
        List[Union[ansys.speos.core.sensor.Sensor3DEnergyDensity, \
        ansys.speos.core.sensor.Sensor3DIrradiance, \
        ansys.speos.core.sensor.SensorCamera, \
        ansys.speos.core.sensor.SensorHumanEye, \
        ansys.speos.core.sensor.SensorImmersive, \
        ansys.speos.core.sensor.SensorIrradiance, \
        ansys.speos.core.sensor.SensorObserver, \
        ansys.speos.core.sensor.SensorPolarIntensity, \
        ansys.speos.core.sensor.SensorRadiance, \
        ansys.speos.core.sensor.SensorXMPIntensity]]
            List of sensor features.

        """
        ssrs = []
        for feature in self._features:
            if isinstance(feature, BaseSensor):
                ssrs.append(feature)
        return ssrs

    @property
    def simulations(
        self,
    ) -> List[
        Union[SimulationDirect, SimulationInteractive, SimulationInverse, SimulationVirtualBSDF]
    ]:
        """Property of project's simulations inside.

        Returns
        -------
        List[Union[ansys.speos.core.simulation.SimulationDirect, \
        ansys.speos.core.simulation.SimulationInteractive, \
        ansys.speos.core.simulation.SimulationInverse, \
        ansys.speos.core.simulation.SimulationVirtualBSDF]]
            List of simulation features.

        """
        sims = []
        for feature in self._features:
            if isinstance(feature, BaseSimulation):
                sims.append(feature)
        return sims

    def create_optical_property(
        self,
        name: str,
        description: str = "",
        metadata: Optional[Mapping[str, str]] = None,
        parameters: Optional[OptPropParameters] = None,
    ) -> opt_prop.OptProp:
        """Create a new Optical Property feature.

        Parameters
        ----------
        name : str
            Name of the feature.
        description : str
            Description of the feature.
            By default, ``""``.
        metadata : Optional[Mapping[str, str]]
            Metadata of the feature.
            By default, ``{}``.
        parameters : Optional[ansys.speos.core.generic.parameters.OptPropParameters]
             Allows to provide parameters to overwrite default parameters.


        Returns
        -------
        ansys.speos.core.opt_prop.OptProp
            OptProp feature.
        """
        existing_features = self.find(name=name)
        if len(existing_features) != 0:
            msg = "Feature {}: {} has a conflict name with an existing feature.".format(
                opt_prop.OptProp, name
            )
            raise ValueError(msg)

        if metadata is None:
            metadata = {}
        if parameters:
            if not isinstance(parameters, OptPropParameters):
                raise TypeError(
                    f"Incorrect parameter dataclass provided "
                    f"{str(type(parameters))} instead of OptPropParameters"
                )

            feature = opt_prop.OptProp(
                project=self,
                name=name,
                description=description,
                metadata=metadata,
                default_parameters=parameters,
            )
        else:
            feature = opt_prop.OptProp(
                project=self,
                name=name,
                description=description,
                metadata=metadata,
                default_parameters=OptPropParameters(),
            )
        self._features.append(feature)
        return feature

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceSurface] = ...,
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[SurfaceSourceParameters] = ...,
    ) -> SourceSurface: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceRayFile],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[RayFileSourceParameters] = ...,
    ) -> SourceRayFile: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceLuminaire],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[LuminaireSourceParameters] = ...,
    ) -> SourceLuminaire: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceThermic],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[ThermicSourceParameters] = ...,
    ) -> SourceThermic: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceAmbientCieStandardOvercastSky],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[AmbientCieStandardOvercastSkyParameters] = ...,
    ) -> SourceAmbientCieStandardOvercastSky: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceAmbientNaturalLight],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[AmbientNaturalLightParameters] = ...,
    ) -> SourceAmbientNaturalLight: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceAmbientUsStandard],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[AmbientUsStandardParameters] = ...,
    ) -> SourceAmbientUsStandard: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceAmbientEnvironment],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[AmbientEnvironmentParameters] = ...,
    ) -> SourceAmbientEnvironment: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceAmbientUniform],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[AmbientUniformParameters] = ...,
    ) -> SourceAmbientUniform: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceAmbientCieStandardGeneralSky],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[AmbientCieStandardGeneralSkyParameters] = ...,
    ) -> SourceAmbientCieStandardGeneralSky: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        *,
        feature_type: type[SourceDisplay],
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[DisplayParameters] = ...,
    ) -> SourceDisplay: ...

    @overload
    def create_source(
        self,
        name: str,
        description: str = ...,
        feature_type: type = ...,
        metadata: Optional[Mapping[str, str]] = ...,
        parameters: Optional[
            Union[
                LuminaireSourceParameters,
                SurfaceSourceParameters,
                RayFileSourceParameters,
                ThermicSourceParameters,
                AmbientCieStandardOvercastSkyParameters,
                AmbientNaturalLightParameters,
                AmbientUsStandardParameters,
                AmbientEnvironmentParameters,
                AmbientUniformParameters,
                AmbientCieStandardGeneralSkyParameters,
                DisplayParameters,
            ]
        ] = ...,
    ) -> Union[
        SourceSurface,
        SourceRayFile,
        SourceLuminaire,
        SourceAmbientCieStandardOvercastSky,
        SourceAmbientNaturalLight,
        SourceAmbientUsStandard,
        SourceAmbientEnvironment,
        SourceAmbientUniform,
        SourceAmbientCieStandardGeneralSky,
        SourceDisplay,
        SourceThermic,
    ]: ...

    def create_source(
        self,
        name: str,
        description: str = "",
        feature_type: type = SourceSurface,
        metadata: Optional[Mapping[str, str]] = None,
        parameters: Optional[
            Union[
                LuminaireSourceParameters,
                SurfaceSourceParameters,
                RayFileSourceParameters,
                ThermicSourceParameters,
                AmbientCieStandardOvercastSkyParameters,
                AmbientNaturalLightParameters,
                AmbientUsStandardParameters,
                AmbientEnvironmentParameters,
                AmbientUniformParameters,
                AmbientCieStandardGeneralSkyParameters,
                DisplayParameters,
            ]
        ] = None,
    ) -> Union[
        SourceSurface,
        SourceRayFile,
        SourceLuminaire,
        SourceAmbientCieStandardOvercastSky,
        SourceAmbientNaturalLight,
        SourceAmbientUsStandard,
        SourceAmbientEnvironment,
        SourceAmbientUniform,
        SourceAmbientCieStandardGeneralSky,
        SourceDisplay,
        SourceThermic,
    ]:
        """Create a new Source feature.

        Parameters
        ----------
        name : str
            Name of the feature.
        description : str
            Description of the feature.
            By default, ``""``.
        feature_type: type
            Source type to be created.
            By default, ``ansys.speos.core.source.SourceSurface``.
            Allowed types:
            Union[ansys.speos.core.source.SourceSurface, ansys.speos.core.source.SourceRayFile, \
            ansys.speos.core.source.SourceLuminaire, \
            ansys.speos.core.source.SourceAmbientNaturalLight, \
            ansys.speos.core.source.SourceAmbientUsStandard, \
            ansys.speos.core.source.SourceAmbientEnvironment, \
             ansys.speos.core.source.SourceAmbientUniform, \
            ansys.speos.core.source.SourceDisplay, \
            ansys.speos.core.source.SourceThermic].
        metadata : Optional[Mapping[str, str]]
            Metadata of the feature.
            By default, ``{}``.
        parameters : Optional[Union[\
        ansys.speos.core.generic.parameters.LuminaireSourceParameters,\
        ansys.speos.core.generic.parameters.SurfaceSourceParameters,\
        ansys.speos.core.generic.parameters.RayFileSourceParameters,\
        ansys.speos.core.generic.parameters.ThermicSourceParameters, \
        ansys.speos.core.generic.parameters.AmbientNaturalLightParameters,\
        ansys.speos.core.generic.parameters.AmbientUsStandardParameters,\
        ansys.speos.core.generic.parameters.AmbientEnvironmentParameters,\
        ansys.speos.core.generic.parameters.AmbientUniformParameters,\
        ansys.speos.core.generic.parameters.DisplayParamaters]]
            Allows to provide parameters to overwrite default parameters.

        Returns
        -------
        Union[ansys.speos.core.source.SourceSurface,\
        ansys.speos.core.source.SourceRayFile,\
        ansys.speos.core.source.SourceLuminaire,\
        ansys.speos.core.source.SourceAmbientNaturalLight,\
        ansys.speos.core.source.SourceAmbientUsStandard,\
        ansys.speos.core.source.SourceAmbientEnvironment,\
        ansys.speos.core.source.SourceAmbientUniform,\
        ansys.speos.core.source.SourceDisplay, \
        ansys.speos.core.source.SourceThermic]
            Source class instance.

        Notes
        -----
        Static type checkers infer the return type from ``feature_type``. For example,
        ``create_source(name="Lum", feature_type=SourceLuminaire)`` is typed as
        :class:`~ansys.speos.core.source.SourceLuminaire`. If ``feature_type`` is passed
        positionally or as a variable of type ``type``, the union above is returned.
        """
        if metadata is None:
            metadata = {}

        existing_features = self.find(name=name)
        if len(existing_features) != 0:
            msg = "Feature {}: {} has a conflict name with an existing feature.".format(
                feature_type, name
            )
            raise ValueError(msg)
        feature = None
        match feature_type.__name__:
            case "SourceSurface":
                if parameters is None:
                    parameters = SurfaceSourceParameters()
                elif not isinstance(parameters, SurfaceSourceParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of SurfaceSourceParameters"
                    )
                feature = SourceSurface(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceRayFile":
                if parameters is None:
                    parameters = RayFileSourceParameters()
                elif not isinstance(parameters, RayFileSourceParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of RayFileSourceParameters"
                    )
                feature = SourceRayFile(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceLuminaire":
                if parameters is None:
                    parameters = LuminaireSourceParameters()
                elif not isinstance(parameters, LuminaireSourceParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of LuminaireSourceParameters"
                    )
                feature = SourceLuminaire(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceDisplay":
                if parameters is None:
                    parameters = DisplayParameters()
                elif not isinstance(parameters, DisplayParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of DisplayParameters"
                    )
                feature = SourceDisplay(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceAmbientNaturalLight":
                if parameters is None:
                    parameters = AmbientNaturalLightParameters()
                elif not isinstance(parameters, AmbientNaturalLightParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of AmbientNaturalLightParameters"
                    )
                feature = SourceAmbientNaturalLight(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceAmbientEnvironment":
                if parameters is None:
                    parameters = AmbientEnvironmentParameters()
                elif not isinstance(parameters, AmbientEnvironmentParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of AmbientEnvironmentParameters"
                    )
                feature = SourceAmbientEnvironment(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceAmbientUsStandard":
                if parameters is None:
                    parameters = AmbientUsStandardParameters()
                elif not isinstance(parameters, AmbientUsStandardParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of AmbientUsStandardParameters"
                    )
                feature = SourceAmbientUsStandard(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceAmbientUniform":
                if parameters is None:
                    parameters = AmbientUniformParameters()
                elif not isinstance(parameters, AmbientUniformParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of AmbientUniformParameters"
                    )
                feature = SourceAmbientUniform(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceAmbientCieStandardOvercastSky":
                if parameters is None:
                    parameters = AmbientCieStandardOvercastSkyParameters()
                elif not isinstance(parameters, AmbientCieStandardOvercastSkyParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of "
                        f"AmbientCieStandardOvercastSkyParameters"
                    )
                feature = SourceAmbientCieStandardOvercastSky(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceAmbientCieStandardGeneralSky":
                if parameters is None:
                    parameters = AmbientCieStandardGeneralSkyParameters()
                elif not isinstance(parameters, AmbientCieStandardGeneralSkyParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of AmbientCieStandardGeneralSkyParameters"
                    )
                feature = SourceAmbientCieStandardGeneralSky(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SourceThermic":
                if parameters is None:
                    parameters = ThermicSourceParameters()
                elif not isinstance(parameters, ThermicSourceParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of ThermicSourceParameters"
                    )
                feature = SourceThermic(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case _:
                msg = "Requested feature {} does not exist in supported list {}".format(
                    feature_type,
                    [
                        SourceSurface,
                        SourceLuminaire,
                        SourceRayFile,
                        SourceAmbientCieStandardOvercastSky,
                        SourceAmbientNaturalLight,
                        SourceAmbientUsStandard,
                        SourceAmbientEnvironment,
                        SourceAmbientUniform,
                        SourceAmbientCieStandardGeneralSky,
                        SourceDisplay,
                        SourceThermic,
                    ],
                )
                raise TypeError(msg)
        self._features.append(feature)
        return feature

    def create_simulation(
        self,
        name: str,
        description: str = "",
        feature_type: type = SimulationDirect,
        metadata: Optional[Mapping[str, str]] = None,
        parameters: Optional[
            Union[
                DirectSimulationParameters,
                InteractiveSimulationParameters,
                InverseSimulationParameters,
                VirtualBSDFSimulationParameters,
            ]
        ] = None,
    ) -> Union[SimulationDirect, SimulationInteractive, SimulationInverse, SimulationVirtualBSDF]:
        """Create a new Simulation feature.

        Parameters
        ----------
        name : str
            Name of the feature.
        description : str
            Description of the feature.
            By default, ``""``.
        feature_type: type
            Simulation type to be created.
            By default, ``ansys.speos.core.simulation.SimulationDirect``.
            Allowed types: Union[ansys.speos.core.simulation.SimulationDirect, \
            ansys.speos.core.simulation.SimulationInteractive, \
            ansys.speos.core.simulation.SimulationInverse].
        metadata : Optional[Mapping[str, str]]
            Metadata of the feature.
            By default, ``{}``.

        Returns
        -------
        Union[ansys.speos.core.simulation.SimulationDirect,\
        ansys.speos.core.simulation.SimulationInteractive,\
        ansys.speos.core.simulation.SimulationInverse, \
        ansys.speos.core.simulation.SimulationVirtualBSDF]
            Simulation class instance
        """
        if metadata is None:
            metadata = {}

        existing_features = self.find(name=name)
        if len(existing_features) != 0:
            msg = "Feature {}: {} has a conflict name with an existing feature.".format(
                feature_type, name
            )
            raise ValueError(msg)
        feature = None
        match feature_type.__name__:
            case "SimulationDirect":
                if parameters is None:
                    parameters = DirectSimulationParameters()
                elif not isinstance(parameters, DirectSimulationParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of DirectSimulationParameters"
                    )
                feature = SimulationDirect(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SimulationInverse":
                if parameters is None:
                    parameters = InverseSimulationParameters()
                elif not isinstance(parameters, InverseSimulationParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of InverseSimulationParameters"
                    )
                feature = SimulationInverse(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SimulationInteractive":
                if parameters is None:
                    parameters = InteractiveSimulationParameters()
                elif not isinstance(parameters, InteractiveSimulationParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of InteractiveSimulationParameters"
                    )
                feature = SimulationInteractive(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SimulationVirtualBSDF":
                # Here we are using the fact that VBB simu appeared in same release as
                # texture feature.
                # Because at that time it was not possible to check the version of the server.
                if not self.client.scenes()._is_texture_available:
                    raise NotImplementedError(
                        "SimulationVirtualBSDF is not supported in the current server version.\
                            It needs a Speos Version of 25 R2 SP1 or higher."
                    )

                if parameters is None:
                    parameters = VirtualBSDFSimulationParameters()
                elif not isinstance(parameters, VirtualBSDFSimulationParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of VirtualBSDFSimulationParameters"
                    )
                feature = SimulationVirtualBSDF(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case _:
                msg = "Requested feature {} does not exist in supported list {}".format(
                    feature_type,
                    [
                        SimulationDirect,
                        SimulationInverse,
                        SimulationInteractive,
                        SimulationVirtualBSDF,
                    ],
                )
                raise TypeError(msg)
        self._features.append(feature)
        return feature

    def create_sensor(
        self,
        name: str,
        description: str = "",
        feature_type: type = SensorIrradiance,
        metadata: Optional[Mapping[str, str]] = None,
        parameters: Optional[
            Union[
                IrradianceSensorParameters,
                RadianceSensorParameters,
                CameraSensorParameters,
                Irradiance3DSensorParameters,
                IntensityXMPSensorParameters,
                ImmersiveSensorParameters,
                ObserverSensorParameters,
                PolarIntensitySensorParameters,
                HumanEyeSensorParameters,
                EnergyDensity3DSensorParameters,
            ]
        ] = None,
    ) -> Union[
        SensorCamera,
        SensorRadiance,
        SensorIrradiance,
        Sensor3DIrradiance,
        SensorXMPIntensity,
        SensorImmersive,
        SensorObserver,
        SensorPolarIntensity,
        SensorHumanEye,
        Sensor3DEnergyDensity,
    ]:
        """Create a new Sensor feature.

        Parameters
        ----------
        name : str
            Name of the feature.
        description : str
            Description of the feature.
            By default, ``""``.
        feature_type: type
            Sensor type to be created.
            By default, ``ansys.speos.core.sensor.SensorIrradiance``.
            Allowed types: Union[ansys.speos.core.sensor.SensorCamera,\
            ansys.speos.core.sensor.SensorRadiance, \
            ansys.speos.core.sensor.SensorIrradiance, \
            ansys.speos.core.sensor.Sensor3DIrradiance, \
            ansys.speos.core.sensor.SensorXMPIntensity, \
            ansys.speos.core.sensor.SensorObserver, \
            ansys.speos.core.sensor.SensorImmersive, \
            ansys.speos.core.sensor.SensorPolarIntensity, \
            ansys.speos.core.sensor.SensorHumanEye,].
        metadata : Optional[Mapping[str, str]]
            Metadata of the feature.
            By default, ``{}``.
        parameters :  Optional[Union[\
        ansys.speos.core.generic.parameters.IrradianceSensorParameters,\
        ansys.speos.core.generic.parameters.RadianceSensorParameters,\
        ansys.speos.core.generic.parameters.CameraSensorParameters,\
        ansys.speos.core.generic.parameters.Irradiance3DSensorParameters,\
        ansys.speos.core.generic.parameters.IntensityXMPSensorParameters,\
        ansys.speos.core.generic.parameters.ImmersiveSensorParameters,\
        ansys.speos.core.generic.parameters.ObserverSensorParameters,\
        ansys.speos.core.generic.parameters.PolarIntensitySensorParameters,\
        ansys.speos.core.generic.parameters.HumanEyeSensorParameters,\
        ansys.speos.core.generic.parameters.EnergyDensity3DSensorParameters]]

            Allows to provide parameters to overwrite default parameters

        Returns
        -------
        Union[ansys.speos.core.sensor.SensorCamera,\
        ansys.speos.core.sensor.SensorRadiance, ansys.speos.core.sensor.SensorIrradiance, \
        ansys.speos.core.sensor.Sensor3DIrradiance, ansys.speos.core.sensor.SensorXMPIntensity, \
        ansys.speos.core.sensor.SensorImmersive, ansys.speos.core.sensor.SensorPolarIntensity, \
        ansys.speos.core.sensor.SensorObserver, ansys.speos.core.sensor.SensorHumanEye, \
        ansys.speos.core.sensor.Sensor3DEnergyDensity]
            Sensor class instance.
        """
        if metadata is None:
            metadata = {}

        existing_features = self.find(name=name)
        if len(existing_features) != 0:
            msg = "Feature {}: {} has a conflict name with an existing feature.".format(
                feature_type, name
            )
            raise ValueError(msg)
        feature = None
        match feature_type.__name__:
            case "SensorIrradiance":
                if parameters is None:
                    parameters = IrradianceSensorParameters()
                elif not isinstance(parameters, IrradianceSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of IrradianceSensorParameters"
                    )
                feature = SensorIrradiance(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SensorXMPIntensity":
                if parameters is None:
                    parameters = IntensityXMPSensorParameters()
                elif not isinstance(parameters, IntensityXMPSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of IntensityXMPSensorParameters"
                    )
                feature = SensorXMPIntensity(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SensorRadiance":
                if parameters is None:
                    parameters = RadianceSensorParameters()
                elif not isinstance(parameters, RadianceSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of RadianceSensorParameters"
                    )
                feature = SensorRadiance(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SensorCamera":
                if parameters is None:
                    parameters = CameraSensorParameters()
                elif not isinstance(parameters, CameraSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of CameraSensorParameters"
                    )
                feature = SensorCamera(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "Sensor3DIrradiance":
                if parameters is None:
                    parameters = Irradiance3DSensorParameters()
                elif not isinstance(parameters, Irradiance3DSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of Irradiance3DSensorParameters"
                    )
                feature = Sensor3DIrradiance(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SensorImmersive":
                if parameters is None:
                    parameters = ImmersiveSensorParameters()
                elif not isinstance(parameters, ImmersiveSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of ImmersiveSensorParameters"
                    )
                feature = SensorImmersive(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SensorObserver":
                if parameters is None:
                    parameters = ObserverSensorParameters()
                elif not isinstance(parameters, ObserverSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of ObserverSensorParameters"
                    )
                feature = SensorObserver(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "Sensor3DEnergyDensity":
                if parameters is None:
                    parameters = EnergyDensity3DSensorParameters()
                elif not isinstance(parameters, EnergyDensity3DSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of EnergyDensity3DSensorParameters"
                    )
                feature = Sensor3DEnergyDensity(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SensorPolarIntensity":
                if parameters is None:
                    parameters = PolarIntensitySensorParameters()
                elif not isinstance(parameters, PolarIntensitySensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of PolarIntensitySensorParameters"
                    )
                feature = SensorPolarIntensity(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case "SensorHumanEye":
                if parameters is None:
                    parameters = HumanEyeSensorParameters()
                elif not isinstance(parameters, HumanEyeSensorParameters):
                    raise TypeError(
                        f"Incorrect parameter dataclass provided "
                        f"{str(type(parameters))} instead of HumanEyeSensorParameters"
                    )
                feature = SensorHumanEye(
                    project=self,
                    name=name,
                    description=description,
                    metadata=metadata,
                    default_parameters=parameters,
                )
            case _:
                msg = "Requested feature {} does not exist in supported list {}".format(
                    feature_type,
                    [
                        SensorIrradiance,
                        SensorRadiance,
                        SensorCamera,
                        Sensor3DIrradiance,
                        SensorXMPIntensity,
                        SensorImmersive,
                        SensorObserver,
                        SensorPolarIntensity,
                        Sensor3DEnergyDensity,
                        SensorHumanEye,
                    ],
                )
                raise TypeError(msg)
        self._features.append(feature)
        return feature

    def create_root_part(
        self,
        description: str = "",
        metadata: Optional[Mapping[str, str]] = None,
    ) -> part.Part:
        """Create the project root part feature.

        If a root part is already created in the project, it is returned.

        Parameters
        ----------
        description : str
            Description of the feature.
            By default, ``""``.
        metadata : Optional[Mapping[str, str]]
            Metadata of the feature.
            By default, ``{}``.

        Returns
        -------
        ansys.speos.core.part.Part
            Part feature.
        """
        if metadata is None:
            metadata = {}

        name = "RootPart"
        existing_rp = self.find(name="", feature_type=part.Part)
        if existing_rp:
            return existing_rp[0]

        feature = part.Part(project=self, name=name, description=description, metadata=metadata)
        self._features.append(feature)
        return feature

    def create_ground_plane(self) -> GroundPlane:
        """Create ground plane feature.

        Only one ground plane per project.
        Only usable when there is at least one Ambient Environment Source in the project.

        Returns
        -------
        ansys.speos.core.ground_plane.GroundPlane
            Ground plane feature.
        """
        existing_features = self.find(name="", feature_type=GroundPlane)
        if len(existing_features) != 0:
            return existing_features[0]

        feature = GroundPlane(project=self)
        self._features.append(feature)
        return feature

    def create_fast_transmission_gathering(
        self,
    ) -> FastTransmissionGathering:
        """Create the fast transmission gathering feature.

        Only one fast transmission gathering feature per project. If the feature already
        exists in the project, it is returned.

        Returns
        -------
        ansys.speos.core.fast_transmission_gathering.FastTransmissionGathering
            Fast transmission gathering feature.
        """
        existing_features = self.find(name="", feature_type=FastTransmissionGathering)
        if len(existing_features) != 0:
            feature = existing_features[0]
        else:
            feature = FastTransmissionGathering(project=self)
            self._features.append(feature)

        return feature

    def create_lightbox(
        self,
        name: str,
        lightbox: Optional[LightBoxFileInstance] = None,
    ) -> LightBox:
        """Create lightbox import features.

        Parameters
        ----------
        name: str
            name of the lightbox import
        lightbox: Optional[ansys.speos.core.component.LightBoxFileInstance] = None
            LightBoxFileInstance (file path, password, and axis_system) to import.
            If None, an empty lightbox will be created.

        Returns
        -------
        ansys.speos.core.component.LightBox
            Lightbox feature.
        """
        existing_features = self.find(name=name)
        if len(existing_features) != 0:
            msg = "Lightbox: {} has a conflict name with an existing feature.".format(name)
            raise ValueError(msg)
        feature = LightBox(
            parent_project=self,
            name=name,
            instance=lightbox,
        )
        self._features.append(feature)
        return feature

    def create_3d_texture(
        self,
        name: str,
        description: str = "",
        metadata: Optional[Mapping[str, str]] = None,
        parameters: Optional[Texture3DParameters] = None,
    ) -> Texture3D:
        """Create a new 3D texture feature.

        A 3D texture repeats a pattern body on a support body of the project geometry,
        following a 3D mapping file.

        Parameters
        ----------
        name : str
            Name of the feature.
        description : str
            Description of the feature.
            By default, ``""``.
        metadata : Optional[Mapping[str, str]]
            Metadata of the feature.
            By default, ``{}``.
        parameters : Optional[ansys.speos.core.generic.parameters.Texture3DParameters]
            Allows to provide parameters to overwrite default parameters.

        Returns
        -------
        ansys.speos.core.component.Texture3D
            3D texture feature.

        Notes
        -----
        The 3D texture feature requires a Speos server of version 2027 R1 or higher.
        """
        existing_features = self.find(name=name)
        if len(existing_features) != 0:
            msg = "Feature {}: {} has a conflict name with an existing feature.".format(
                Texture3D, name
            )
            raise ValueError(msg)

        feature = Texture3D(
            project=self,
            name=name,
            description=description,
            metadata=metadata,
            default_parameters=parameters,
        )
        self._features.append(feature)
        return feature

    def find(
        self,
        name: str,
        name_regex: bool = False,
        feature_type: Optional[type] = None,
    ) -> List[
        Union[
            opt_prop.OptProp,
            SourceSurface,
            SourceLuminaire,
            SourceRayFile,
            SourceThermic,
            SourceAmbientCieStandardOvercastSky,
            SourceAmbientNaturalLight,
            SourceAmbientEnvironment,
            SourceAmbientUniform,
            SensorIrradiance,
            SensorRadiance,
            SensorCamera,
            Sensor3DIrradiance,
            SensorXMPIntensity,
            SensorPolarIntensity,
            Sensor3DEnergyDensity,
            SimulationDirect,
            SimulationInverse,
            SimulationInteractive,
            SimulationVirtualBSDF,
            LightBox,
            Texture3D,
            part.Part,
            body.Body,
            face.Face,
            part.Part.SubPart,
            GroundPlane,
            FastTransmissionGathering,
        ]
    ]:
        """Find feature(s) by name (possibility to use regex) and by feature type.

        Parameters
        ----------
        name : str
            Name of the feature.
        name_regex : bool
            Allows to use regex for name parameter.
            By default, ``False``, means that regex is not used for name parameter.
        feature_type : type
            Type of the wanted features.
            Mandatory to fill for geometry features.
            By default, ``None``, means that all features will be considered
            (except geometry features).

        Returns
        -------
        List[Union[ansys.speos.core.opt_prop.OptProp, ansys.speos.core.source.SourceSurface, \
        ansys.speos.core.source.SourceRayFile, ansys.speos.core.source.SourceThermic, \
        ansys.speos.core.source.SourceLuminaire, \
        ansys.speos.core.source.SourceAmbientEnvironment, \
        ansys.speos.core.source.SourceAmbientNaturalLight, \
        ansys.speos.core.source.SourceAmbientUniform, \
        ansys.speos.core.sensor.SensorCamera, \
        ansys.speos.core.sensor.SensorRadiance, ansys.speos.core.sensor.SensorIrradiance, \
        ansys.speos.core.sensor.Sensor3DIrradiance, ansys.speos.core.sensor.SensorXMPIntensity, \
        ansys.speos.core.sensor.SensorPolarIntensity, \
        ansys.speos.core.sensor.Sensor3DEnergyDensity, \
        ansys.speos.core.simulation.SimulationVirtualBSDF, \
        ansys.speos.core.simulation.SimulationDirect, \
        ansys.speos.core.simulation.SimulationInteractive, \
        ansys.speos.core.simulation.SimulationInverse, \
        ansys.speos.core.component.LightBox, \
        ansys.speos.core.component.Texture3D, \
        ansys.speos.core.part.Part, \
        ansys.speos.core.body.Body, \
        ansys.speos.core.face.Face, ansys.speos.core.part.Part.SubPart, \
        ansys.speos.core.ground_plane.GroundPlane, \
        ansys.speos.core.fast_transmission_gathering.FastTransmissionGathering]]
            Found features.

        Examples
        --------
        >>> # From name only
        >>> find(name="Camera.1")
        >>> # Specify feature type
        >>> find(name="Camera.1", feature_type=ansys.speos.core.sensor.SensorCamera)
        >>> # Using regex
        >>> find(
        >>>     name="Camera.*",
        >>>     name_regex=True,
        >>>     feature_type=ansys.speos.core.sensor.SensorCamera,
        >>> )
        Here some examples when looking for a geometry feature:
        (always precise feature_type)

        >>> # Root part
        >>> find(name="", feature_type=ansys.speos.core.part.Part)
        >>> # Body in root part
        >>> find(name="BodyName", feature_type=ansys.speos.core.body.Body)
        >>> # Face from body in root part
        >>> find(name="BodyName/FaceName", feature_type=ansys.speos.core.face.Face)
        >>> # Sub part in root part
        >>> find(name="SubPartName", feature_type=ansys.speos.core.part.Part.SubPart)
        >>> # Face in a body from sub part in root part :
        >>> find(name="SubPartName/BodyName/FaceName", feature_type=ansys.speos.core.face.Face)
        >>> # Regex can be use at each level separated by "/"
        >>> find(name="Body.*/Face.*", name_regex=True, feature_type=ansys.speos.core.face.Face)
        >>> # All faces of a specific body
        >>> find(name="BodyName/.*", name_regex=True, feature_type=ansys.speos.core.face.Face)
        >>> # All geometry features at first level (whatever their type: body, face, sub part)
        >>> find(name=".*", name_regex=True, feature_type=ansys.speos.core.part.Part)
        """
        orig_feature_type = None
        if (
            feature_type == part.Part
            or feature_type == part.Part.SubPart
            or feature_type == body.Body
            or feature_type == face.Face
        ):
            if feature_type != part.Part:
                orig_feature_type = feature_type
                feature_type = part.Part
            if name == "":
                name = "RootPart"
            else:
                name = "RootPart/" + name

        orig_name = name
        idx = name.find("/")
        if idx != -1:
            name = name[0:idx]

        if name_regex:
            p = re.compile(name)

        found_features = []
        if feature_type is None:
            if name_regex:
                found_features.extend([x for x in self._features if p.match(x._name)])
            else:
                found_features.extend([x for x in self._features if x._name == name])
        else:
            if name_regex:
                found_features.extend(
                    [
                        x
                        for x in self._features
                        if (
                            isinstance(x, feature_type)
                            or (isinstance(x._type, feature_type) if hasattr(x, "_type") else False)
                        )
                        and p.match(x._name)
                    ]
                )
            else:
                found_features.extend(
                    [
                        x
                        for x in self._features
                        if (
                            isinstance(x, feature_type)
                            or (isinstance(x._type, feature_type) if hasattr(x, "_type") else False)
                        )
                        and x._name == name
                    ]
                )

        if found_features and idx != -1:
            tmp = [
                f.find(
                    name=orig_name[idx + 1 :],
                    name_regex=name_regex,
                    feature_type=orig_feature_type,
                )
                for f in found_features
            ]

            found_features.clear()
            for feats in tmp:
                found_features.extend(feats)

        for lb in self.components:
            if isinstance(lb, LightBox):
                found_features.extend(
                    lb.find(
                        name=name,
                        name_regex=name_regex,
                        feature_type=feature_type,
                    )
                )
        return found_features

    # def action(self, name: str):
    #    """Act on feature: update, hide/show, copy, ... - Not yet implemented"""
    #    pass

    # def save(self):
    #     """Save class state in file given at construction - Not yet implemented"""
    #     pass

    def delete(self) -> Project:
        """Delete project: erase scene data.

        Delete all features contained in the project.

        Returns
        -------
        ansys.speos.core.project.Project
            Project feature.
        """
        # Erase the scene
        if self.scene_link is not None:
            self.scene_link.set(data=ProtoScene())

        # Delete each feature that was created
        for f in self._features:
            f.delete()
            f = None
        self._features.clear()

        return self

    def commit(self) -> Project:
        """Commit project: write scene data.

        Commit all features contained in the project.

        Returns
        -------
        ansys.speos.core.project.Project
            Project feature.
        """
        # Retrieve scene data (only once)
        scene_data = self.scene_link.get()

        update_scene = False

        # Loop on every feature
        for feature in self._features:
            # Update feature template, create _unique_id if needed.
            feature._prepare_commit()

            # Update scene data with the instance, and check if the scene needs to be updated
            if feature._update_scene_data(scene_data):
                update_scene = True

        if update_scene:
            # Update on server if needed (only once for all features)
            self.scene_link.set(data=scene_data)

        return self

    def _to_dict(self) -> dict:
        # Replace all guids by content of objects in the dict
        output_dict = proto_message_utils._replace_guids(
            speos_client=self.client,
            message=self.scene_link.get(),
            ignore_simple_key="part_guid",
        )

        # For each feature, replace properties by putting them at correct place
        for k, v in output_dict.items():
            if type(v) is list:
                for inside_dict in v:
                    if k == "simulations":
                        sim_feat = self.find(
                            name=inside_dict["name"],
                            feature_type=SimulationDirect,
                        )
                        if len(sim_feat) == 0:
                            sim_feat = self.find(
                                name=inside_dict["name"],
                                feature_type=SimulationInverse,
                            )
                        if len(sim_feat) == 0:
                            sim_feat = self.find(
                                name=inside_dict["name"],
                                feature_type=SimulationInteractive,
                            )
                        if len(sim_feat) == 0:
                            sim_feat = self.find(
                                name=inside_dict["name"],
                                feature_type=SimulationVirtualBSDF,
                            )
                        sim_feat = sim_feat[0]
                        if sim_feat.job_link is None:
                            inside_dict["simulation_properties"] = (
                                proto_message_utils._replace_guids(
                                    speos_client=self.client,
                                    message=sim_feat._job,
                                    ignore_simple_key="scene_guid",
                                )
                            )
                        else:
                            inside_dict["simulation_properties"] = (
                                proto_message_utils._replace_guids(
                                    speos_client=self.client,
                                    message=sim_feat.job_link.get(),
                                    ignore_simple_key="scene_guid",
                                )
                            )

                    proto_message_utils._replace_properties(inside_dict)
        return output_dict

    def get(self) -> dict:
        """Get dictionary corresponding to the project - read only."""
        return self._to_dict()

    def find_key(self, key: str) -> List[tuple[str, dict]]:
        """Get values corresponding to the key in project dictionary - read only.

        Parameters
        ----------
        key : str
            Key to search in the project dictionary.

        Returns
        -------
        List[tuple[str, dict]]
            List of matching objects containing for each its x_path and its value.
        """
        return proto_message_utils._finder_by_key(dict_var=self._to_dict(), key=key)

    def __str__(self):
        """Return the string representation of the project's scene."""
        return proto_message_utils.dict_to_str(dict=self._to_dict())

    def _fill_subparts(
        self, sub_parts: List[part.Part.SubPart], feat_host: Union[part.Part, part.Part.SubPart]
    ):
        for sp in sub_parts:
            sp_feat = feat_host.create_sub_part(name=sp.name, description=sp.description)
            if sp.description.startswith("UniqueId_"):
                idx = sp.description.find("_")
                sp_feat._unique_id = sp.description[idx + 1 :]
            sp_feat.part_link = self.client[sp.part_guid]
            part_data = sp_feat.part_link.get()
            sp_feat._part_instance = sp
            sp_feat._part = (
                part_data  # instead of sp_feat.reset() - this avoid a useless read in server
            )
            self._fill_bodies(body_guids=part_data.body_guids, feat_host=sp_feat)
            self._fill_subparts(sub_parts=part_data.parts, feat_host=sp_feat)

    def _fill_bodies(
        self,
        body_guids: List[str],
        feat_host: Union[part.Part, part.Part.SubPart],
    ):
        """Fill part of sub part features from a list of body guids."""
        for b_link in self.client.get_items(keys=body_guids, item_type=BodyLink):
            b_data = b_link.get()
            if not b_data.face_guids:
                continue
            b_feat = feat_host.create_body(name=b_data.name)
            b_feat.body_link = b_link
            b_feat._body = b_data  # instead of b_feat.reset() - this avoid a useless read in server

            b_feat._fill_faces()

    def _add_unique_ids(self):
        scene_data = self.scene_link.get()
        root_part_link = self.client[scene_data.part_guid]
        root_part = root_part_link.get()
        update_rp = False
        for sub_part in root_part.parts:
            if sub_part.description.startswith("UniqueId_") is False:
                sub_part.description = "UniqueId_" + str(uuid.uuid4())
                update_rp = True
        if update_rp:
            root_part_link.set(data=root_part)

        for mat_inst in scene_data.materials:
            if mat_inst.metadata["UniqueId"] == "":
                mat_inst.metadata["UniqueId"] = str(uuid.uuid4())

        for src_inst in scene_data.sources:
            if src_inst.metadata["UniqueId"] == "":
                src_inst.metadata["UniqueId"] = str(uuid.uuid4())

        for ssr_inst in scene_data.sensors:
            if ssr_inst.metadata["UniqueId"] == "":
                ssr_inst.metadata["UniqueId"] = str(uuid.uuid4())

        for scene_inst in scene_data.scenes:
            if scene_inst.metadata["UniqueId"] == "":
                scene_inst.metadata["UniqueId"] = str(uuid.uuid4())

        for sim_inst in scene_data.simulations:
            # Bug fix for Multi source blackbox issue
            sources = []
            for source in sim_inst.source_paths:
                if source not in sources:
                    sources.append(source)
            sim_inst.source_paths[:] = sources
            # end bug fix for multi source blackbox issue to be removed when 261 is no longer
            # supported
            if sim_inst.metadata["UniqueId"] == "":
                sim_inst.metadata["UniqueId"] = str(uuid.uuid4())

        self.scene_link.set(data=scene_data)

    def _fill_features(self, context: Optional[str] = None):
        """Fill project features from a scene."""
        self._add_unique_ids()

        scene_data = self.scene_link.get()

        root_part_link = self.client[scene_data.part_guid]
        root_part_data = root_part_link.get()
        root_part_feats = self.find(name="", feature_type=part.Part)
        root_part_feat = None
        if not root_part_feats:
            root_part_feat = self.create_root_part()
            root_part_data.name = "RootPart"
            root_part_link.set(root_part_data)
            self._fill_bodies(body_guids=root_part_data.body_guids, feat_host=root_part_feat)
        else:
            root_part_feat = root_part_feats[0]

        root_part_feat.part_link = root_part_link
        root_part_feat._part = root_part_data
        # instead of root_part_feat.reset() - this avoid a useless read in server

        self._fill_subparts(sub_parts=root_part_data.parts, feat_host=root_part_feat)

        for mat_inst in scene_data.materials:
            if len(self.find(name=mat_inst.name)) == 0:
                op_feature = self.create_optical_property(name=mat_inst.name)
                op_feature._fill(mat_inst=mat_inst)

        for src_inst in scene_data.sources:
            if src_inst.name in [_._name for _ in self._features]:
                continue
            src_feat = None
            if src_inst.HasField("rayfile_properties"):
                src_feat = SourceRayFile(
                    project=self,
                    name=src_inst.name,
                    source_instance=src_inst,
                    default_parameters=None,
                )
            elif src_inst.HasField("luminaire_properties"):
                src_feat = SourceLuminaire(
                    project=self,
                    name=src_inst.name,
                    source_instance=src_inst,
                    default_parameters=None,
                )
            elif src_inst.HasField("surface_properties"):
                src_feat = SourceSurface(
                    project=self,
                    name=src_inst.name,
                    source_instance=src_inst,
                    default_parameters=None,
                )
            elif src_inst.HasField("thermic_properties"):
                src_feat = SourceThermic(
                    project=self,
                    name=src_inst.name,
                    source_instance=src_inst,
                    default_parameters=None,
                )
            elif src_inst.HasField("display_properties"):
                src_feat = SourceDisplay(
                    project=self,
                    name=src_inst.name,
                    source_instance=src_inst,
                    default_parameters=None,
                )
            elif src_inst.HasField("ambient_properties"):
                if src_inst.ambient_properties.HasField("natural_light_properties"):
                    src_feat = SourceAmbientNaturalLight(
                        project=self,
                        name=src_inst.name,
                        source_instance=src_inst,
                        default_parameters=None,
                    )
                elif src_inst.ambient_properties.HasField("environment_map_properties"):
                    src_feat = SourceAmbientEnvironment(
                        project=self,
                        name=src_inst.name,
                        source_instance=src_inst,
                        default_parameters=None,
                    )
                elif src_inst.ambient_properties.HasField("us_standard_properties"):
                    src_feat = SourceAmbientUsStandard(
                        project=self,
                        name=src_inst.name,
                        source_instance=src_inst,
                        default_parameters=None,
                    )
                elif src_inst.ambient_properties.HasField("uniform_ambient_properties"):
                    src_feat = SourceAmbientUniform(
                        project=self,
                        name=src_inst.name,
                        source_instance=src_inst,
                        default_parameters=None,
                    )
                elif src_inst.ambient_properties.HasField("cie_overcast_properties"):
                    src_feat = SourceAmbientCieStandardOvercastSky(
                        project=self,
                        name=src_inst.name,
                        source_instance=src_inst,
                        default_parameters=None,
                    )
                elif src_inst.ambient_properties.HasField("cie_general_properties"):
                    src_feat = SourceAmbientCieStandardGeneralSky(
                        project=self,
                        name=src_inst.name,
                        source_instance=src_inst,
                        default_parameters=None,
                    )
            if src_feat is not None:
                src_feat._source_path = context + src_feat._name if context else src_feat._name
                self._features.append(src_feat)

        # ground plane
        if scene_data.HasField("ground"):
            ground_feat = GroundPlane(project=self, ground=scene_data.ground)
            if ground_feat is not None:
                self._features.append(ground_feat)

        # fast transmission gathering
        if scene_data.HasField("fast_transmission_gathering"):
            ftg_feat = FastTransmissionGathering(
                project=self,
                fast_transmission_gathering=scene_data.fast_transmission_gathering,
            )
            self._features.append(ftg_feat)

        for ssr_inst in scene_data.sensors:
            if ssr_inst.name in [_._name for _ in self._features]:
                continue
            ssr_feat = None
            if ssr_inst.HasField("irradiance_properties"):
                ssr_feat = SensorIrradiance(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("radiance_properties"):
                ssr_feat = SensorRadiance(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("camera_properties"):
                ssr_feat = SensorCamera(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("irradiance_3d_properties"):
                ssr_feat = Sensor3DIrradiance(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("intensity_properties"):
                ssr_feat = SensorXMPIntensity(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("polar_intensity_properties"):
                ssr_feat = SensorPolarIntensity(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("immersive_properties"):
                ssr_feat = SensorImmersive(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("energy_density_properties"):
                ssr_feat = Sensor3DEnergyDensity(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("observer_properties"):
                ssr_feat = SensorObserver(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            elif ssr_inst.HasField("human_eye_properties"):
                ssr_feat = SensorHumanEye(
                    project=self,
                    name=ssr_inst.name,
                    sensor_instance=ssr_inst,
                    default_parameters=None,
                )
            if ssr_feat is not None:
                self._features.append(ssr_feat)

        for scene_inst in scene_data.scenes:
            lightbox_scene = LightBox(
                parent_project=self,
                name=scene_inst.name,
                instance=scene_inst,
            )
            self._features.append(lightbox_scene)

        # 3D textures: the Texture3D message carries no name, so the name of the pattern
        # body is used as feature name.
        for texture_3d_inst in scene_data.textures_3d:
            texture_3d_feat = Texture3D(
                project=self,
                name=self.client[texture_3d_inst.pattern.body_guid].get().name,
                texture_3d_instance=texture_3d_inst,
            )
            self._features.append(texture_3d_feat)

        for sim_inst in scene_data.simulations:
            if sim_inst.name in [_._name for _ in self._features]:
                continue
            sim_feat = None
            loaded_job = self._loaded_jobs.get(sim_inst.name)
            simulation_template_link = self.client[sim_inst.simulation_guid].get()
            if simulation_template_link.HasField("direct_mc_simulation_template"):
                sim_feat = SimulationDirect(
                    project=self,
                    name=sim_inst.name,
                    simulation_instance=sim_inst,
                    default_parameters=None,
                    job=loaded_job,
                )
            elif simulation_template_link.HasField("inverse_mc_simulation_template"):
                sim_feat = SimulationInverse(
                    project=self,
                    name=sim_inst.name,
                    simulation_instance=sim_inst,
                    default_parameters=None,
                    job=loaded_job,
                )
            elif simulation_template_link.HasField("interactive_simulation_template"):
                sim_feat = SimulationInteractive(
                    project=self,
                    name=sim_inst.name,
                    simulation_instance=sim_inst,
                    default_parameters=None,
                    job=loaded_job,
                )
            elif simulation_template_link.HasField("virtual_bsdf_bench_simulation_template"):
                sim_feat = SimulationVirtualBSDF(
                    project=self,
                    name=sim_inst.name,
                    simulation_instance=sim_inst,
                    default_parameters=None,
                    job=loaded_job,
                )
            if sim_feat is not None:
                self._features.append(sim_feat)

    def __extract_part_mesh_info(
        self,
        part_data: ProtoPart,
        part_coordinate_info: RepeatedScalarFieldContainer = None,
    ) -> pv.PolyData:
        """Extract mesh data info from a part.

        Parameters
        ----------
        speos_client : ansys.speos.core.kernel.client.SpeosClient
            The Speos instance client.
        part_data: ansys.api.speos.part.v1.part_pb2.Part
            Part from scene.
        part_coordinate_info: RepeatedScalarFieldContainer
            message contains part coordinate info: origin, x_vector, y_vector, z_vector

        Returns
        -------
        pv.PolyData
            mesh data extracted.
        """
        part_coordinate = [
            0.0,
            0.0,
            0.0,
            1.0,
            0.0,
            0.0,
            0.0,
            1.0,
            0.0,
            0.0,
            0.0,
            1.0,
        ]
        if part_coordinate_info is not None:
            part_coordinate = part_coordinate_info
        part_mesh_info = None
        for feature in part_data._geom_features:
            if not isinstance(feature, body.Body):
                continue
            body_visual_data = feature.visual_data.data
            body_visual_data.points = np.array(
                [local2absolute(vertice, part_coordinate) for vertice in body_visual_data.points]
            )
            if part_mesh_info is None:
                part_mesh_info = body_visual_data
            else:
                part_mesh_info = part_mesh_info.append_polydata(body_visual_data)
        return part_mesh_info

    def _create_speos_feature_preview(
        self,
        plotter: Plotter,
        speos_feature: Union[
            Sensor3DEnergyDensity,
            SensorIrradiance,
            SensorRadiance,
            SensorCamera,
            Sensor3DIrradiance,
            SensorXMPIntensity,
            SensorHumanEye,
            SourceLuminaire,
            SourceRayFile,
            SourceSurface,
            LightBox,
        ],
        scene_seize: float,
    ) -> Plotter:
        """Add speos feature visual preview to pyvista plotter object.

        Parameters
        ----------
        plotter: Plotter
            ansys.tools.visualization_interface.Plotter
        speos_feature: Union[\
            ansys.speos.core.sensor.Sensor3DEnergyDensity, \
            ansys.speos.core.source.LightBox, \
            ansys.speos.core.sensor.SensorCamera, \
            ansys.speos.core.sensor.SensorRadiance, \
            ansys.speos.core.sensor.SensorIrradiance, \
            ansys.speos.core.sensor.Sensor3DIrradiance, \
            ansys.speos.core.sensor.SensorXMPIntensity, \
            ansys.speos.core.sensor.SensorHumanEye, \
            ansys.speos.core.source.SourceLuminaire, \
            ansys.speos.core.source.SourceRayFile, \
            ansys.speos.core.source.SourceSurface
        ]
            speos feature whose visual data will be added.
        scene_seize: float
            seize of max scene bounds

        Returns
        -------
        Plotter
            ansys.tools.visualization_interface.Plotter
        """
        if not isinstance(
            speos_feature,
            (
                SensorIrradiance,
                SensorRadiance,
                SensorCamera,
                Sensor3DIrradiance,
                Sensor3DEnergyDensity,
                SensorXMPIntensity,
                SensorHumanEye,
                SourceLuminaire,
                SourceRayFile,
                SourceSurface,
                LightBox,
            ),
        ):
            return plotter

        ray_path_scale_factor = 0.2

        match speos_feature:
            case LightBox():
                for data in speos_feature.visual_data:
                    if isinstance(data.data, list):
                        for visual_ray in data.data:
                            tmp = visual_ray._VisualArrow__data
                            visual_ray._VisualArrow__data.points[1] = (
                                ray_path_scale_factor
                                * scene_seize
                                * (tmp.points[1] - tmp.points[0])
                                + tmp.points[0]
                            )
                            plotter.plot(visual_ray.data, color=visual_ray.color)
                    else:
                        plotter.plot(
                            data.data,
                            show_edges=True,
                            line_width=2,
                            edge_color="red",
                            color="orange",
                            opacity=0.5,
                        )
            case SourceRayFile() | SourceLuminaire() | SourceSurface():
                for visual_ray in speos_feature.visual_data.data:
                    display_ray = visual_ray.data.copy(deep=True)
                    display_ray.points[1] = (
                        ray_path_scale_factor
                        * scene_seize
                        * (display_ray.points[1] - display_ray.points[0])
                        + display_ray.points[0]
                    )
                    plotter.plot(display_ray, color=visual_ray.color)
            case _:
                plotter.plot(
                    speos_feature.visual_data.data,
                    show_edges=True,
                    line_width=2,
                    edge_color="red",
                    color="orange",
                    opacity=0.5,
                )

        visual_coordinate_data = (
            speos_feature.visual_data.coordinates
            if not isinstance(speos_feature.visual_data, list)
            else speos_feature.visual_data[0].coordinates
        )
        if visual_coordinate_data is not None:
            display_coordinates = copy.deepcopy(visual_coordinate_data)
            display_origin = display_coordinates.origin
            display_coordinates.x_axis.points[:] = (
                display_coordinates.x_axis.points - display_origin
            ) * ray_path_scale_factor * scene_seize + display_origin
            display_coordinates.y_axis.points[:] = (
                display_coordinates.y_axis.points - display_origin
            ) * ray_path_scale_factor * scene_seize + display_origin
            display_coordinates.z_axis.points[:] = (
                display_coordinates.z_axis.points - display_origin
            ) * ray_path_scale_factor * scene_seize + display_origin

            match speos_feature:
                case SensorRadiance() | SourceSurface():
                    plotter.plot(display_coordinates.x_axis, color="red")
                    plotter.plot(display_coordinates.y_axis, color="green")
                case (
                    SensorIrradiance()
                    | Sensor3DEnergyDensity()
                    | SensorXMPIntensity()
                    | SensorCamera()
                    | SourceLuminaire()
                    | SourceRayFile()
                    | SensorHumanEye()
                    | LightBox()
                ):
                    plotter.plot(display_coordinates.x_axis, color="red")
                    plotter.plot(display_coordinates.y_axis, color="green")
                    plotter.plot(display_coordinates.z_axis, color="blue")
        return plotter

    @graphics_required
    def _create_preview(self, viz_args=None) -> Plotter:
        """Create preview pyvista plotter object.

        Parameters
        ----------
        viz_args : dict
            contains arguments in dict format passed to add mesh function
            e.g.
            - {'style': 'wireframe'},
            - {'style': 'surface', 'color':'white'},
            - {'opacity': 0.7, 'color':'white', 'show_edges': False},
        """
        from ansys.tools.visualization_interface import Plotter
        import pyvista as pv

        def find_all_subparts(target_part):
            subparts = []
            current_subparts_found = target_part.find(
                name=".*", name_regex=True, feature_type=part.Part.SubPart
            )
            if not current_subparts_found:
                return subparts
            for subpart in current_subparts_found:
                subparts.append(subpart)
                subparts.extend(find_all_subparts(subpart))
            return subparts

        if viz_args is None:
            viz_args = {}
        viz_args["show_edges"] = True

        p = Plotter()
        # Add cad visual data at the root part
        if self.scene_link.get().part_guid != "":
            _preview_mesh = pv.PolyData()
            root_part = self.find(name="", feature_type=part.Part)[0]

            # Add mesh of bodies directly contained in root part
            part_mesh_data = self.__extract_part_mesh_info(part_data=root_part)
            if part_mesh_data is not None:
                _preview_mesh = _preview_mesh.append_polydata(part_mesh_data)

            # Add mesh of bodies contained in sub-part
            subparts = find_all_subparts(root_part)
            for subpart in subparts:
                subpart_axis = subpart._part_instance.axis_system
                part_mesh_data = self.__extract_part_mesh_info(
                    part_data=subpart,
                    part_coordinate_info=subpart_axis,
                )
                if part_mesh_data is not None:
                    _preview_mesh = _preview_mesh.append_polydata(part_mesh_data)

            if _preview_mesh.n_points != 0 and _preview_mesh.n_cells != 0:
                p.plot(_preview_mesh, **viz_args)

        # Add speos visual data at the root part
        scene_bounds = p.backend.scene.bounds
        scene_x_seize = scene_bounds[1] - scene_bounds[0]
        scene_y_seize = scene_bounds[3] - scene_bounds[2]
        scene_z_seize = scene_bounds[5] - scene_bounds[4]
        scene_max = max(scene_x_seize, scene_y_seize, scene_z_seize)
        for feature in self._features:
            p = self._create_speos_feature_preview(
                plotter=p, speos_feature=feature, scene_seize=scene_max
            )
        return p

    @graphics_required
    def preview(
        self,
        viz_args=None,
        screenshot: Optional[Union[str, Path]] = None,
    ) -> None:
        """Preview cad bodies inside the project's scene.

        Parameters
        ----------
        viz_args : dict
            contains arguments in dict format passed to add mesh function
            e.g.
            - {'style': 'wireframe'},
            - {'style': 'surface', 'color':'white'},
            - {'opacity': 0.7, 'color':'white', 'show_edges': False}.

        screenshot : str or Path or ``None``
            Path to save a screenshot of the plotter. If defined Plotter will only create the
            screenshot

        """
        if viz_args is None:
            viz_args = {"opacity": 1}
        if screenshot is not None:
            screenshot = Path(screenshot)

        p = self._create_preview(viz_args=viz_args)
        p.show(screenshot=screenshot)
