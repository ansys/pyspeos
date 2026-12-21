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

"""Module to handle file transfer to a server.

This module allows to transfer files to and from a server.
"""

import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath

import ansys.api.speos.file.v1.file_transfer_pb2 as file_transfer__v1__pb2
import ansys.api.speos.file.v1.file_transfer_pb2_grpc as file_transfer__v1__pb2_grpc
from grpc import _channel

from ansys.speos.core.generic.version_checker import server_version_checker
from ansys.speos.core.kernel.client import SpeosClient


class FileTransfer:
    """Class to help performing file(s) transfer.

    Parameters
    ----------
    speos_client : ansys.speos.core.kernel.client.SpeosClient
        The Speos instance client.
    """

    def __init__(
        self,
        speos_client: SpeosClient,
    ) -> None:
        self._speos_client = speos_client
        self._file_transfer_service_stub = file_transfer__v1__pb2_grpc.FileTransferServiceStub(
            channel=speos_client.channel
        )
        self._is_gte_26r1 = server_version_checker.is_version_supported(2026, 1, 0)

    def _raise_incompatibility(self):
        raise NotImplementedError(
            "Incompatibility between SpeosRPC_Server version (>= 2026.1.0)"
            + " and ansys-api-speos version (<0.16.0)."
        )

    def _file_to_chunks(self, file, file_name, chunk_size=4000000):
        first_chunk = True
        while buffer := file.read(chunk_size):
            chunk = file_transfer__v1__pb2.Chunk(binary=buffer, size=len(buffer))

            if first_chunk:
                if self._is_gte_26r1:
                    chunk.file_name = file_name  # ty: ignore
                first_chunk = False

            yield chunk

    def upload_file(
        self,
        file_path: Path,
        reserved_file_uri: str = "",
    ) -> file_transfer__v1__pb2.Upload_Response:
        """Upload a file to a server.

        Parameters
        ----------
        file_path: Path
            File's path to be uploaded.
        reserved_file_uri: str, optional
            Optional - In case an uri was already reserved in server for the file.

        Returns
        -------
        ansys.api.speos.file.v1.file_transfer_pb2.Upload_Response
            Object created from file_transfer.proto file, response of Upload procedure.
            Contains for example file uri and upload duration.
        """
        if not file_path.exists() or not file_path.is_file():
            raise ValueError("Incorrect file_path : " + str(file_path))

        with file_path.open("rb") as file:
            chunk_iterator = self._file_to_chunks(file, file_path.name)

            metadata = [("file-size", str(file_path.stat().st_size))]
            if not self._is_gte_26r1:
                metadata.append(("file-name", file_path.name))

            if reserved_file_uri:
                metadata.append(("reserved-file-uri", reserved_file_uri))

            try:
                return self._file_transfer_service_stub.Upload(chunk_iterator, metadata=metadata)
            except _channel._InactiveRpcError as e:
                err = (
                    '"file_name" field in Chunk is missing or "reserved-file-uri"'
                    + " key/value not provided in ClientContext's metadata"
                )
                if e.args[0].details == err:
                    self._raise_incompatibility()

            return file_transfer__v1__pb2.Upload_Response()

    def upload_folder(
        self,
        folder_path: Path,
        main_file_name: str,
        reserved_main_file_uri: str = "",
    ) -> list[file_transfer__v1__pb2.Upload_Response]:
        """Upload several files to a server.

        Parameters
        ----------
        folder_path: Path
            Folder's path containing all files to upload.
        main_file_name: str
            Name of the file that will be considered as main.
            Other files will be dependencies of main.
        reserved_main_file_uri: str, optional
            Optional - In case an uri was already reserved in server for the main file.

        Returns
        -------
        List[ansys.api.speos.file.v1.file_transfer_pb2.Upload_Response]
            Object created from file_transfer.proto file, response of Upload procedure.
            Contains for example file uri and upload duration.
        """
        if not folder_path.exists() or not folder_path.is_dir():
            raise ValueError("Incorrect folder_path : " + str(folder_path))

        main_file_path = folder_path / main_file_name
        if not main_file_path.exists() or not main_file_path.is_file():
            raise ValueError("Incorrect main_file_path : " + str(main_file_path))

        upload_responses = []
        add_dependencies_request = file_transfer__v1__pb2.AddDependencies_Request()
        # Upload all files, gather upload responses and
        # use uri to fill request for dependencies call
        for file_to_upload in list(folder_path.glob("*")):
            if not file_to_upload.is_file():
                continue

            upload_response = file_transfer__v1__pb2.Upload_Response()
            if file_to_upload.name == main_file_path.name:
                upload_response = self.upload_file(file_to_upload, reserved_main_file_uri)
                add_dependencies_request.uri = upload_response.info.uri
            else:
                upload_response = self.upload_file(file_to_upload)
                add_dependencies_request.dependency_uris.append(upload_response.info.uri)
            upload_responses.append(upload_response)

        # Send dependencies to server
        if len(add_dependencies_request.dependency_uris) > 0:
            self._file_transfer_service_stub.AddDependencies(add_dependencies_request)

        return upload_responses

    def _chunks_to_file(self, chunks, download_location: Path, metadata_file_name):
        first_chunk = True
        file_path = Path()
        file = None
        for chunk in chunks:
            if first_chunk:
                if self._is_gte_26r1 and chunk.file_name != "":
                    file_name = chunk.file_name
                elif not self._is_gte_26r1 and metadata_file_name != "":
                    file_name = metadata_file_name
                else:
                    raise ValueError("The server did not provide a download file name.")

                normalized_file_name = file_name.replace("\\", "/")
                relative_path = PurePosixPath(normalized_file_name)
                windows_path = PureWindowsPath(file_name)
                if (
                    not file_name
                    or not relative_path.parts
                    or relative_path.is_absolute()
                    or windows_path.is_absolute()
                    or windows_path.drive
                    or ".." in relative_path.parts
                ):
                    raise ValueError(f"Invalid download file name: {file_name!r}")

                download_root = download_location.resolve()
                file_path = (download_root / Path(*relative_path.parts)).resolve()
                try:
                    file_path.relative_to(download_root)
                except ValueError as exc:
                    raise ValueError(f"Download path escapes destination: {file_name!r}") from exc

                file_path.parent.mkdir(parents=True, exist_ok=True)

                file = file_path.open("wb")
                first_chunk = False

            if file is not None:
                file.write(chunk.binary)

        if file is not None:
            file.close()

        return file_path

    def download_file(
        self,
        file_uri: str,
        download_location: Path,
    ) -> file_transfer__v1__pb2.Download_Response:
        """Download a file from a server.

        Parameters
        ----------
        file_uri: str
            File's uri on the server.
        download_location: Path
            Path of download location.

        Returns
        -------
        ansys.api.speos.file.v1.file_transfer_pb2.Download_Response
            Object created from file_transfer.proto file.
            Contains for example file uri, file name, file size and download duration.
        """
        start_time = datetime.datetime.now()
        if not download_location.exists() or not download_location.is_dir():
            raise ValueError("Incorrect download_location : " + str(download_location))

        chunks = self._file_transfer_service_stub.Download(
            file_transfer__v1__pb2.Download_Request(uri=file_uri)
        )

        server_initial_metadata = dict(chunks.initial_metadata())

        if (
            server_version_checker._version is None
            and "file-name" not in server_initial_metadata.keys()
        ):
            self._raise_incompatibility()

        file_path = self._chunks_to_file(
            chunks,
            download_location,
            server_initial_metadata["file-name"]
            if "file-name" in server_initial_metadata.keys()
            else "",
        )

        if int(server_initial_metadata["file-size"]) != file_path.stat().st_size:
            raise ValueError("File download incomplete : " + file_path)

        # Compute download duration
        download_duration = datetime.datetime.now() - start_time

        # Fill response
        download_response = file_transfer__v1__pb2.Download_Response()
        download_response.info.uri = file_uri
        download_response.info.file_name = file_path.name
        download_response.info.file_size = int(server_initial_metadata["file-size"])
        s = int(download_duration.total_seconds())
        download_response.download_duration.seconds = s
        ns = int(
            1000
            * (download_duration - datetime.timedelta(seconds=s))
            / datetime.timedelta(microseconds=1)
        )
        download_response.download_duration.nanos = ns if ns != 0 else 1000
        return download_response

    def download_folder(
        self,
        main_file_uri: str,
        download_location: Path,
    ) -> list[file_transfer__v1__pb2.Download_Response]:
        """Download several files from a server.

        Parameters
        ----------
        main_file_uri : str
            Main file's uri on the server - this file and all its dependencies will be downloaded.
        download_location : Path
            Path of download location.

        Returns
        -------
        List[ansys.api.speos.file.v1.file_transfer_pb2.Download_Response]
            Object created from file_transfer.proto file.
            Contains for example file uri, file name, file size and download duration.
        """
        if not download_location.exists() or not download_location.is_dir():
            raise ValueError("Incorrect download_location : " + str(download_location))

        response = []

        # List all dependencies for the requested file
        list_deps_result = self._file_transfer_service_stub.ListDependencies(
            file_transfer__v1__pb2.ListDependencies_Request(uri=main_file_uri)
        )

        # Download first the main file
        response.append(self.download_file(main_file_uri, download_location))

        # Then its dependencies
        for dep in list_deps_result.dependency_infos:
            response.append(self.download_file(dep.uri, download_location))

        if not response:
            raise ValueError("No files downloaded for mainFileUri : " + main_file_uri)

        return response

    def reserve(self) -> str:
        """Reserve an uri.

        Returns
        -------
        str
            File's uri reserved on the server.
        """
        return self._file_transfer_service_stub.Reserve(
            request=file_transfer__v1__pb2.Reserve_Request()
        ).uri

    def delete(self, file_uri: str) -> None:
        """Delete a file from a server.

        Parameters
        ----------
        file_uri: str
            File's uri on the server.
        """
        self._file_transfer_service_stub.Delete(file_transfer__v1__pb2.Delete_Request(uri=file_uri))
