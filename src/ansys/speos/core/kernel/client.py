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

"""Provides a wrapped abstraction of the gRPC proto API definition and stubs."""

import logging
import os
from pathlib import Path
import subprocess  # nosec
import tempfile
import time
from typing import TYPE_CHECKING, List, Optional, Union

from ansys.api.speos.part.v1 import body_pb2, face_pb2, part_pb2

from ansys.speos.core.generic.version_checker import server_version_checker
from ansys.speos.core.kernel.map import MapStub

try:
    from ansys.api.speos.server_info.v1 import server_info_pb2, server_info_pb2_grpc

    SERVER_INFO_API = True
except ModuleNotFoundError:
    SERVER_INFO_API = False

import grpc
from grpc import RpcError
from grpc._channel import _InactiveRpcError

from ansys.speos.core.generic.constants import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    DEFAULT_VERSION,
    MAX_CLIENT_MESSAGE_SIZE,
)
from ansys.speos.core.generic.general_methods import retrieve_speos_install_dir
from ansys.speos.core.kernel.body import BodyLink, BodyStub
from ansys.speos.core.kernel.face import FaceLink, FaceStub
from ansys.speos.core.kernel.grpc.transport_options import (
    InsecureOptions,
    TransportMode,
    TransportOptions,
    UDSOptions,
    WNUAOptions,
)
from ansys.speos.core.kernel.intensity_template import (
    IntensityTemplateLink,
    IntensityTemplateStub,
)
from ansys.speos.core.kernel.job import JobLink, JobStub
from ansys.speos.core.kernel.part import PartLink, PartStub
from ansys.speos.core.kernel.scene import SceneLink, SceneStub
from ansys.speos.core.kernel.sensor_template import (
    SensorTemplateLink,
    SensorTemplateStub,
)
from ansys.speos.core.kernel.sensor_template_v2 import (
    SensorTemplateLinkV2,
    SensorTemplateStubV2,
)
from ansys.speos.core.kernel.simulation_template import (
    SimulationTemplateLink,
    SimulationTemplateStub,
)
from ansys.speos.core.kernel.sop_template import (
    SOPTemplateLink,
    SOPTemplateStub,
)
from ansys.speos.core.kernel.source_template import (
    SourceTemplateLink,
    SourceTemplateStub,
)
from ansys.speos.core.kernel.spectrum import SpectrumLink, SpectrumStub
from ansys.speos.core.kernel.vop_template import (
    VOPTemplateLink,
    VOPTemplateStub,
)
from ansys.speos.core.logger import LOG as LOGGER, PySpeosCustomAdapter

if TYPE_CHECKING:  # pragma: no cover
    from ansys.platform.instancemanagement import Instance


def wait_until_healthy(channel: grpc.Channel, timeout: Optional[float]) -> bool:
    """
    Wait until a channel is healthy before returning.

    Parameters
    ----------
    channel : grpc.Channel
        Channel to wait until established and healthy.
    timeout : float or None
        Timeout in seconds. If ``None``, wait until the channel is ready.

    Raises
    ------
    TimeoutError
        Raised when the total elapsed time exceeds ``timeout``.
    """
    deadline = None if timeout is None else time.monotonic() + timeout
    while deadline is None or time.monotonic() < deadline:
        remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
        try:
            grpc.channel_ready_future(channel).result(timeout=remaining)
            return True
        except (_InactiveRpcError, grpc.FutureTimeoutError):
            continue
    else:
        target_str = channel._channel.target().decode()
        raise TimeoutError(
            f"Channel health check to target '{target_str}' timed out after {timeout} seconds."
        )


def default_docker_channel(
    host: Optional[str] = DEFAULT_HOST,
    port: Union[str, int] = DEFAULT_PORT,
    message_size: int = MAX_CLIENT_MESSAGE_SIZE,
) -> grpc.Channel:
    """Create default transport options for docker on CI."""
    return TransportOptions(
        mode=TransportMode.INSECURE,
        options=InsecureOptions(host=host, port=port, allow_remote_host=True),
    ).create_channel(grpc_options=[("grpc.max_receive_message_length", message_size)])


