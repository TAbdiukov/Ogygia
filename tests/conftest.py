"""Keep simulated failures out of the user's crash-report directory."""

import pytest

from phoneemu import crash_report


@pytest.fixture(autouse=True)
def isolate_crash_reports(monkeypatch, request):
    def report_directory():
        return request.getfixturevalue('tmp_path') / 'crashreports'

    monkeypatch.setattr(crash_report, 'report_directory', report_directory)
