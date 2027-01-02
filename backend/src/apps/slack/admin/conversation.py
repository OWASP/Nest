"""Conversation admin configuration."""

from django.contrib import admin

from apps.slack.models.conversation import Conversation


class ConversationAdmin(admin.ModelAdmin):
    """Admin for Conversation model."""

    fieldsets = (
        (
            "Conversation Information",
            {
                "fields": (
                    "slack_channel_id",
                    "name",
                    "created_at",
                    "slack_metadata_synced_at",
                    "slack_creator_id",
                )
            },
        ),
        (
            "Properties",
            {
                "fields": (
                    "is_archived",
                    "is_general",
                    "is_im",
                    "is_nest_bot_assistant_enabled",
                    "is_nest_bot_channel_suggestions_enabled",
                    "is_private",
                )
            },
        ),
        (
            "Content",
            {
                "fields": (
                    "topic",
                    "purpose",
                    "nest_bot_description",
                )
            },
        ),
        (
            "Additional attributes",
            {"fields": ("sync_messages",)},
        ),
    )
    list_display = (
        "name",
        "slack_channel_id",
        "is_im",
        "created_at",
        "total_members_count",
    )
    list_filter = (
        "sync_messages",
        "is_archived",
        "is_channel",
        "is_general",
        "is_im",
        "is_private",
    )
    readonly_fields = (
        "slack_channel_id",
        "created_at",
        "slack_metadata_synced_at",
        "slack_creator_id",
    )
    search_fields = (
        "name",
        "topic",
        "purpose",
        "slack_channel_id",
        "slack_creator_id",
    )


admin.site.register(Conversation, ConversationAdmin)
