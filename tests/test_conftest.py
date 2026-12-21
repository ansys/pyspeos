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

"""Tests for shared pytest fixtures."""

import pytest

import tests.conftest as conftest


class FakeSpeos:
    """Track client cleanup in the shared fixture."""

    def __init__(self):
        """Initialize the close counter."""
        self.close_calls = 0

    def close(self):
        """Record a client close."""
        self.close_calls += 1


@pytest.mark.parametrize("raise_error", [False, True])
def test_speos_fixture_closes_client(monkeypatch, raise_error):
    """The shared fixture should close its client on normal and exceptional exits."""
    fake_speos = FakeSpeos()
    monkeypatch.setattr(conftest, "Speos", lambda **kwargs: fake_speos)
    monkeypatch.setattr(conftest, "default_local_channel", lambda **kwargs: object())
    monkeypatch.setattr(conftest, "IS_DOCKER", False)
    monkeypatch.setattr(conftest.Path, "unlink", lambda self, missing_ok=False: None)

    fixture = conftest.speos.__wrapped__()
    assert next(fixture) is fake_speos

    if raise_error:
        with pytest.raises(RuntimeError, match="test failure"):
            fixture.throw(RuntimeError("test failure"))
    else:
        fixture.close()

    assert fake_speos.close_calls == 1
