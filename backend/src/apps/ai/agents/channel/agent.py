"""Channel Suggestion Agent for routing users to appropriate Slack channels."""

from crewai import Agent

from apps.ai.agents.channel.tools import (
    suggest_contribute_channel,
    suggest_gsoc_channel,
)
from apps.ai.common.crewai_config import CREWAI_CONFIG
from apps.ai.common.llm_config import get_llm
from apps.ai.template_loader import env


def create_channel_agent() -> Agent:
    """Create Channel Suggestion Agent.

    Returns:
        Agent: Channel Suggestion Agent configured with channel suggestion tools

    """
    return Agent(
        allow_delegation=False,
        backstory=env.get_template("agents/channel/backstory.jinja").render().strip(),
        goal=(
            "When questions are asked in the owasp-community channel, analyze the ENTIRE message "
            "(including greetings and introductions) to identify the user's intent, then "
            "automatically use the appropriate channel suggestion tool. For contribution-related "
            "queries, use suggest_contribute_channel(). For GSoC queries, "
            "use suggest_gsoc_channel(). "
            "DO NOT dismiss messages as 'general greetings' - always read the full content to "
            "find the actual questions and interests."
        ),
        llm=get_llm(),
        max_iter=CREWAI_CONFIG.channel_suggestion_max_iterations,
        memory=False,
        role="OWASP Channel Router",
        tools=[
            suggest_contribute_channel,
            suggest_gsoc_channel,
        ],
        verbose=CREWAI_CONFIG.verbose,
    )
