"""Helpers for tests that call the implementations of workflows directly."""

from numbers import Number

import numpy as np
from topobank.testing.utils import AnalysisResultMock


def _as_array(values):
    """`values` as read from a series file, where JSON has written masked and
    non-finite values as null, as a masked array."""
    if isinstance(values, list) and all(
        v is None or (isinstance(v, Number) and not isinstance(v, bool))
        for v in values
    ):
        return np.ma.masked_invalid(
            np.array([np.nan if v is None else v for v in values], dtype=float)
        )
    return values


def run_implementation(implementation, subject, **kwargs):
    """Run `implementation` (e.g. `PowerSpectralDensity().topography_implementation`)
    on `subject`, and return its result with each data series read from the
    file it was written to, in place of its entry."""
    analysis = AnalysisResultMock(subject)
    result = implementation(analysis, **kwargs)
    if isinstance(result, dict) and "series" in result:
        for entry in result["series"]:
            assert "file" in entry, entry
        result = {
            **result,
            "series": [
                {key: _as_array(value) for key, value in s.items()}
                for s in analysis.read_series(result)
            ],
        }
    return result