def default_local_channel(
    port: Union[str, int] = DEFAULT_PORT, message_size: int = MAX_CLIENT_MESSAGE_SIZE
) -> grpc.Channel:
    """Create default transport options, WNUA on Windows, UDS on Linux."""
    if os.name == "nt":
        transport = TransportOptions(
            mode=TransportMode.WNUA, options=WNUAOptions(host=DEFAULT_HOST, port=port)
        )
    else:
        sock_file = Path(tempfile.gettempdir()) / f"speosrpc_sock_{port}"
        transport = TransportOptions(
            mode=TransportMode.UDS, options=UDSOptions(uds_fullpath=str(sock_file))
        )
    return transport.create_channel(
        grpc_options=[("grpc.max_receive_message_length", message_size)]
    )


class SpeosClient:
    """
    Wraps a speos gRPC connection.

    Parameters
    ----------
    channel : grpc.Channel, optional
        gRPC channel for server communication.
        By default, ``None``.
    remote_instance : ansys.platform.instancemanagement.Instance
        The corresponding remote instance when the Speos Service
        is launched through PyPIM. This instance will be deleted when calling
        :func:`SpeosClient.close <ansys.speos.core.kernel.client.SpeosClient.close >`.
    timeout : Real, optional
        Timeout in seconds to achieve the connection.
        By default, 60 seconds.
    logging_level : int, optional
        The logging level to be applied to the client.
        By default, ``INFO``.
    logging_file : Optional[str, Path]
        The file to output the log, if requested. By default, ``None``.
    speos_install_path : Optional[str, Path]
        location of Speos rpc executable
    server_process : subprocess.Popen, optional
        Process handle of a locally started Speos RPC server. When provided,
        :func:`SpeosClient.close <ansys.speos.core.kernel.client.SpeosClient.close >`
        waits for this process to exit and kills it if it does not stop in time.
        By default, ``None``.
    """

    def __init__(
        self,
        version: str = DEFAULT_VERSION,
        channel: Optional[grpc.Channel] = None,
        remote_instance: Optional["Instance"] = None,
        timeout: Optional[float] = 60,
        logging_level: Optional[int] = logging.INFO,
        logging_file: Optional[Union[Path, str]] = None,
        speos_install_path: Optional[Union[Path, str]] = None,
        server_process: Optional[subprocess.Popen] = None,
    ):
        """Initialize the ``SpeosClient`` object."""
        self._closed = False
        self._remote_instance = remote_instance
        self._server_process = server_process
        if speos_install_path:
            speos_install_path = retrieve_speos_install_dir(speos_install_path, version)
            if os.name == "nt":
                self.__speos_exec = str(speos_install_path / "SpeosRPC_Server.exe")
            else:
                self.__speos_exec = str(speos_install_path / "SpeosRPC_Server.x")
        else:
            self.__speos_exec = None
        if not version:
            self._version = DEFAULT_VERSION
        else:
            self._version = version
        if channel:
            # grpc channel is provided by caller, used by PyPIM or Docker server
            self._channel = channel
        else:
            self._channel = default_local_channel()

        # do not finish initialization until channel is healthy
        wait_until_healthy(self._channel, timeout)

        try:
            if SERVER_INFO_API:
                server_version_checker.set_version(
                    server_info_pb2_grpc.ServerInfoStub(channel=self._channel)
                    .GetVersion(server_info_pb2.GetVersion_Request())
                    .version
                )
        except RpcError:
            pass

        # once connection with the client is established, create a logger
        self._log = LOGGER.add_instance_logger(
            name=self.target(), client_instance=self, level=logging_level
        )
        if logging_file:
            if isinstance(logging_file, Path):
                logging_file = str(logging_file)
            self._log.log_to_file(filename=logging_file, level=logging_level)

        # Initialise databases
        self._faceDB = None
        self._bodyDB = None
        self._partDB = None
        self._sopTemplateDB = None
        self._vopTemplateDB = None
        self._spectrumDB = None
        self._intensityTemplateDB = None
        self._sourceTemplateDB = None
        self._sensorTemplateDB = None
        self._sensorTemplateDBV2 = None
        self._simulationTemplateDB = None
        self._sceneDB = None
        self._jobDB = None
        self._maps = None

    @property
    def channel(self) -> grpc.Channel:
        """The gRPC channel of this client."""
        return self._channel

    @property
    def log(self) -> PySpeosCustomAdapter:
        """The specific instance logger."""
        return self._log

    @property
    def healthy(self) -> bool:
        """Return if the client channel if healthy."""
        if self._closed:
            return False
        try:
            grpc.channel_ready_future(self.channel).result(timeout=60)
            return True
        except BaseException:
            return False

    def target(self) -> str:
        """Get the target of the channel."""
        if self._closed:
            return ""
        return self._channel._channel.target().decode()

    def faces(self) -> FaceStub:
        """Get face database access."""
        self.__closed_error()
        # connect to database
        if self._faceDB is None:
            self._faceDB = FaceStub(self._channel)
        return self._faceDB

    def bodies(self) -> BodyStub:
        """Get body database access."""
        self.__closed_error()
        # connect to database
        if self._bodyDB is None:
            self._bodyDB = BodyStub(self._channel)
        return self._bodyDB

    def parts(self) -> PartStub:
        """Get part database access."""
        self.__closed_error()
        # connect to database
        if self._partDB is None:
            self._partDB = PartStub(self._channel)
        return self._partDB

    def sop_templates(self) -> SOPTemplateStub:
        """Get sop template database access."""
        self.__closed_error()
        # connect to database
        if self._sopTemplateDB is None:
            self._sopTemplateDB = SOPTemplateStub(self._channel)
        return self._sopTemplateDB

    def vop_templates(self) -> VOPTemplateStub:
        """Get vop template database access."""
        self.__closed_error()
        # connect to database
        if self._vopTemplateDB is None:
            self._vopTemplateDB = VOPTemplateStub(self._channel)
        return self._vopTemplateDB

    def spectrums(self) -> SpectrumStub:
        """Get spectrum database access."""
        self.__closed_error()
        # connect to database
        if self._spectrumDB is None:
            self._spectrumDB = SpectrumStub(self._channel)
        return self._spectrumDB

    def intensity_templates(self) -> IntensityTemplateStub:
        """Get intensity template database access."""
        self.__closed_error()
        # connect to database
        if self._intensityTemplateDB is None:
            self._intensityTemplateDB = IntensityTemplateStub(self._channel)
        return self._intensityTemplateDB

    def source_templates(self) -> SourceTemplateStub:
        """Get source template database access."""
        self.__closed_error()
        # connect to database
        if self._sourceTemplateDB is None:
            self._sourceTemplateDB = SourceTemplateStub(self._channel)
        return self._sourceTemplateDB

    def sensor_templates(self) -> SensorTemplateStub:
        """Get sensor template database access."""
        self.__closed_error()
        # connect to database
        if self._sensorTemplateDB is None:
            self._sensorTemplateDB = SensorTemplateStub(self._channel)
        return self._sensorTemplateDB

    def sensor_templates_v2(self) -> SensorTemplateStubV2:
        """Get sensor template v2 database access."""
        self.__closed_error()
        # connect to database
        if self._sensorTemplateDBV2 is None:
            self._sensorTemplateDBV2 = SensorTemplateStubV2(self._channel)
        return self._sensorTemplateDBV2

    def simulation_templates(self) -> SimulationTemplateStub:
        """Get simulation template database access."""
        self.__closed_error()
        # connect to database
        if self._simulationTemplateDB is None:
            self._simulationTemplateDB = SimulationTemplateStub(self._channel)
        return self._simulationTemplateDB

    def scenes(self) -> SceneStub:
        """Get scene database access."""
        self.__closed_error()
        # connect to database
        if self._sceneDB is None:
            self._sceneDB = SceneStub(self._channel)
        return self._sceneDB

    def jobs(self) -> JobStub:
        """Get job database access."""
        self.__closed_error()
        # connect to database
        if self._jobDB is None:
            self._jobDB = JobStub(self._channel)
        return self._jobDB

    def maps(self) -> MapStub:
        """Get map actions access."""
        self.__closed_error()
        # connect to database
        if self._maps is None:
            self._maps = MapStub(self._channel)
        return self._maps

    def __closed_error(self):
        """Check if closed."""
        if self._closed:
            raise ConnectionAbortedError()

    def __getitem__(
        self, key: str
    ) -> Union[
        SOPTemplateLink,
        VOPTemplateLink,
        SpectrumLink,
        IntensityTemplateLink,
        SourceTemplateLink,
        SensorTemplateLink,
        SensorTemplateLinkV2,
        SimulationTemplateLink,
        SceneLink,
        JobLink,
        PartLink,
        BodyLink,
        FaceLink,
        None,
    ]:
        """Get item from key.

        Parameters
        ----------
        key : str
            Key of the item (also named guid).

        Returns
        -------
        Union[ansys.speos.core.kernel.sop_template.SOPTemplateLink, \
ansys.speos.core.kernel.vop_template.VOPTemplateLink, \
ansys.speos.core.kernel.spectrum.SpectrumLink, \
ansys.speos.core.kernel.intensity_template.IntensityTemplateLink, \
ansys.speos.core.kernel.source_template.SourceTemplateLink, \
ansys.speos.core.kernel.sensor_template.SensorTemplateLink, \
ansys.speos.core.kernel.sensor_template_v2.SensorTemplateLinkV2, \
ansys.speos.core.kernel.simulation_template.SimulationTemplateLink, \
ansys.speos.core.kernel.scene.SceneLink, \
ansys.speos.core.kernel.job.JobLink, \
ansys.speos.core.kernel.part.PartLink, \
ansys.speos.core.kernel.body.BodyLink, \
ansys.speos.core.kernel.face.FaceLink, \
None]
            Link object corresponding to the key - None if no objects corresponds to the key.
        """
        self.__closed_error()
        for sop in self.sop_templates().list():
            if sop.key == key:
                return sop
        for vop in self.vop_templates().list():
            if vop.key == key:
                return vop
        for spec in self.spectrums().list():
            if spec.key == key:
                return spec
        for intens in self.intensity_templates().list():
            if intens.key == key:
                return intens
        for src in self.source_templates().list():
            if src.key == key:
                return src
        if server_version_checker.is_version_supported(2027, 1, 0):
            for ssr_v2 in self.sensor_templates_v2().list():
                if ssr_v2.key == key:
                    return ssr_v2
        for ssr in self.sensor_templates().list():
            if ssr.key == key:
                return ssr
        for sim in self.simulation_templates().list():
            if sim.key == key:
                return sim
        for sce in self.scenes().list():
            if sce.key == key:
                return sce
        for job in self.jobs().list():
            if job.key == key:
                return job
        for part in self.parts().list():
            if part.key == key:
                return part
        for body in self.bodies().list():
            if body.key == key:
                return body
        for face in self.faces().list():
            if face.key == key:
                return face
        return None

    def get_items(
        self, keys: List[str], item_type: type
    ) -> Union[
        List[SOPTemplateLink],
        List[VOPTemplateLink],
        List[SpectrumLink],
        List[IntensityTemplateLink],
        List[SourceTemplateLink],
        List[SensorTemplateLink],
        List[SensorTemplateLinkV2],
        List[SimulationTemplateLink],
        List[SceneLink],
        List[JobLink],
        List[PartLink],
        List[BodyLink],
        List[FaceLink],
    ]:
        """Get items from keys.

        Parameters
        ----------
        keys : List[str]
            Keys of the items (also named guids).
        item_type : type
            Type of items expected

        Returns
        -------
        Union[List[ansys.speos.core.kernel.sop_template.SOPTemplateLink], \
List[ansys.speos.core.kernel.vop_template.VOPTemplateLink], \
List[ansys.speos.core.kernel.spectrum.SpectrumLink], \
List[ansys.speos.core.kernel.intensity_template.IntensityTemplateLink], \
List[ansys.speos.core.kernel.source_template.SourceTemplateLink], \
List[ansys.speos.core.kernel.sensor_template.SensorTemplateLink], \
List[ansys.speos.core.kernel.sensor_template_v2.SensorTemplateLinkV2], \
List[ansys.speos.core.kernel.simulation_template.SimulationTemplateLink], \
List[ansys.speos.core.kernel.scene.SceneLink], \
List[ansys.speos.core.kernel.job.JobLink], \
List[ansys.speos.core.kernel.part.PartLink], \
List[ansys.speos.core.kernel.body.BodyLink], \
List[ansys.speos.core.kernel.face.FaceLink]]
            List of Link objects corresponding to the keys - Empty if no objects corresponds to the
            keys.
        """
        self.__closed_error()

        if item_type == SOPTemplateLink:
            return [x for x in self.sop_templates().list() if x.key in keys]
        elif item_type == VOPTemplateLink:
            return [x for x in self.vop_templates().list() if x.key in keys]
        elif item_type == SpectrumLink:
            return [x for x in self.spectrums().list() if x.key in keys]
        elif item_type == IntensityTemplateLink:
            return [x for x in self.intensity_templates().list() if x.key in keys]
        elif item_type == SourceTemplateLink:
            return [x for x in self.source_templates().list() if x.key in keys]
        elif item_type == SensorTemplateLink:
            return [x for x in self.sensor_templates().list() if x.key in keys]
        elif item_type == SensorTemplateLinkV2 and server_version_checker.is_version_supported(
            2027, 1, 0
        ):
            return [x for x in self.sensor_templates_v2().list() if x.key in keys]
        elif item_type == SimulationTemplateLink:
            return [x for x in self.simulation_templates().list() if x.key in keys]
        elif item_type == SceneLink:
            return [x for x in self.scenes().list() if x.key in keys]
        elif item_type == JobLink:
            return [x for x in self.jobs().list() if x.key in keys]
        elif item_type == PartLink:
            guids = set(self.parts()._stubMngr.List(part_pb2.List_Request()).guids)
            return [PartLink(self.parts(), key=k) for k in keys if k in guids]
        elif item_type == BodyLink:
            guids = set(self.bodies()._stubMngr.List(body_pb2.List_Request()).guids)
            return [BodyLink(self.bodies(), key=k) for k in keys if k in guids]
        elif item_type == FaceLink:
            guids = set(self.faces()._stubMngr.List(face_pb2.List_Request()).guids)
            return [FaceLink(self.faces(), key=k) for k in keys if k in guids]
        return []

    def __repr__(self) -> str:
        """Represent the client as a string."""
        lines = []
        lines.append(f"Ansys Speos client ({hex(id(self))})")
        lines.append(f"  Target:     {self.target()}")
        if self._closed:
            lines.append("  Connection: Closed")
        elif self.healthy:
            lines.append("  Connection: Healthy")
        else:
            lines.append("  Connection: Unhealthy")  # pragma: no cover
        return "\n".join(lines)

    def close(self):
        """Close the channel.

        .. warning::

            Do not execute this function with untrusted environment variables.
            See the :ref:`security guide<ref_security_consideration>` for details.

        Returns
        -------
        bool
            Information if the server instance was terminated.

        Notes
        -----
        If an instance of the Speos Service was started using
        PyPIM, this instance will be deleted.
        """
        wait_time = 0
        if self._remote_instance:
            self._remote_instance.delete()
            self._channel.close()
        elif self._server_process is not None and self.__speos_exec:
            target = self.target()
            # Disconnect before asking the server to stop so that no client
            # connection is active while the server shuts down.
            self._channel.close()
            if self._server_process.poll() is None:
                self.__close_local_speos_rpc_server(target)
                try:
                    self._server_process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    LOGGER.warning("Speos RPC server did not stop within 15 seconds, killing it.")
                    self._server_process.kill()
                    self._server_process.wait()
            if self._server_process.returncode != 0:
                LOGGER.warning(
                    f"Speos RPC server exited with code {self._server_process.returncode:#x}."
                )
        elif self.__speos_exec:
            self.__close_local_speos_rpc_server(self.target())
            healthy = True
            while healthy and wait_time < 15:
                try:
                    healthy = grpc.channel_ready_future(self.channel).result(timeout=5)
                except BaseException:
                    healthy = False
                time.sleep(1)
                wait_time += 1  # takes some seconds to close rpc server
            self._channel.close()
        else:
            self._channel.close()
        self._faceDB = None
        self._bodyDB = None
        self._partDB = None
        self._sopTemplateDB = None
        self._vopTemplateDB = None
        self._spectrumDB = None
        self._intensityTemplateDB = None
        self._sourceTemplateDB = None
        self._sensorTemplateDB = None
        self._sensorTemplateDBV2 = None
        self._simulationTemplateDB = None
        self._sceneDB = None
        self._jobDB = None
        if wait_time >= 15:
            self._closed = not self.healthy
            return self._closed
        else:
            self._closed = True
            return self._closed

    def __close_local_speos_rpc_server(self, target: str):
        """Close a locally started Speos RPC server.

        .. warning::
            Do not execute this function after modifying protected or private
            attributes of the SpeosClient class or in a context with untrusted
            environment variables.
            See the :ref:`security guide<ref_security_consideration>` for details.

        Parameters
        ----------
        target : str
            Target of the channel connected to the server, used to retrieve its port.
        """
        try:
            # Extract port number at end of target string
            if ":" in target:
                port = target.split(":")[-1]
            else:
                port = target.split("_")[-1]
            int(port)
        except ValueError:
            raise RuntimeError("The port of the local server is not a valid integer.")
        if (
            not Path(self.__speos_exec).is_file()
            or Path(self.__speos_exec).stem != "SpeosRPC_Server"
        ):
            raise RuntimeError("Unexpected executable path for Speos rpc executable.")

        command = [self.__speos_exec, f"-s{port}"]
        subprocess.run(command, check=True)  # nosec
