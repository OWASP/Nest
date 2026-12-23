from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("github", "0046_repository_is_public"),
    ]

    operations = [
        migrations.AddField(
            model_name="repository",
            name="visibility_checked_at",
            field=models.DateTimeField(editable=False, null=True),
        ),
    ]
