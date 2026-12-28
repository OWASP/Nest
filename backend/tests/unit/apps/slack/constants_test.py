from django.conf import settings

from apps.slack import constants


def test_default_workspace_is_production():
    assert settings.SLACK_WORKSPACE_ID == constants.PRODUCTION_WORKSPACE_ID
    assert constants.OWASP_WORKSPACE_ID == constants.PRODUCTION_WORKSPACE_ID
    assert constants.OWASP_COMMUNITY_CHANNEL_ID == "#C04T40NND"
    assert constants.OWASP_CONTRIBUTE_CHANNEL_ID == "#C04DH8HEPTR"


def test_every_production_channel_is_exported():
    for name, channel_id in constants.WORKSPACE_CHANNEL_IDS[
        constants.PRODUCTION_WORKSPACE_ID
    ].items():
        assert getattr(constants, f"OWASP_{name}_CHANNEL_ID") == channel_id


def test_staging_workspace_uses_its_own_channels():
    staging = constants.STAGING_WORKSPACE_ID

    assert constants.get_channel_id("COMMUNITY", staging) == "#C09HQJ5LAA0"
    assert constants.get_channel_id("CONTRIBUTE", staging) == "#C0CVC19RZ41"
    assert constants.get_channel_id("GSOC", staging) == "#C0CUUP3G6JK"
    assert constants.get_channel_id("PROJECT_NEST", staging) == ""


def test_workspaces_do_not_share_channel_ids():
    production = set(constants.WORKSPACE_CHANNEL_IDS[constants.PRODUCTION_WORKSPACE_ID].values())
    staging = set(constants.WORKSPACE_CHANNEL_IDS[constants.STAGING_WORKSPACE_ID].values())

    assert not production & staging


def test_unknown_workspace_has_no_channels():
    assert constants.get_channel_id("COMMUNITY", "T00000000") == ""
