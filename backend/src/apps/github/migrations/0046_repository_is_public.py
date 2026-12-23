from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("github", "0045_repository_contribution_sync_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="repository",
            name="is_public",
            field=models.BooleanField(default=False, verbose_name="Is confirmed public"),
        ),
    ]
