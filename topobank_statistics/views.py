import copy
import math

from django.urls import reverse

from django.db import transaction
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.decorators import api_view
from rest_framework.response import Response
from topobank_rest_api.analysis.v1.controller import AnalysisController

from .utils import round_to_significant_digits

NUM_SIGNIFICANT_DIGITS_RMS_VALUES = 5


@extend_schema(
    description="Get roughness parameters card view data",
    request=None,
    responses=OpenApiTypes.OBJECT,
)
@api_view(['GET'])
@transaction.non_atomic_requests
def roughness_parameters_card_view(request, **kwargs):
    def _convert_value(v):
        if v is not None:
            if math.isnan(v):
                v = None  # will be interpreted as null in JS, replace there with NaN!
                # It's not easy to pass NaN as JSON:
                # https://stackoverflow.com/questions/15228651/how-to-parse-json-string-containing-nan-in-node-js
            elif math.isinf(v):
                return 'infinity'
            else:
                # convert float32 to float, round to fixed number of significant digits
                v = round_to_significant_digits(float(v), NUM_SIGNIFICANT_DIGITS_RMS_VALUES)
        return v

    controller = AnalysisController.from_request(request, **kwargs)

    #
    # Trigger missing analyses (consistent with the series and contact-mechanics
    # card views); otherwise datasets that were never analyzed report no results.
    #
    controller.trigger_missing_analyses()

    #
    # Filter only successful ones
    #
    analyses_success = controller.get(['su'], True)

    #
    # Basic context data
    #
    context = controller.get_context(request=request)

    data = []
    for analysis in analyses_success:
        # The rows sit at the top level of the result file, which has no data
        # series to fetch: the metadata is the whole result, and it may come
        # from the database instead of the object store. A copy, since the rows
        # are changed below and the metadata is cached on the instance.
        analysis_result = copy.deepcopy(analysis.result_metadata)

        for d in analysis_result:
            d['value'] = _convert_value(d['value'])

            if not d['direction']:
                d['direction'] = ''
            if not d['from']:
                d['from'] = ''
            if not d['symbol']:
                d['symbol'] = ''

            # put topography in every line
            topo = analysis.subject
            d.update(dict(topography_name=topo.name,
                          topography_url=reverse("manager:topography-api-detail", kwargs={"pk": topo.pk})))

        data.extend(analysis_result)

    #
    # find out all existing keys while keeping order
    #
    all_keys = []
    for d in data:
        for k in d.keys():
            if k not in all_keys:
                all_keys.append(k)

    #
    # make sure every dict has all keys
    #
    for k in all_keys:
        for d in data:
            d.setdefault(k)

    #
    # create table
    #
    context['tableData'] = data

    #
    # Return context
    #
    return Response(context)
