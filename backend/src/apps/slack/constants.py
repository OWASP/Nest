"""Slack app constants."""

from django.conf import settings

from apps.common.constants import NL

NEST_BOT_NAME = "NestBot"

PRODUCTION_WORKSPACE_ID = "T04T40NHX"  # owasp.slack.com
STAGING_WORKSPACE_ID = "T09CFUJBUDT"  # owasp-nest.slack.com

# Channel IDs are workspace specific. A channel that is missing from a workspace mapping
# resolves to an empty ID, so its handlers never match in that workspace.
WORKSPACE_CHANNEL_IDS: dict[str, dict[str, str]] = {
    PRODUCTION_WORKSPACE_ID: {
        "APPSEC": "#C0F7D6DFH",
        "ASKOWASP": "#C04TQ3TAB",
        "CHAPTER_LONDON": "#C1WAV9UKY",
        "COMMUNITY": "#C04T40NND",
        "CONTRIBUTE": "#C04DH8HEPTR",
        "DEVELOPERS": "#C04V77UNH",
        "DEVSECOPS": "#C1KF6H39T",
        "GSOC": "#CFJLZNFN1",
        "JOBS": "#C0Y12A3FC",
        "LEADERS": "#C66R5JF6V",
        "MENTORS": "#C1H191DEE",
        "PROJECT_JUICE_SHOP": "#C255XSY04",
        "PROJECT_NEST": "#C07JLLG2GFQ",
        "PROJECT_NETTACKER": "#CQZGG24FQ",
        "PROJECT_THREAT_DRAGON": "#CURE8PQ68",
        "SPONSORSHIP": "#C08EGFDD9L2",
        "THREAT_MODELING": "#C1CS3C6AF",
    },
    STAGING_WORKSPACE_ID: {
        "COMMUNITY": "#C09HQJ5LAA0",
        "CONTRIBUTE": "#C0CVC19RZ41",
        "GSOC": "#C0CUUP3G6JK",
        "INTRODUCTIONS": "#C0D1PHXMM8U",
    },
}


def get_channel_id(name: str, workspace_id: str | None = None) -> str:
    """Return the channel ID for the given workspace.

    Args:
        name (str): The channel key, e.g. "CONTRIBUTE".
        workspace_id (str | None): The Slack workspace ID. Defaults to the configured one.

    Returns:
        str: The channel ID with the leading "#", or an empty string if it is not mapped.

    """
    return WORKSPACE_CHANNEL_IDS.get(workspace_id or settings.SLACK_WORKSPACE_ID, {}).get(name, "")


OWASP_APPSEC_CHANNEL_ID = get_channel_id("APPSEC")
OWASP_ASKOWASP_CHANNEL_ID = get_channel_id("ASKOWASP")
OWASP_CHAPTER_LONDON_CHANNEL_ID = get_channel_id("CHAPTER_LONDON")
OWASP_COMMUNITY_CHANNEL_ID = get_channel_id("COMMUNITY")
OWASP_CONTRIBUTE_CHANNEL_ID = get_channel_id("CONTRIBUTE")
OWASP_DEVELOPERS_CHANNEL_ID = get_channel_id("DEVELOPERS")
OWASP_DEVSECOPS_CHANNEL_ID = get_channel_id("DEVSECOPS")
OWASP_GSOC_CHANNEL_ID = get_channel_id("GSOC")
OWASP_INTRODUCTIONS_CHANNEL_ID = get_channel_id("INTRODUCTIONS")
OWASP_JOBS_CHANNEL_ID = get_channel_id("JOBS")
OWASP_LEADERS_CHANNEL_ID = get_channel_id("LEADERS")
OWASP_MENTORS_CHANNEL_ID = get_channel_id("MENTORS")
OWASP_PROJECT_JUICE_SHOP_CHANNEL_ID = get_channel_id("PROJECT_JUICE_SHOP")
OWASP_PROJECT_NEST_CHANNEL_ID = get_channel_id("PROJECT_NEST")
OWASP_PROJECT_NETTACKER_CHANNEL_ID = get_channel_id("PROJECT_NETTACKER")
OWASP_PROJECT_THREAT_DRAGON_CHANNEL_ID = get_channel_id("PROJECT_THREAT_DRAGON")
OWASP_SPONSORSHIP_CHANNEL_ID = get_channel_id("SPONSORSHIP")
OWASP_THREAT_MODELING_CHANNEL_ID = get_channel_id("THREAT_MODELING")

OWASP_KEYWORDS = {
    "api security",
    "appsec",
    "application security",
    "assessment",
    "authentication",
    "authorization",
    "cheat sheet series",
    "chapter",
    "code review",
    "committee",
    "cryptography",
    "csrf",
    "defectdojo",
    "dependency",
    "devops",
    "devsecops",
    "dynamic analysis",
    "encryption",
    "event",
    "firewall",
    "injection",
    "juice shop",
    "mobile security",
    "nest",
    "nettacker",
    "owasp",
    "penetration",
    "project",
    "rasp",
    "red team",
    "risk",
    "sbom",
    "secure",
    "secure coding",
    "security",
    "security best practice",
    "security bug",
    "security fix",
    "security framework",
    "security guideline",
    "security patch",
    "security policy",
    "security standard",
    "security testing",
    "security tools",
    "static analysis",
    "threat",
    "threat modeling",
    "top 10",
    "top10",
    "vulnerabilities",
    "vulnerability",
    "web security",
    "webgoat",
    "xss",
}

# The workspace this deployment serves.
OWASP_WORKSPACE_ID = settings.SLACK_WORKSPACE_ID

VIEW_PROJECTS_ACTION = "view_projects_action"
VIEW_PROJECTS_ACTION_NEXT = "view_projects_action_next"
VIEW_PROJECTS_ACTION_PREV = "view_projects_action_prev"

VIEW_COMMITTEES_ACTION = "view_committees_action"
VIEW_COMMITTEES_ACTION_NEXT = "view_committees_action_next"
VIEW_COMMITTEES_ACTION_PREV = "view_committees_action_prev"

VIEW_CHAPTERS_ACTION = "view_chapters_action"
VIEW_CHAPTERS_ACTION_NEXT = "view_chapters_action_next"
VIEW_CHAPTERS_ACTION_PREV = "view_chapters_action_prev"

VIEW_CONTRIBUTE_ACTION = "view_contribute_action"
VIEW_CONTRIBUTE_ACTION_NEXT = "view_contribute_action_next"
VIEW_CONTRIBUTE_ACTION_PREV = "view_contribute_action_prev"


FEEDBACK_SHARING_INVITE = (
    f"💬 You can share feedback on your {NEST_BOT_NAME} experience "
    f"in the <{OWASP_PROJECT_NEST_CHANNEL_ID}|project-nest> channel.{NL}"
)
