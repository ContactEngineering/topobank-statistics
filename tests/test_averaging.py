"""The median and quartiles of a dataset's measurements (topobank#1203, #1221)."""

import numpy as np
import pytest
from numpy.testing import assert_allclose
from topobank.analysis.models import WorkflowResult
from topobank.testing.factories import (SurfaceAnalysisFactory,
                                        TopographyAnalysisFactory)

from topobank_statistics.averaging import log_median


class ConstantProperty:
    """A measurement whose property is `value` everywhere between `xmin` and
    `xmax`, so that every bin it covers holds exactly `value`."""

    def __init__(self, value, xmin=0.1, xmax=10):
        self.value = value
        self.xmin = xmin
        self.xmax = xmax

    def to_unit(self, unit):
        return self

    def prop(self, reliable=True, resampling_method=None):
        x = np.logspace(np.log10(self.xmin), np.log10(self.xmax), 201)
        return x, np.full_like(x, self.value)


def _compressed(*arrays):
    """The bins that have data."""
    mask = np.ma.getmaskarray(arrays[1])
    return [np.asarray(a)[~mask] for a in arrays]


def test_median_and_quartiles_per_bin():
    container = [ConstantProperty(1), ConstantProperty(2), ConstantProperty(10)]

    x, median, lower, upper, nb = log_median(
        container, "prop", "m", nb_points_per_decade=2
    )
    x, median, lower, upper, nb = _compressed(x, median, lower, upper, nb)

    assert len(x) > 0
    assert_allclose(median, 2)
    # Linear interpolation between the sorted values 1, 2, 10
    assert_allclose(lower, 1.5)
    assert_allclose(upper, 6)
    assert (nb == 3).all()


def test_two_measurements():
    """The median of two is their mean; the quartiles lie a quarter of the way
    from either value to the other."""
    x, median, lower, upper, nb = log_median(
        [ConstantProperty(1), ConstantProperty(3)], "prop", "m",
        nb_points_per_decade=2,
    )
    x, median, lower, upper, nb = _compressed(x, median, lower, upper, nb)

    assert_allclose(median, 2)
    assert_allclose(lower, 1.5)
    assert_allclose(upper, 2.5)
    assert (nb == 2).all()


def test_bins_count_only_the_measurements_that_cover_them():
    container = [
        ConstantProperty(1, xmin=0.1, xmax=10),
        ConstantProperty(5, xmin=0.1, xmax=10),
        # Covers only the upper decade
        ConstantProperty(100, xmin=1.5, xmax=10),
    ]

    x, median, lower, upper, nb = log_median(
        container, "prop", "m", nb_points_per_decade=2
    )
    x, median, lower, upper, nb = _compressed(x, median, lower, upper, nb)

    below, above = x < 1, x > 2
    assert (nb[below] == 2).all()
    assert_allclose(median[below], 3)
    assert (nb[above] == 3).all()
    assert_allclose(median[above], 5)
    # Quartiles enclose the median
    assert (lower <= median).all() and (median <= upper).all()


def test_a_single_measurement_is_its_own_median():
    x, median, lower, upper, nb = log_median(
        [ConstantProperty(7)], "prop", "m", nb_points_per_decade=2
    )
    x, median, lower, upper, nb = _compressed(x, median, lower, upper, nb)

    assert_allclose(median, 7)
    assert_allclose(lower, 7)
    assert_allclose(upper, 7)
    assert (nb == 1).all()


@pytest.mark.django_db
def test_migration_deprecates_the_dataset_results_of_the_averaged_workflows():
    from importlib import import_module

    from django.apps import apps

    migration = import_module(
        "topobank_statistics.migrations.0001_recompute_dataset_medians"
    )

    psd = "topobank_statistics.power_spectral_density"
    dataset_psd = SurfaceAnalysisFactory(workflow_name=psd, result=None)
    dataset_acf = SurfaceAnalysisFactory(
        workflow_name="topobank_statistics.autocorrelation", result=None
    )
    dataset_slope = SurfaceAnalysisFactory(
        workflow_name="topobank_statistics.scale_dependent_slope", result=None
    )
    measurement_psd = TopographyAnalysisFactory(workflow_name=psd, result=None)

    migration.deprecate_dataset_results(apps, None)

    def deprecated(result):
        return (
            WorkflowResult.objects.get(pk=result.pk).deprecation_time is not None
        )

    assert deprecated(dataset_psd)
    assert deprecated(dataset_acf)
    # Not a median of the measurements, and not a dataset
    assert not deprecated(dataset_slope)
    assert not deprecated(measurement_psd)
