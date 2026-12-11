"""Median and quartiles of a property over the measurements of a dataset."""

import logging
import warnings
from collections import defaultdict

import numpy as np
from SurfaceTopography.Exceptions import NoReliableDataError, UndefinedDataError
from SurfaceTopography.Support.Regression import resample

_log = logging.getLogger(__name__)


def log_median(container, function_name, unit, nb_points_per_decade=10,
               reliable=True, progress_callback=None, **kwargs):
    r"""
    Median and quartiles of a property over the measurements of a container, on
    a logarithmic grid.

    Each measurement is binned exactly as in SurfaceTopography's
    `log_average`: its property `function_name` (computed in `unit`, without
    resampling) is bin-averaged onto logarithmically spaced bins that start at
    a full decade, with `nb_points_per_decade` bins per decade, so the bins of
    all measurements line up. In every bin, the measurements that have data
    there are then summarized by their median and their quartiles (the 25th
    and 75th percentile, linearly interpolated), instead of their mean.

    A bin with a single measurement has all three equal to its value; with two,
    the median is their mean and the quartiles lie a quarter of the way from
    either value to the other.

    Parameters
    ----------
    container : iterable of SurfaceTopography topographies
        The measurements.
    function_name : str
        Property of a topography to summarize, e.g. 'power_spectrum_from_profile'.
    unit : str
        Length unit all measurements are converted to.
    nb_points_per_decade : int, optional
        Number of bins per decade. (Default: 10)
    reliable : bool, optional
        Only use data deemed reliable. (Default: True)
    progress_callback : func, optional
        Called with the index of the measurement and the number of
        measurements. (Default: None)
    **kwargs
        Passed on to `function_name`.

    Returns
    -------
    x : np.ma.MaskedArray
        Abscissa of each bin, the mean of the measurements' bin abscissae
        (which agree up to the spread of the data within the bin).
    median : np.ma.MaskedArray
        Median of the property in each bin.
    lower_quartile : np.ma.MaskedArray
        25th percentile of the property in each bin.
    upper_quartile : np.ma.MaskedArray
        75th percentile of the property in each bin.
    nb_measurements : np.ma.MaskedArray of int
        Number of measurements with data in each bin.

    Bins without data are masked, as by `log_average`.

    Raises
    ------
    NoReliableDataError
        If no measurement contributes data.
    """
    results = defaultdict(list)
    nb_topographies = len(container)
    for i, topography in enumerate(container):
        if progress_callback is not None:
            progress_callback(i, nb_topographies)

        topography = topography.to_unit(unit)

        func = getattr(topography, function_name)
        try:
            x, y = func(reliable=reliable, resampling_method=None, **kwargs)
            has_data = True
        except (NoReliableDataError, UndefinedDataError):
            has_data = False

        if has_data:
            m = x > 0
            has_data = np.sum(m) >= 1
        if not has_data:
            _log.warning(f"Topography {topography} contributes no data to median.")
            continue
        lower, upper = np.min(x[m]), np.max(x)
        lower_decade = int(np.floor(np.log10(lower)))
        upper_decade = int(np.ceil(np.log10(upper)))

        collocation_points, bin_edges, resampled_y, variance = resample(
            x, y, collocation="log", min_value=10**lower_decade,
            max_value=10**upper_decade,
            nb_points=(upper_decade - lower_decade) * nb_points_per_decade + 1,
        )

        for j, (xval, yval) in enumerate(zip(collocation_points, resampled_y)):
            results[lower_decade * nb_points_per_decade + j] += [(xval, yval)]

    if progress_callback is not None:
        progress_callback(nb_topographies, nb_topographies)

    if len(results) == 0:
        raise NoReliableDataError("Container contains no reliable data.")

    # One entry per bin from the lowest to the highest with data, as
    # `log_average` returns them; bins without data are masked
    sorted_keys = sorted(results.keys())
    min_key = sorted_keys[0]
    n_bins = sorted_keys[-1] - min_key + 1
    x_out = np.ma.zeros(n_bins)
    median = np.ma.zeros(n_bins)
    lower_quartile = np.ma.zeros(n_bins)
    upper_quartile = np.ma.zeros(n_bins)
    nb_measurements = np.ma.zeros(n_bins, dtype=int)
    mask = np.ones(n_bins, dtype=bool)
    for key in sorted_keys:
        idx = key - min_key
        # Masked values are converted to NaN; suppress the warning
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            vals = np.array(results[key], dtype=float)
        valid = np.isfinite(vals[:, 0]) & np.isfinite(vals[:, 1])
        if not valid.any():
            continue
        q25, q50, q75 = np.percentile(vals[valid, 1], [25, 50, 75])
        x_out[idx] = np.mean(vals[valid, 0])
        median[idx] = q50
        lower_quartile[idx] = q25
        upper_quartile[idx] = q75
        nb_measurements[idx] = int(valid.sum())
        mask[idx] = False

    for array in (x_out, median, lower_quartile, upper_quartile, nb_measurements):
        array.mask = mask
    return x_out, median, lower_quartile, upper_quartile, nb_measurements
