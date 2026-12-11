"""Have the results of datasets computed again, as medians.

The PSD, autocorrelation and variable-bandwidth analyses of a dataset used to
be the mean over its measurements; they are now the median, with quartiles.
Marking the existing results as deprecated makes TopoBank compute them again
the next time they are shown, and its custodian delete the old ones.
"""

from django.db import migrations
from django.utils import timezone

WORKFLOWS = [
    "topobank_statistics.power_spectral_density",
    "topobank_statistics.autocorrelation",
    "topobank_statistics.variable_bandwidth",
]


def deprecate_dataset_results(apps, schema_editor):
    WorkflowResult = apps.get_model("analysis", "WorkflowResult")
    WorkflowResult.objects.filter(
        workflow_name__in=WORKFLOWS,
        subject_surface__isnull=False,
        deprecation_time__isnull=True,
    ).update(deprecation_time=timezone.now())


class Migration(migrations.Migration):
    dependencies = [
        ("analysis", "0064_backfill_subject_hash"),
    ]

    operations = [
        migrations.RunPython(deprecate_dataset_results, migrations.RunPython.noop),
    ]
