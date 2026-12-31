import math

import numpy as np
import pint
import pytest
from numpy.testing import assert_allclose
from SurfaceTopography import NonuniformLineScan, Topography
from SurfaceTopography.Container.Averaging import log_average
from topobank.analysis.registry import get_workflow_names
from topobank.testing.utils import FakeTopographyModel

from topobank_statistics.workflows import (Autocorrelation,
                                           CurvatureDistribution,
                                           HeightDistribution,
                                           PowerSpectralDensity,
                                           RoughnessParameters,
                                           ScaleDependentCurvature,
                                           ScaleDependentSlope,
                                           SlopeDistribution,
                                           VariableBandwidth,
                                           _chauvenet_outlier_mask,
                                           _slope_outlier_report,
                                           _slope_outlier_stats)

from .helpers import run_implementation

EXPECTED_KEYS_FOR_DIST_ANALYSIS = sorted(
    ["name", "scalars", "xlabel", "ylabel", "xunit", "yunit", "series"]
)
# The slope distribution additionally reports outlier warnings (see #35).
EXPECTED_KEYS_FOR_SLOPE_DIST_ANALYSIS = sorted(
    ["name", "scalars", "xlabel", "ylabel", "xunit", "yunit", "series", "alerts"]
)
EXPECTED_KEYS_FOR_PLOT_CARD_ANALYSIS = sorted(
    [
        "alerts",
        "name",
        "xlabel",
        "ylabel",
        "xunit",
        "yunit",
        "xscale",
        "yscale",
        "series",
    ]
)


###############################################################################
# Tests for line scans
###############################################################################


