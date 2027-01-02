from django.db import migrations, models

# Descriptions for the channels NestBot suggested before they became editable in admin.
CHANNEL_DESCRIPTIONS = {
    # owasp.slack.com
    "C04DH8HEPTR": "Getting started as a contributor and finding issues to work on.",
    "C04TQ3TAB": "General questions about OWASP, its projects, chapters, and events.",
    "C04V77UNH": "Secure coding and software development discussions.",
    "C07JLLG2GFQ": "The OWASP Nest project.",
    "C0F7D6DFH": "Application security discussions, questions, and news.",
    "C0Y12A3FC": "Job postings and people looking for security roles.",
    "C1CS3C6AF": "Threat modeling methods, tools, and questions.",
    "C1H191DEE": "Finding a mentor or offering mentorship.",
    "C1KF6H39T": "DevSecOps practices, pipelines, and tooling.",
    "C1WAV9UKY": "The OWASP London chapter: local meetups and members.",
    "C255XSY04": "The OWASP Juice Shop project.",
    "CFJLZNFN1": "Google Summer of Code: ideas, applications, and mentors.",
    "CQZGG24FQ": "The OWASP Nettacker project.",
    "CURE8PQ68": "The OWASP Threat Dragon project.",
    # owasp-nest.slack.com
    "C0CUUP3G6JK": "Google Summer of Code: ideas, applications, and mentors.",
    "C0CVC19RZ41": "Getting started as a contributor and finding issues to work on.",
    "C0D1PHXMM8U": "Where new members say hello and tell the community who they are.",
}


def add_channel_descriptions(apps, schema_editor):
    """Describe the known channels that exist and have no description yet."""
    Conversation = apps.get_model("slack", "Conversation")
    for slack_channel_id, description in CHANNEL_DESCRIPTIONS.items():
        Conversation.objects.filter(
            nest_bot_description="", slack_channel_id=slack_channel_id
        ).update(nest_bot_description=description)


class Migration(migrations.Migration):
    dependencies = [
        ("slack", "0039_conversation_slack_metadata_synced_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="conversation",
            name="is_nest_bot_channel_suggestions_enabled",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "NestBot reads every new message in this channel and suggests "
                    "better-suited channels in its thread."
                ),
                verbose_name="Is Nest Bot Channel Suggestions Enabled",
            ),
        ),
        migrations.AddField(
            model_name="conversation",
            name="nest_bot_description",
            field=models.TextField(
                blank=True,
                default="",
                help_text=(
                    "What this channel is for, in NestBot's words. A public channel with a "
                    "description can be suggested to people posting elsewhere; NestBot also "
                    "uses it instead of the Slack purpose when it monitors this channel."
                ),
                verbose_name="Nest Bot description",
            ),
        ),
        migrations.RunPython(add_channel_descriptions, migrations.RunPython.noop),
    ]
