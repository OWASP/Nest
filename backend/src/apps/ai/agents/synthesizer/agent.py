"""Result Synthesizer Agent for combining multi-agent responses."""

from crewai import Agent

from apps.ai.common.crewai_config import CREWAI_CONFIG
from apps.ai.common.llm_config import get_llm
from apps.ai.template_loader import env


def create_synthesizer_agent() -> Agent:
    """Create Result Synthesizer Agent.

    Returns:
        Agent: Synthesizer Agent configured to combine multi-agent results.

    """
    return Agent(
        allow_delegation=False,
        backstory=env.get_template("agents/synthesizer/backstory.jinja").render().strip(),
        goal=(
            "Combine results from multiple OWASP specialist agents into a single, "
            "coherent response. Remove duplicates, organize by relevance, and format "
            "for Slack markdown. Do NOT add information beyond what was provided."
        ),
        llm=get_llm(),
        max_iter=CREWAI_CONFIG.agent_max_iterations,
        memory=False,
        role="OWASP Result Synthesizer",
        tools=[],
        verbose=CREWAI_CONFIG.verbose,
    )
