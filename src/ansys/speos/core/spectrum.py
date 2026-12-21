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

"""Provides a way to interact with Speos feature: Spectrum."""

from __future__ import annotations

from pathlib import Path
from typing import List, Mapping, Optional, Union

from ansys.api.speos.spectrum.v1 import spectrum_pb2

from ansys.speos.core.generic import general_methods
from ansys.speos.core.generic.parameters import (
    SpectrumBlackBodyParameters,
    SpectrumLibraryParameters,
    SpectrumMonochromaticParameters,
    SpectrumSampledParameters,
)
from ansys.speos.core.kernel.client import SpeosClient
from ansys.speos.core.kernel.proto_message_utils import protobuf_message_to_dict
from ansys.speos.core.kernel.spectrum import ProtoSpectrum
from ansys.speos.core.proto_message_utils import dict_to_str


class Spectrum:
    """Speos feature : Spectrum.

    By default, a monochromatic spectrum is created.

    Parameters
    ----------
    speos_client : ansys.speos.core.kernel.client.SpeosClient
        The Speos instance client.
    name : str
        Name of the feature.
    description : str
        Description of the feature.
        By default, ``""``.
    metadata : Optional[Mapping[str, str]]
        Metadata of the feature.
        By default, ``{}``.
    key : str
        Creation from an SpectrumLink key

    Attributes
    ----------
    spectrum_link : ansys.speos.core.kernel.spectrum.SpectrumLink
        Link object for the spectrum in database.
    """

    class Monochromatic:
        """Monochromatic type of spectrum.

        By default, monochromatic spectrum wavelength is set to be 550.

        Parameters
        ----------
        monochromatic : ansys.api.speos.spectrum.v1.spectrum_pb2.Monochromatic
            Monochromatic protobuf object to modify.
        default_parameters : Optional[\
        ansys.speos.core.generic.parameters.SpectrumMonochromaticParameters] = None
            If defined the values in the Monochromatic instance will be
            overwritten by the values of the data class
        stable_ctr : bool
            Variable to indicate if usage is inside class scope

        Notes
        -----
        **Do not instantiate this class yourself**, use set_monochromatic method available in
        Spectrum classes.
        """

        def __init__(
            self,
            monochromatic: spectrum_pb2.Spectrum.Monochromatic,
            default_parameters: Optional[SpectrumMonochromaticParameters] = None,
            stable_ctr: bool = False,
        ):
            if not stable_ctr:
                msg = "Monochromatic class instantiated outside of class scope"
                raise RuntimeError(msg)
            self._monochromatic = monochromatic

            if default_parameters is not None:
                self.wavelength = default_parameters.wavelength

        @property
        def wavelength(self) -> float:
            """Property the wavelength of the spectrum.

            Parameters
            ----------
            value : float
                Wavelength of the spectrum.

            Returns
            -------
            float
                Wavelength of the spectrum.
            """
            return self._monochromatic.wavelength

        @wavelength.setter
        def wavelength(self, value: float) -> None:
            value = general_methods._validate_scalar(value)
            if value <= 0:
                raise ValueError("wavelength must be greater than 0.")
            self._monochromatic.wavelength = value

    class Blackbody:
        """Blackbody type of spectrum.

        By default, Blackbody temperature is set to be 2856.

        Parameters
        ----------
        blackbody : ansys.api.speos.spectrum.v1.spectrum_pb2.Blackbody
            Blackbody protobuf object to modify.
        default_parameters : Optional[\
        ansys.speos.core.generic.parameters.SpectrumBlackBodyParameters] = None
            If defined the values in the Blackbody instance will be
            overwritten by the values of the data class
        stable_ctr : bool
            Variable to indicate if usage is inside class scope

        Notes
        -----
        **Do not instantiate this class yourself**, use set_blackbody method available in
        Spectrum classes.
        """

        def __init__(
            self,
            blackbody: spectrum_pb2.Spectrum.BlackBody,
            default_parameters: Optional[SpectrumBlackBodyParameters] = None,
            stable_ctr: bool = False,
        ):
            if not stable_ctr:
                msg = "Blackbody class instantiated outside of class scope"
                raise RuntimeError(msg)
            self._blackbody = blackbody

            if default_parameters is not None:
                self.temperature = default_parameters.temperature

        @property
        def temperature(self) -> float:
            """Property the temperature of the spectrum.

            Parameters
            ----------
            value : float
                Temperature of the spectrum.

            Returns
            -------
            float
                Temperature of the spectrum.

            """
            return self._blackbody.temperature

        @temperature.setter
        def temperature(self, value: float) -> None:
            value = general_methods._validate_scalar(value)
            if value <= 0:
                raise ValueError("temperature must be greater than 0.")
            self._blackbody.temperature = value

    class Sampled:
        """Sampled type of spectrum.

        By default, Sampled temperature is set to be 2856.

        Parameters
        ----------
        sampled : ansys.api.speos.spectrum.v1.spectrum_pb2.Sampled
            Sampled protobuf object to modify.
        default_parameters : Optional[\
        ansys.speos.core.generic.parameters.SpectrumSampledParameters] = None
            If defined the values in the Sampled instance will be
            overwritten by the values of the data class
        stable_ctr : bool
            Variable to indicate if usage is inside class scope

        Notes
        -----
        **Do not instantiate this class yourself**, use set_sampled method available in
        Spectrum classes.

        Wavelength and value samples are paired by index. Wavelengths must be strictly
        increasing. The complete pair is validated when the spectrum is committed, so the two
        arrays can be assigned separately.
        """

        def __init__(
            self,
            sampled: spectrum_pb2.Spectrum.Sampled,
            default_parameters: Optional[SpectrumSampledParameters] = None,
            stable_ctr: bool = False,
        ):
            if not stable_ctr:
                msg = "Sampled class instantiated outside of class scope"
                raise RuntimeError(msg)
            self._sampled = sampled

            if default_parameters is not None:
                self.wavelength = default_parameters.wavelengths
                self.values = default_parameters.values

        @property
        def wavelengths(self) -> List[float]:
            """Wavelength property values of the spectrum.

            Parameters
            ----------
            wavelengths : List[float]
                Wavelength values of the spectrum.

            Returns
            -------
            List[float]
                Wavelength values of the spectrum.

            """
            return self._sampled.wavelengths[:]

        @wavelengths.setter
        def wavelengths(self, wavelengths: List[float]) -> None:
            if not isinstance(wavelengths, (list, tuple)):
                raise TypeError("wavelengths must be a list or tuple of finite numbers.")
            validated = [general_methods._validate_scalar(value) for value in wavelengths]
            if any(value <= 0 for value in validated):
                raise ValueError("wavelengths must contain only values greater than 0.")
            self._sampled.wavelengths[:] = validated

        @property
        def values(self) -> List[float]:
            """Property values of the spectrum sampled wavelengths.

            Parameters
            ----------
            values : List[float]
                List of values, expected from 0. to 100. in %.

            Returns
            -------
            List[float]
                List of values, expected from 0. to 100. in %.
            """
            return self._sampled.values

        @values.setter
        def values(self, values: List[float]) -> None:
            if not isinstance(values, (list, tuple)):
                raise TypeError("values must be a list or tuple of finite numbers.")
            validated = [general_methods._validate_scalar(value) for value in values]
            if any(value < 0 or value > 100 for value in validated):
                raise ValueError("values must be within [0, 100].")
            self._sampled.values[:] = validated

    class Library:
        """Library type of spectrum.

        By default, file uri is empty.

        Parameters
        ----------
        library : ansys.api.speos.spectrum.v1.spectrum_pb2.Spectrum.Library
            Library protobuf object to modify.
        default_parameters : Optional[\
        ansys.speos.core.generic.parameters.SpectrumLibraryParameters] = None
            If defined the values in the Library instance will be
            overwritten by the values of the data class
        stable_ctr : bool
            Variable to indicate if usage is inside class scope

        Notes
        -----
        **Do not instantiate this class yourself**, use set_blackbody method available in
        Spectrum classes.
        """

        def __init__(
            self,
            library: spectrum_pb2.Spectrum.Library,
            default_parameters: Optional[SpectrumLibraryParameters] = None,
            stable_ctr: bool = False,
        ):
            if not stable_ctr:
                msg = "Blackbody class instantiated outside of class scope"
                raise RuntimeError(msg)
            self._library = library

            if default_parameters is not None:
                self.file_uri = default_parameters.file_uri

        @property
        def file_uri(self) -> str:
            """Property the file uri of the library type spectrum.

            Parameters
            ----------
            file_uri : Union[str, pathlib.Path]
                File uri of the library type spectrum.

            Returns
            -------
            str
                File uri of the library type spectrum.

            """
            return self._library.file_uri

        @file_uri.setter
        def file_uri(self, file_uri: Union[str, Path]) -> None:
            self._library.file_uri = general_methods._validate_pathlike(file_uri, "file_uri")

    def __init__(
        self,
        speos_client: SpeosClient,
        name: str,
        description: str = "",
        metadata: Optional[Mapping[str, str]] = None,
        key: str = "",
    ) -> None:
        self._client = speos_client
        self.spectrum_link = None
        """Link object for the spectrum in database."""

        if metadata is None:
            metadata = {}

        # Attribute gathering more complex spectrun type
        self._type = None

        if key == "":
            # Create Spectrum
            self._spectrum = ProtoSpectrum(name=name, description=description, metadata=metadata)

            # Default value
            self.set_monochromatic()  # By default will be monochromatic
        else:
            # Retrieve Spectrum
            self.spectrum_link = speos_client[key]
            self._spectrum = self.spectrum_link.get()

    def set_monochromatic(self) -> Spectrum.Monochromatic:
        """Set the spectrum as monochromatic.

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum.Monochromatic
            Spectrum Monochromatic feature.
        """
        if self._type is None and self._spectrum.HasField("monochromatic"):
            self._type = Spectrum.Monochromatic(
                monochromatic=self._spectrum.monochromatic,
                default_parameters=None,
                stable_ctr=True,
            )
        elif not isinstance(self._type, Spectrum.Monochromatic):
            self._type = Spectrum.Monochromatic(
                monochromatic=self._spectrum.monochromatic,
                default_parameters=SpectrumMonochromaticParameters(),
                stable_ctr=True,
            )
        elif self._type._monochromatic is not self._spectrum.monochromatic:
            self._type._monochromatic = self._spectrum.monochromatic
        return self._type

    def set_blackbody(self) -> Spectrum.Blackbody:
        """Set the spectrum as blackbody.

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum.Blackbody
            Spectrum Blackbody feature to complete.
        """
        if self._type is None and self._spectrum.HasField("blackbody"):
            self._type = Spectrum.Blackbody(
                blackbody=self._spectrum.blackbody,
                default_parameters=None,
                stable_ctr=True,
            )
        elif not isinstance(self._type, Spectrum.Blackbody):
            self._type = Spectrum.Blackbody(
                blackbody=self._spectrum.blackbody,
                default_parameters=SpectrumBlackBodyParameters(),
                stable_ctr=True,
            )
        elif self._type._blackbody is not self._spectrum.blackbody:
            self._type._blackbody = self._spectrum.blackbody
        return self._type
        # self._spectrum.blackbody.temperature = temperature
        # return self

    def set_sampled(self) -> Spectrum.Sampled:
        """Set the spectrum as sampled.

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum.Sampled
            Spectrum Sampled feature to complete.
        """
        if self._type is None and self._spectrum.HasField("sampled"):
            self._type = Spectrum.Sampled(
                sampled=self._spectrum.sampled,
                default_parameters=None,
                stable_ctr=True,
            )
        elif not isinstance(self._type, Spectrum.Sampled):
            self._type = Spectrum.Sampled(
                sampled=self._spectrum.sampled,
                default_parameters=SpectrumSampledParameters(),
                stable_ctr=True,
            )
        elif self._type._sampled is not self._spectrum.sampled:
            self._type._sampled = self._spectrum.sampled
        return self._type

    def set_library(self) -> Spectrum.Library:
        """Set the spectrum as library.

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum.Library
            Spectrum Library feature to complete.
        """
        if self._type is None and self._spectrum.HasField("library"):
            self._type = Spectrum.Library(
                library=self._spectrum.library,
                default_parameters=None,
                stable_ctr=True,
            )
        elif not isinstance(self._type, Spectrum.Library):
            self._type = Spectrum.Library(
                library=self._spectrum.library,
                default_parameters=SpectrumLibraryParameters(),
                stable_ctr=True,
            )
        elif self._type._library is not self._spectrum.library:
            self._type._library = self._spectrum.library
        return self._type

    def set_incandescent(self) -> Spectrum:
        """Set the spectrum as incandescent (predefined spectrum).

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        self._spectrum.predefined.incandescent.SetInParent()
        return self

    def set_warmwhitefluorescent(self) -> Spectrum:
        """Set the spectrum as warmwhitefluorescent (predefined spectrum).

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        self._spectrum.predefined.warmwhitefluorescent.SetInParent()
        return self

    def set_daylightfluorescent(self) -> Spectrum:
        """Set the spectrum as daylightfluorescent (predefined spectrum).

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        self._spectrum.predefined.daylightfluorescent.SetInParent()
        return self

    def set_white_led(self) -> Spectrum:
        """Set the spectrum as white led (predefined spectrum).

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        self._spectrum.predefined.whiteLED.SetInParent()
        return self

    def set_halogen(self) -> Spectrum:
        """Set the spectrum as halogen (predefined spectrum).

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        self._spectrum.predefined.halogen.SetInParent()
        return self

    def set_metalhalide(self) -> Spectrum:
        """Set the spectrum as metalhalide (predefined spectrum).

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        self._spectrum.predefined.metalhalide.SetInParent()
        return self

    def set_highpressuresodium(self) -> Spectrum:
        """Set the spectrum as highpressuresodium (predefined spectrum).

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        self._spectrum.predefined.highpressuresodium.SetInParent()
        return self

    def _to_dict(self) -> dict:
        if self.spectrum_link is None:
            return protobuf_message_to_dict(self._spectrum)
        else:
            return protobuf_message_to_dict(message=self.spectrum_link.get())

    def __str__(self) -> str:
        """Return the string representation of the spectrum."""
        out_str = ""
        if self.spectrum_link is None:
            out_str += "local: "
        out_str += dict_to_str(self._to_dict())
        return out_str

    def commit(self) -> Spectrum:
        """Save feature: send the local data to the speos server database.

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        if isinstance(self._type, Spectrum.Sampled):
            wavelengths = self._spectrum.sampled.wavelengths
            values = self._spectrum.sampled.values
            if not wavelengths or not values:
                raise ValueError("Sampled spectrum wavelengths and values must not be empty.")
            if len(wavelengths) != len(values):
                raise ValueError(
                    "Sampled spectrum wavelengths and values must have the same length."
                )
            if any(
                wavelength >= next_wavelength
                for wavelength, next_wavelength in zip(wavelengths, wavelengths[1:])
            ):
                raise ValueError("Sampled spectrum wavelengths must be strictly increasing.")

        if self.spectrum_link is None:
            self.spectrum_link = self._client.spectrums().create(message=self._spectrum)
        elif self.spectrum_link.get() != self._spectrum:
            self.spectrum_link.set(data=self._spectrum)  # Only update if data has changed

        return self

    def reset(self) -> Spectrum:
        """Reset feature: override local data by the one from the speos server database.

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        if self.spectrum_link is not None:
            self._spectrum = self.spectrum_link.get()
        return self

    def delete(self) -> Spectrum:
        """Delete feature: delete data from the speos server database.

        The local data are still available

        Returns
        -------
        ansys.speos.core.spectrum.Spectrum
            Spectrum feature.
        """
        if self.spectrum_link is not None:
            self.spectrum_link.delete()
            self.spectrum_link = None

        return self
