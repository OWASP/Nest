"""Channel Suggestion Agent for pointing people to better-suited Slack channels."""

from crewai import Agent

from apps.ai.agents.channel.channels import get_suggested_channels
from apps.ai.agents.community.tools import get_entity_channels
from apps.ai.common.crewai_config import CREWAI_CONFIG
from apps.ai.common.llm_config import get_llm
from apps.ai.template_loader import env


def create_channel_agent(channel_id: str) -> Agent:
    """Create Channel Suggestion Agent.

    Args:
        channel_id (str): The Slack ID of the channel the message was posted in, which is
            never suggested.

    Returns:
        Agent: Channel Suggestion Agent configured with the channels it can suggest

    """
    return Agent(
        allow_delegation=False,
        backstory=env.get_template("agents/channel/backstory.jinja")
        .render(channels=get_suggested_channels(channel_id))
        .strip(),
        goal=(
            "Read a message posted in an OWASP Slack channel and point its author to the "
            "channels that suit it better than the one it was posted in. Use "
            "get_entity_channels() when the message names a specific OWASP project or chapter. "
            "Suggest nothing when the message already is in the right place."
        ),
        llm=get_llm(),
        max_iter=CREWAI_CONFIG.agent_max_iterations,
        memory=False,
        role="OWASP Channel Guide",
        tools=[get_entity_channels],
        verbose=CREWAI_CONFIG.verbose,
    )