def test_height_distribution_simple_line_scan():
    x = np.array((1, 2, 3))
    y = 2 * x

    t = NonuniformLineScan(x, y, unit="nm").detrend(detrend_mode="center")

    topography = FakeTopographyModel(t)

    result = run_implementation(
        HeightDistribution().topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_DIST_ANALYSIS

    assert result["name"] == "Height distribution"
    assert result["scalars"] == {
        "Mean Height": {"value": 0, "unit": "nm"},
        "RMS Height": {"value": math.sqrt(4.0 / 3), "unit": "nm"},
    }

    assert result["xlabel"] == "Height"
    assert result["ylabel"] == "Probability density"
    assert result["xunit"] == "nm"
    assert result["yunit"] == "nm⁻¹"

    assert len(result["series"]) == 2

    exp_bins = np.array([-1, 1])  # expected values for height bins
    exp_height_dist_values = [1.0 / 6, 2.0 / 6]  # expected values
    series0 = result["series"][0]
    np.testing.assert_almost_equal(series0["x"], exp_bins)
    np.testing.assert_almost_equal(series0["y"], exp_height_dist_values)

    # not testing gauss values yet since number of points is unknown
    # proposal: use a well tested function instead of own formula


def test_slope_distribution_simple_line_scan():
    x = np.array((1, 2, 3, 4))
    y = -2 * x

    t = NonuniformLineScan(x, y).detrend(detrend_mode="center")

    topography = FakeTopographyModel(t)

    result = run_implementation(
        SlopeDistribution(bins=3).topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_SLOPE_DIST_ANALYSIS

    assert result["name"] == "Slope distribution"
    assert result["scalars"] == {
        "Mean Slope (x direction)": dict(
            value=-2.0, unit="1"
        ),  # absolute value of slope
        "RMS Slope (x direction)": dict(value=2.0, unit="1"),  # absolute value of slope
    }

    assert result["xlabel"] == "Slope"
    assert result["ylabel"] == "Probability density"
    assert result["xunit"] == "1"
    assert result["yunit"] == "1"

    # The slope is constant (-2), so its standard deviation is zero and no
    # Gaussian-fit series is produced (only the histogram).
    assert len(result["series"]) == 1

    exp_bins = np.array([-2 - 1 / 1500, -2, -2 + 1 / 1500])  # for slopes
    exp_slope_dist_values = [0, 1500, 0]  # integral with dx=1/3 results to 1
    series0 = result["series"][0]
    np.testing.assert_almost_equal(series0["x"], exp_bins)
    np.testing.assert_almost_equal(series0["y"], exp_slope_dist_values)


def test_curvature_distribution_simple_line_scan():
    unit = "nm"
    x = np.arange(10)
    y = -2 * x**2  # constant curvature

    t = NonuniformLineScan(x, y, unit=unit).detrend(detrend_mode="center")
    topography = FakeTopographyModel(t)

    bins = np.array(
        (-4.75, -4.25, -3.75, -3.25)
    )  # special for this test in order to know results
    result = run_implementation(
        CurvatureDistribution(bins=bins).topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_DIST_ANALYSIS

    assert result["name"] == "Curvature distribution"

    assert pytest.approx(result["scalars"]["Mean Curvature"]["value"]) == -4
    assert pytest.approx(result["scalars"]["RMS Curvature"]["value"]) == 4
    assert result["scalars"]["Mean Curvature"]["unit"] == "{}⁻¹".format(unit)
    assert result["scalars"]["RMS Curvature"]["unit"] == "{}⁻¹".format(unit)

    assert result["xlabel"] == "Curvature"
    assert result["ylabel"] == "Probability density"
    assert result["xunit"] == "{}⁻¹".format(unit)
    assert result["yunit"] == unit

    assert len(result["series"]) == 2

    exp_bins = (bins[1:] + bins[:-1]) / 2
    exp_curv_dist_values = [0, 2, 0]

    # integral over dx= should be 1
    assert np.trapezoid(exp_curv_dist_values, exp_bins) == pytest.approx(1)

    series0 = result["series"][0]
    np.testing.assert_almost_equal(series0["x"], exp_bins)
    np.testing.assert_almost_equal(series0["y"], exp_curv_dist_values)

    # not testing gauss values yet since number of points is unknown
    # proposal: use a well tested function instead of own formula


def test_power_spectrum_simple_nonuniform_linescan():
    unit = "nm"
    x = np.arange(10)
    y = -2 * x**2  # constant curvature

    t = NonuniformLineScan(x, y, unit=unit).detrend(detrend_mode="center")
    topography = FakeTopographyModel(t)

    result = run_implementation(
        PowerSpectralDensity().topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_PLOT_CARD_ANALYSIS

    assert result["name"] == "Power-spectral density (PSD)"

    assert result["xlabel"] == "Wavevector"
    assert result["ylabel"] == "PSD"
    assert result["xunit"] == "{}⁻¹".format(unit)
    assert result["yunit"] == "{}³".format(unit)

    assert len(result["series"]) == 2

    s0, s1 = result["series"]

    assert s0["name"] == "1D PSD along x"
    assert s1["name"] == "1D PSD along x (incl. unreliable data)"

    # TODO Also check values here as integration test?


def test_autocorrelation_simple_nonuniform_topography():
    x = np.arange(5)
    h = 2 * x

    t = NonuniformLineScan(x, h, unit="nm").detrend("center")
    topography = FakeTopographyModel(t)

    result = run_implementation(
        Autocorrelation().topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_PLOT_CARD_ANALYSIS

    assert result["name"] == "Height-difference autocorrelation function (ACF)"

    # TODO Check result values for autocorrelation


def test_variable_bandwidth_simple_nonuniform_linescan():
    x = np.arange(5)
    h = 2 * x

    t = NonuniformLineScan(x, h, unit="nm").detrend("center")
    topography = FakeTopographyModel(t)

    result = run_implementation(
        VariableBandwidth().topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_PLOT_CARD_ANALYSIS

    assert result["name"] == "Variable-bandwidth analysis"
    # TODO Check result values for bandwidth


###############################################################################
# Tests for 2D topographies
###############################################################################


@pytest.fixture
def simple_linear_2d_topography():
    """Simple 2D topography, which is linear in y"""
    unit = "nm"
    y = np.arange(10).reshape((1, -1))
    x = np.arange(5).reshape((-1, 1))
    arr = -2 * y + 0 * x  # only slope in y direction
    t = Topography(arr, (5, 10), unit=unit).detrend("center")
    return t


def test_height_distribution_simple_2d_topography(simple_linear_2d_topography):
    exp_unit = simple_linear_2d_topography.unit
    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        HeightDistribution(bins=10).topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_DIST_ANALYSIS

    assert result["name"] == "Height distribution"

    assert pytest.approx(result["scalars"]["Mean Height"]["value"]) == 0.0
    assert pytest.approx(result["scalars"]["RMS Height"]["value"]) == np.sqrt(33)
    assert result["scalars"]["Mean Height"]["unit"] == exp_unit
    assert result["scalars"]["RMS Height"]["unit"] == exp_unit

    assert result["xlabel"] == "Height"
    assert result["ylabel"] == "Probability density"
    assert result["xunit"] == exp_unit
    assert result["yunit"] == "{}⁻¹".format(exp_unit)

    assert len(result["series"]) == 2

    exp_bins = np.array(
        [-8.1, -6.3, -4.5, -2.7, -0.9, 0.9, 2.7, 4.5, 6.3, 8.1]
    )  # for heights
    exp_height_dist_values = (
        np.ones((10,)) * 1 / (10 * 1.8)
    )  # each interval has width of 1.8, 10 intervals
    series0, series1 = result["series"]

    assert series0["name"] == "Height distribution"

    np.testing.assert_almost_equal(series0["x"], exp_bins)
    np.testing.assert_almost_equal(series0["y"], exp_height_dist_values)

    assert series1["name"] == "Gaussian fit"
    # TODO not testing gauss values yet since number of points is unknown
    # proposal: use a well tested function instead of own formula


def test_slope_distribution_simple_2d_topography(simple_linear_2d_topography):
    # resulting heights follow this function: h(x,y)=-4y+9
    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        SlopeDistribution(bins=3).topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_SLOPE_DIST_ANALYSIS

    assert result["name"] == "Slope distribution"

    assert pytest.approx(result["scalars"]["Mean Slope (x direction)"]["value"]) == 0.0
    assert pytest.approx(result["scalars"]["Mean Slope (y direction)"]["value"]) == -2.0
    assert pytest.approx(result["scalars"]["RMS Slope (x direction)"]["value"]) == 0.0
    assert pytest.approx(result["scalars"]["RMS Slope (y direction)"]["value"]) == 2.0

    for kind, dir in zip(["Mean", "RMS"], ["x", "y"]):
        assert result["scalars"][f"{kind} Slope ({dir} direction)"]["unit"] == "1"

    assert result["xlabel"] == "Slope"
    assert result["ylabel"] == "Probability density"
    assert result["xunit"] == "1"
    assert result["yunit"] == "1"

    # Both the x- and y-direction slopes are constant (0 and -2), so their
    # standard deviation is zero and no Gaussian-fit series is produced -- only
    # the two histogram series remain.
    assert len(result["series"]) == 2

    exp_bins_x = np.array([-1.0 / 1500, 0, 1.0 / 1500])  # for slopes
    exp_slope_dist_values_x = [0, 1500, 0]
    series0, series1 = result["series"]

    assert series0["name"] == "Slope distribution (x direction)"

    np.testing.assert_almost_equal(series0["x"], exp_bins_x)
    np.testing.assert_almost_equal(series0["y"], exp_slope_dist_values_x)

    exp_bins_y = np.array([-2 - 1.0 / 1500, -2, -2 + 1.0 / 1500])  # for slopes
    exp_slope_dist_values_y = [0, 1500, 0]

    assert series1["name"] == "Slope distribution (y direction)"

    np.testing.assert_almost_equal(series1["x"], exp_bins_y)
    np.testing.assert_almost_equal(series1["y"], exp_slope_dist_values_y)


def test_curvature_distribution_simple_2d_topography(simple_linear_2d_topography):
    unit = simple_linear_2d_topography.unit
    # resulting heights follow this function: h(x,y)=-4y+9

    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        CurvatureDistribution(bins=3).topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_DIST_ANALYSIS

    assert result["name"] == "Curvature distribution"

    assert pytest.approx(result["scalars"]["Mean Curvature"]["value"]) == 0.0
    assert pytest.approx(result["scalars"]["RMS Curvature"]["value"]) == 0.0
    assert result["scalars"]["Mean Curvature"]["unit"] == "{}⁻¹".format(unit)
    assert result["scalars"]["RMS Curvature"]["unit"] == "{}⁻¹".format(unit)

    assert result["xlabel"] == "Curvature"
    assert result["ylabel"] == "Probability density"
    assert result["xunit"] == "{}⁻¹".format(unit)
    assert result["yunit"] == unit

    # The curvature is constant (zero) for a linear topography, so its standard
    # deviation is zero and no Gaussian-fit series is produced.
    assert len(result["series"]) == 1

    s0 = result["series"][0]

    exp_bins = np.array([-1.0 / 1500, 0, 1.0 / 1500])  # for curvatures
    exp_curvature_dist_values = [0, 1500, 0]

    assert s0["name"] == "Curvature distribution"

    np.testing.assert_almost_equal(s0["x"], exp_bins)
    np.testing.assert_almost_equal(s0["y"], exp_curvature_dist_values)


def test_curvature_distribution_simple_2d_topography_periodic():
    unit = "nm"

    y = np.arange(100).reshape((1, -1))

    arr = np.sin(y / 2 / np.pi)  # only slope in y direction, second derivative is -sin

    t = Topography(arr, (100, 100), periodic=True, unit=unit).detrend("center")
    # resulting heights follow this function: h(x,y)=-2y+9

    topography = FakeTopographyModel(t)
    result = run_implementation(
        CurvatureDistribution(bins=3).topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_DIST_ANALYSIS

    assert result["name"] == "Curvature distribution"

    assert pytest.approx(result["scalars"]["Mean Curvature"]["value"]) == 0.0
    assert result["scalars"]["Mean Curvature"]["unit"] == "{}⁻¹".format(unit)


def test_power_spectrum_simple_2d_topography(simple_linear_2d_topography):
    unit = simple_linear_2d_topography.unit
    # resulting heights follow this function: h(x,y)=-2y+9

    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        PowerSpectralDensity().topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_PLOT_CARD_ANALYSIS

    assert result["name"] == "Power-spectral density (PSD)"

    assert result["xlabel"] == "Wavevector"
    assert result["ylabel"] == "PSD"
    assert result["xunit"] == "{}⁻¹".format(unit)
    assert result["yunit"] == "{}³".format(unit)

    assert len(result["series"]) == 6

    s0, s1, s2, s3, s4, s5 = result["series"]

    assert s0["name"] == "1D PSD along x"
    assert s1["name"] == "1D PSD along y"
    assert s2["name"] == "q/π × 2D PSD"
    assert s3["name"] == "1D PSD along x (incl. unreliable data)"
    assert s4["name"] == "1D PSD along y (incl. unreliable data)"
    assert s5["name"] == "q/π × 2D PSD (incl. unreliable data)"

    # TODO Also check values here as integration test?


def test_autocorrelation_simple_2d_topography(simple_linear_2d_topography):
    # resulting heights follow this function: h(x,y)=-2y+9
    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        Autocorrelation().topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_PLOT_CARD_ANALYSIS

    assert result["name"] == "Height-difference autocorrelation function (ACF)"

    # TODO Check result values for autocorrelation


def test_scale_dependent_slope_simple_2d_topography(simple_linear_2d_topography):
    # resulting heights follow this function: h(x,y)=-2y+9
    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        ScaleDependentSlope().topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_PLOT_CARD_ANALYSIS

    assert result["name"] == "Scale-dependent slope"

    # ScaleDependentSlope emits series named "Slope in x-direction",
    # "Slope in y-direction" and "Gradient" (see the xname/yname arguments in
    # ScaleDependentSlope.topography_implementation). For h(x,y) = -2y + 9 the
    # slope in y-direction has magnitude 2 everywhere and the slope in
    # x-direction is 0 everywhere.
    series_by_name = {dataset["name"]: dataset for dataset in result["series"]}

    # Only reliable scales carry finite values; unreliable scales are NaN. We
    # assert on the finite entries (there must be at least one).
    assert "Slope in y-direction" in series_by_name
    slope_y = np.asarray(series_by_name["Slope in y-direction"]["y"])
    finite_y = slope_y[np.isfinite(slope_y)]
    assert len(finite_y) > 0
    np.testing.assert_almost_equal(finite_y, 2 * np.ones_like(finite_y))

    assert "Slope in x-direction" in series_by_name
    slope_x = np.asarray(series_by_name["Slope in x-direction"]["y"])
    finite_x = slope_x[np.isfinite(slope_x)]
    assert len(finite_x) > 0
    np.testing.assert_almost_equal(finite_x, np.zeros_like(finite_x))


def test_variable_bandwidth_simple_2d_topography(simple_linear_2d_topography):
    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        VariableBandwidth().topography_implementation, topography
    )

    assert sorted(result.keys()) == EXPECTED_KEYS_FOR_PLOT_CARD_ANALYSIS

    assert result["name"] == "Variable-bandwidth analysis"
    # TODO Check result values for bandwidth


def test_roughness_parameters(simple_linear_2d_topography):
    unit = simple_linear_2d_topography.unit
    inverse_unit = "{}⁻¹".format(unit)
    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        RoughnessParameters().topography_implementation, topography
    )

    ureg = pint.UnitRegistry()
    ureg.formatter.default_format = "~P"

    expected = [
        {
            "quantity": "RMS height",
            "direction": "x",
            "from": "profile (1D)",
            "symbol": "Rq",
            "value": 0,
            "unit": unit,
        },
        {
            "quantity": "RMS height",
            "direction": "y",
            "from": "profile (1D)",
            "symbol": "Rq",
            "value": 5.74456264,
            "unit": unit,
        },
        {
            "quantity": "RMS height",
            "direction": None,
            "from": "area (2D)",
            "symbol": "Sq",
            "value": np.sqrt(33),
            "unit": unit,
        },
        {
            "quantity": "RMS curvature",
            "direction": "y",
            "from": "profile (1D)",
            "symbol": "",
            "value": 0,
            "unit": inverse_unit,
        },
        {
            "quantity": "RMS curvature",
            "direction": None,
            "from": "area (2D)",
            "symbol": "",
            "value": 0,
            "unit": inverse_unit,
        },
        {
            "quantity": "RMS curvature",
            "direction": "x",
            "from": "profile (1D)",
            "symbol": "",
            "value": 0,
            "unit": inverse_unit,
        },
        {
            "quantity": "RMS slope",
            "direction": "x",
            "from": "profile (1D)",
            "symbol": "R&Delta;q",
            "value": 0,
            "unit": 1,
        },
        {
            "quantity": "RMS slope",
            "direction": "y",
            "from": "profile (1D)",
            "symbol": "R&Delta;q",
            "value": 2,
            "unit": 1,
        },
        {
            "quantity": "RMS gradient",
            "direction": None,
            "from": "area (2D)",
            "symbol": "",
            "value": 2,
            "unit": 1,
        },
        {
            "quantity": "Bandwidth: lower bound",
            "direction": None,
            "from": "area (2D)",
            "symbol": "",
            "value": 1.0,
            "unit": unit,
        },
        {
            "quantity": "Bandwidth: upper bound",
            "direction": None,
            "from": "area (2D)",
            "symbol": "",
            "value": 7.5,
            "unit": unit,
        },
    ]

    # Look whether all fields are included
    assert len(result) == len(expected)

    # compare all fields in detail
    for exp, actual in zip(expected, result):
        assert_allclose(
            exp["value"],
            actual["value"],
            atol=1e-14,
            err_msg=f"Different values: exp: {exp}, actual: {actual}",
        )
        del exp["value"]
        del actual["value"]
        assert exp == actual


###############################################################################
# Testing analysis functions for surfaces
###############################################################################


@pytest.fixture
def simple_surface():
    class WrapTopography:
        name = "a measurement"

        def __init__(self, t):
            self._t = t

        def read(self):
            return self._t

    class WrapRequest:
        def __init__(self, c):
            self._c = c

        def all(self):
            return self._c

        def filter(self, resolution_y__isnull=None, unit__isnull=None):
            # Maps have a y resolution, line scans do not
            return [
                t for t in self._c
                if (resolution_y__isnull is None or (t.read().dim == 2) != resolution_y__isnull)
                and (unit__isnull is None or (t.read().unit is None) == unit__isnull)
            ]

    class WrapSurface:
        name = "simple surface"

        def __init__(self, c):
            self._c = c

        @property
        def topography_set(self):
            return WrapRequest(self._c)

    nx, ny = 113, 123
    sx, sy = 1, 1
    lx = 0.3
    topographies = [
        Topography(
            np.resize(np.sin(np.arange(nx) * sx * 2 * np.pi / (nx * lx)), (nx, ny)),
            (sx, sy),
            periodic=False,
            unit="um",
        )
    ]

    nx = 278
    sx = 100
    lx = 2
    x = np.arange(nx) * sx / nx
    topographies += [NonuniformLineScan(x, np.cos(x * np.pi / lx), unit="nm")]

    return WrapSurface([WrapTopography(t) for t in topographies])


def test_psd_for_surface(simple_surface):
    """Testing PSD for an artificial surface."""

    result = run_implementation(
        PowerSpectralDensity(nb_points_per_decade=3).surface_implementation, simple_surface
    )

    expected_result = {
        "name": "Power-spectral density (PSD)",
        "xlabel": "Wavevector",
        "ylabel": "PSD",
        "xunit": "nm⁻¹",
        "yunit": "nm³",
        "xscale": "log",
        "yscale": "log",
        "series": [
            {
                "name": "1D PSD along x",
                # This is a pure regression test
                "x": [0.006283185307179587, 0.015707963267948967, 0.034557519189487726, 0.06920568840875621, 0.15887705408073644, 0.31465784052277346, 0.7246512610106098, 1.5753288282839346, 3.4342168456589777, 7.404045492934494, 13.799880535767269],  # noqa: E501
                "y": [785354.8108975303, 144562.14027628762, 98095.21088683858, 359420.9020345112, 5352525.564547573, 1219073.7331047491, 2.7116710936184714e-08, 1.2428327153320102, 4.947265059685546e-09, 4.54748025599268e-13, 1.7539697832705194e-05],  # noqa: E501
            }
        ],
        "alerts": [],
    }

    for k in ["name", "xunit", "yunit", "xlabel", "ylabel", "xscale", "yscale"]:
        assert expected_result[k] == result[k]

    assert expected_result["series"][0]["name"] == result["series"][0]["name"]

    x_actual = result["series"][0]["x"]
    if hasattr(x_actual, "compressed"):
        x_actual = x_actual.compressed()
    y_actual = result["series"][0]["y"]
    if hasattr(y_actual, "compressed"):
        y_actual = y_actual.compressed()
    assert_allclose(expected_result["series"][0]["x"], x_actual, rtol=1e-6)
    assert_allclose(expected_result["series"][0]["y"], y_actual, rtol=1e-6)

    # The median of the measurements, with its quartiles and the number of
    # measurements in each bin (topobank#1203, #1221)
    assert result["aggregate"] == "median"
    series = result["series"][0]
    assert len(series["y_lower_quartile"]) == len(series["y"])
    y, lower, upper, nb = (
        np.ma.compressed(series[key])
        for key in ("y", "y_lower_quartile", "y_upper_quartile", "nb_measurements")
    )
    assert (lower <= y).all() and (y <= upper).all()
    assert set(nb.tolist()) <= {1, 2}


@pytest.mark.parametrize(
    "workflow,kwargs,xname,yname,function_name",
    [
        (PowerSpectralDensity, dict(nb_points_per_decade=3), "1D PSD along x",
         "1D PSD along y", "power_spectrum_from_profile"),
        (Autocorrelation, dict(nb_points_per_decade=3), "Along x", "Along y",
         "autocorrelation_from_profile"),
        (VariableBandwidth, {}, "Profile decomposition along x",
         "Profile decomposition along y", "variable_bandwidth_from_profile"),
    ],
)
def test_surface_average_along_y(simple_surface, workflow, kwargs, xname, yname,
                                 function_name):
    """The average along y covers the maps only (topobank-statistics#31)."""
    result = run_implementation(
        workflow(**kwargs).surface_implementation, simple_surface
    )

    names = [s["name"] for s in result["series"]]
    assert names == [xname, yname]
    assert result["series"][1]["visible"] is False
    assert result["alerts"] == []

    # The only map of the fixture is the first measurement; along y, it alone
    # makes up the average
    (topography_map,) = simple_surface.topography_set.filter(resolution_y__isnull=False)
    unit = result["xunit"].replace("⁻¹", "")
    x_expected, y_expected = log_average(
        [topography_map.read().transpose()], function_name, unit,
        nb_points_per_decade=kwargs.get("nb_points_per_decade", 10),
    )
    finite = np.isfinite(y_expected)
    assert_allclose(result["series"][1]["x"], x_expected[finite])
    assert_allclose(result["series"][1]["y"], y_expected[finite])


def test_average_along_y_is_hidden_where_along_x_fails(simple_surface, monkeypatch):
    """Visibility follows the direction, not which series came out first."""
    from SurfaceTopography.Exceptions import CannotPerformAnalysisError

    import topobank_statistics.workflows as workflows

    def log_median(container, *args, **kwargs):
        if not isinstance(container, workflows.TransposedContainerProxy):
            raise CannotPerformAnalysisError("Not along x.")
        return workflows_log_median(container, *args, **kwargs)

    workflows_log_median = workflows.log_median
    monkeypatch.setattr(workflows, "log_median", log_median)
    # The alert names the dataset
    simple_surface.name = "Dataset"

    result = run_implementation(
        PowerSpectralDensity(nb_points_per_decade=3).surface_implementation, simple_surface
    )

    (series,) = result["series"]
    assert series["name"] == "1D PSD along y"
    assert series["visible"] is False
    assert len(result["alerts"]) == 1


def test_surface_of_line_scans_has_no_average_along_y(simple_surface):
    line_scans = [t for t in simple_surface.topography_set.all() if t.read().dim == 1]
    simple_surface._c = line_scans

    result = run_implementation(
        PowerSpectralDensity(nb_points_per_decade=3).surface_implementation, simple_surface
    )

    assert [s["name"] for s in result["series"]] == ["1D PSD along x"]


def test_autocorrelation_for_surface(simple_surface):
    """Testing autocorrelation for an artificial surface."""

    result = run_implementation(
        Autocorrelation(nb_points_per_decade=3).surface_implementation, simple_surface
    )

    expected_result = {
        "name": "Height-difference autocorrelation function (ACF)",
        "xlabel": "Distance",
        "ylabel": "ACF",
        "xunit": "nm",
        "yunit": "nm²",
        "xscale": "log",
        "yscale": "log",
        "series": [
            {
                "name": "Along x",
                # This is a pure regression test
                "x": [0.32397492410695716, 0.7199442757932383, 1.5478801929554622, 3.3837380962282197, 8.096494567607461, 16.822940376534007, 34.9777776632855, 74.34577614137652, 159.2920353982301, 345.1327433628319, 734.5132743362831],  # noqa: E501
                "y": [0.06372497103078043, 0.2788402087127605, 0.7872058695142732, 0.34797157703429615, 290951.0370377805, 435389.7450499249, 210478.7983977633, 245441.5472578063, 512372.95426042716, 495115.3763731446, 509217.029895806],  # noqa: E501
            }
        ],
    }

    for k in ["name", "xunit", "yunit", "xlabel", "ylabel", "xscale", "yscale"]:
        assert expected_result[k] == result[k]

    assert expected_result["series"][0]["name"] == result["series"][0]["name"]

    x_actual = result["series"][0]["x"]
    if hasattr(x_actual, "compressed"):
        x_actual = x_actual.compressed()
    y_actual = result["series"][0]["y"]
    if hasattr(y_actual, "compressed"):
        y_actual = y_actual.compressed()
    assert_allclose(expected_result["series"][0]["x"], x_actual, rtol=1e-6)
    assert_allclose(expected_result["series"][0]["y"], y_actual, rtol=1e-6)


def test_variable_bandwidth_for_surface(simple_surface):
    """Testing variable bandwidth for an artificial surface."""

    result = run_implementation(
        VariableBandwidth().surface_implementation, simple_surface
    )

    expected_result = {
        "name": "Variable-bandwidth analysis",
        "xlabel": "Bandwidth",
        "ylabel": "RMS height",
        "xunit": "nm",
        "yunit": "nm",
        "xscale": "log",
        "yscale": "log",
        "series": [
            {
                "name": "Profile decomposition along x",
                # This is a pure regression test
                "x": [0.7784397482014388, 1.5568794964028776, 3.113758992805755, 6.22751798561151, 12.45503597122302, 24.91007194244604, 49.82014388489208, 62.49999999999999, 99.64028776978417, 124.99999999999999, 249.99999999999997, 499.99999999999994, 999.9999999999999],  # noqa: E501
                "y": [0.035016794484155955, 0.13042322540284756, 0.42378460356233527, 0.666286155705325, 0.6774047803405723, 0.685617939747381, 0.6874945277997337, 667.8760074868184, 0.6875201018679227, 700.8751619543367, 707.0114455170898, 708.1022933766853, 708.5611266275412],  # noqa: E501
            }
        ],
    }

    for k in ["name", "xunit", "yunit", "xlabel", "ylabel", "xscale", "yscale"]:
        assert expected_result[k] == result[k]

    assert expected_result["series"][0]["name"] == result["series"][0]["name"]

    x_actual = result["series"][0]["x"]
    if hasattr(x_actual, "compressed"):
        x_actual = x_actual.compressed()
    y_actual = result["series"][0]["y"]
    if hasattr(y_actual, "compressed"):
        y_actual = y_actual.compressed()
    assert_allclose(expected_result["series"][0]["x"], x_actual, rtol=1e-6)
    assert_allclose(expected_result["series"][0]["y"], y_actual, rtol=1e-6)


def test_scale_dependent_slope_for_surface(simple_surface):
    """Testing scale-dependent slope for an artificial surface."""

    result = run_implementation(
        ScaleDependentSlope(nb_points_per_decade=3).surface_implementation, simple_surface
    )

    expected_result = {
        "name": "Scale-dependent slope",
        "xlabel": "Distance",
        "ylabel": "Slope",
        "xunit": "nm",
        "yunit": "1",
        "xscale": "log",
        "yscale": "log",
        "series": [
            {
                "name": "Slope in x-direction",
                # This is a pure regression test
                "x": [
                    0.464159,
                    1.0,
                    2.154435,
                    4.641589,
                    10.0,
                    21.544347,
                    46.415888,
                    100.0,
                    215.443469,
                    464.158883,
                ],
                "y": [
                    1.060357,
                    0.975031,
                    0.633874,
                    0.143609,
                    74.384165,
                    33.003073,
                    16.146693,
                    2.761759,
                    5.296848,
                    1.332137,
                ],
            }
        ],
    }

    for k in ["name", "xunit", "yunit", "xlabel", "ylabel", "xscale", "yscale"]:
        assert expected_result[k] == result[k]

    assert expected_result["series"][0]["name"] == result["series"][0]["name"]
    assert_allclose(
        expected_result["series"][0]["x"], result["series"][0]["x"], atol=1e-6
    )
    assert_allclose(
        expected_result["series"][0]["y"], result["series"][0]["y"], atol=1e-6
    )


def test_registered_workflows():
    available_funcs_names = get_workflow_names()

    expected_funcs_names = [
        "topobank_statistics.height_distribution",
        "topobank_statistics.slope_distribution",
        "topobank_statistics.curvature_distribution",
        "topobank_statistics.power_spectral_density",
        "topobank_statistics.autocorrelation",
        "topobank_statistics.variable_bandwidth",
        "topobank_statistics.roughness_parameters",
        "topobank_statistics.scale_dependent_slope",
        "topobank_statistics.scale_dependent_curvature",
    ]

    for efn in expected_funcs_names:
        assert efn in available_funcs_names


def test_chauvenet_outlier_mask_flags_extreme_values():
    # A well-behaved spread with three injected extreme outliers.
    normal = np.linspace(-1.0, 1.0, 1000)
    arr = np.concatenate([normal, [50.0, -60.0, 45.0]])

    mask, z_c = _chauvenet_outlier_mask(arr)

    # Only the three injected spikes are flagged; the bulk is not.
    assert mask.sum() == 3
    assert mask[-3:].all()
    assert not mask[:1000].any()
    # Threshold grows like sqrt(2 ln N); a few sigma for ~1000 points.
    assert 3.0 < z_c < 4.0


def test_chauvenet_outlier_mask_no_false_positives_on_clean_data():
    # Symmetric, bounded data without outliers.
    arr = np.sin(np.linspace(0, 20 * np.pi, 5000))
    mask, _ = _chauvenet_outlier_mask(arr)
    assert not mask.any()


def test_chauvenet_outlier_mask_degenerate_inputs():
    # Too few points and constant data yield no outliers (no crash).
    mask, z_c = _chauvenet_outlier_mask(np.array([1.0, 2.0]))
    assert not mask.any()
    mask, z_c = _chauvenet_outlier_mask(np.full(100, 3.0))
    assert not mask.any()


def test_slope_outlier_report_reports_trimmed_rms():
    slopes = np.concatenate([np.linspace(-0.5, 0.5, 1000), [30.0]])
    extra, alert = _slope_outlier_report(slopes, "x direction", "test topography")

    assert alert is not None
    assert alert["alert_class"] == "alert-warning"
    key = "RMS Slope, outliers excluded (x direction)"
    assert key in extra
    rms_full = np.sqrt(np.mean(slopes**2))
    # The trimmed RMS excludes the spike and is much smaller than the full RMS.
    assert extra[key]["value"] < rms_full
    np.testing.assert_allclose(
        extra[key]["value"], np.sqrt(np.mean(slopes[:-1] ** 2)), rtol=1e-6
    )


def test_slope_outlier_report_clean_data_no_alert():
    slopes = np.linspace(-0.5, 0.5, 1000)
    extra, alert = _slope_outlier_report(slopes, "x direction", "test topography")
    assert alert is None
    assert extra == {}


def test_slope_outlier_stats_reports_trimmed_and_none_when_clean():
    slopes = np.concatenate([np.linspace(-0.5, 0.5, 1000), [30.0, -25.0]])
    stats = _slope_outlier_stats(slopes)
    assert stats is not None
    assert stats["n_outliers"] == 2
    assert stats["rms_trimmed"] < stats["rms_full"]
    np.testing.assert_allclose(
        stats["rms_trimmed"], np.sqrt(np.mean(slopes[:1000] ** 2)), rtol=1e-6
    )
    # Clean, bounded data has no outliers.
    assert _slope_outlier_stats(np.linspace(-0.5, 0.5, 1000)) is None


def test_roughness_parameters_reports_trimmed_rms_slope_with_outlier():
    # A surface with a spread of slopes (sinusoid along x) plus one strong
    # spike, which produces a Chauvenet outlier in the x-direction slope.
    nx, ny = 200, 20
    heights = np.sin(np.arange(nx) / 3.0).reshape((nx, 1)).repeat(ny, axis=1)
    heights[100, :] += 500.0  # steep local feature -> outlier slopes
    t = Topography(heights, physical_sizes=(nx, ny), unit="nm")
    topography = FakeTopographyModel(t)

    result = run_implementation(
        RoughnessParameters().topography_implementation, topography
    )

    trimmed = [r for r in result if r["quantity"] == "RMS slope, outliers excluded"]
    raw = {r["direction"]: r for r in result if r["quantity"] == "RMS slope"}

    assert len(trimmed) >= 1  # at least the x direction is flagged
    for row in trimmed:
        # The trimmed RMS slope is smaller than the raw one in the same direction.
        assert row["value"] < raw[row["direction"]]["value"]


def test_roughness_parameters_no_trimmed_row_when_clean(simple_linear_2d_topography):
    # Constant slopes -> no outliers -> no "outliers excluded" rows.
    topography = FakeTopographyModel(simple_linear_2d_topography)
    result = run_implementation(
        RoughnessParameters().topography_implementation, topography
    )
    assert not [r for r in result if r["quantity"] == "RMS slope, outliers excluded"]


def test_power_spectral_density_download_readme_states_wavevector_convention():
    """Downloads say that wavevectors include the factor 2π (topobank#373)."""
    from topobank_statistics.workflows import PowerSpectralDensity

    readme = PowerSpectralDensity.Meta.download_readme
    assert "q = 2π/λ" in readme


@pytest.mark.django_db
def test_series_are_written_into_files_of_their_own():
    """Each data series goes into a file of its own, which the result names
    and the browser fetches from storage."""
    from topobank.files.models import Manifest
    from topobank.testing.factories import ManifestSetFactory
    from topobank.testing.utils import AnalysisResultMock

    x = np.array((1, 2, 3, 4, 5))
    t = NonuniformLineScan(x, 2 * x**2, unit="nm").detrend(detrend_mode="center")
    analysis = AnalysisResultMock(FakeTopographyModel(t), folder=ManifestSetFactory())

    result = PowerSpectralDensity().topography_implementation(analysis)

    assert [entry["file"] for entry in result["series"]] == [
        f"series-{i}.json" for i in range(len(result["series"]))
    ]
    for entry in result["series"]:
        manifest = Manifest.objects.get(folder=analysis.folder, filename=entry["file"])
        assert manifest.kind == "der"
        assert manifest.confirmed_at is not None
        series = analysis.folder.read_json(entry["file"])
        assert series["name"] == entry["name"]
        assert entry["nbDataPoints"] == len(series["x"])


@pytest.mark.parametrize(
    "workflow",
    [
        PowerSpectralDensity(nb_points_per_decade=3),
        Autocorrelation(nb_points_per_decade=3),
        VariableBandwidth(),
        ScaleDependentSlope(nb_points_per_decade=3),
        ScaleDependentCurvature(nb_points_per_decade=3),
    ],
)
def test_surface_leaves_out_measurements_without_unit(simple_surface, workflow):
    """Files of x,y,z points carry no unit and the user may not have set one.
    Such a measurement used to fail the summary of its whole dataset."""
    expected = run_implementation(workflow.surface_implementation, simple_surface)

    measurements = simple_surface.topography_set.all()
    unitless = type(measurements[0])(Topography(np.random.default_rng(1).random((16, 16)), (1, 1)))
    unitless.name = "no unit"
    simple_surface._c = measurements + [unitless]
    result = run_implementation(workflow.surface_implementation, simple_surface)

    assert [s["name"] for s in result["series"]] == [s["name"] for s in expected["series"]]
    for series, expected_series in zip(result["series"], expected["series"]):
        assert_allclose(series["y"], expected_series["y"])
    assert result["xunit"] == expected["xunit"]
    (alert,) = [a for a in result["alerts"] if a not in expected["alerts"]]
    assert "'no unit' has no length unit" in alert["message"]


@pytest.mark.parametrize(
    "workflow",
    [
        PowerSpectralDensity(nb_points_per_decade=3),
        ScaleDependentCurvature(nb_points_per_decade=3),
    ],
)
@pytest.mark.parametrize("nb_unitless", [0, 1])
def test_surface_without_usable_measurements(simple_surface, workflow, nb_unitless):
    """A dataset without measurements, or with none that has a unit, has
    nothing to summarize. It used to fail on the unit of the axes."""
    measurements = simple_surface.topography_set.all()
    unitless = type(measurements[0])(Topography(np.random.default_rng(1).random((16, 16)), (1, 1)))
    simple_surface._c = [unitless] * nb_unitless

    result = run_implementation(workflow.surface_implementation, simple_surface)

    assert result["series"] == []
    assert result["xunit"] == "" and result["yunit"] == ""
    assert len(result["alerts"]) == nb_unitless + 1
    assert "nothing to summarize" in result["alerts"][-1]["message"]
