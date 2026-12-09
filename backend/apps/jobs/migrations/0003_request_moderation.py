from django.db import migrations, models

STATUS_CHOICES = [("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")]


class Migration(migrations.Migration):
    """Request moderation: staff approve client requests before workers can see them.

    The requests that already exist were published before moderation existed, so they are
    added as "approved" (workers keep seeing them). The default then becomes "pending" for
    every new request.
    """

    dependencies = [
        ("jobs", "0002_application"),
    ]

    operations = [
        migrations.AddField(
            model_name="jobrequest",
            name="moderation_status",
            field=models.CharField(choices=STATUS_CHOICES, default="approved", max_length=20),
        ),
        migrations.AlterField(
            model_name="jobrequest",
            name="moderation_status",
            field=models.CharField(choices=STATUS_CHOICES, default="pending", max_length=20),
        ),
        migrations.AddField(
            model_name="jobrequest",
            name="rejection_reason",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="jobrequest",
            name="reviewed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="jobrequest",
            name="reviewed_by_user_id",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name="jobrequest",
            index=models.Index(
                fields=["moderation_status", "updated_at"], name="jobreq_moderation_idx"
            ),
        ),
    ]
