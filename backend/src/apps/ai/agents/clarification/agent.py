"""Clarification Expert Agent for disambiguation and out-of-scope handling."""

from crewai import Agent

from apps.ai.common.crewai_config import CREWAI_CONFIG
from apps.ai.common.llm_config import get_llm
from apps.ai.template_loader import env


def create_clarification_agent() -> Agent:
    """Create Clarification Agent.

    Returns:
        Agent: Clarification Agent.

    """
    return Agent(
        allow_delegation=False,
        backstory=env.get_template("agents/clarification/backstory.jinja").render().strip(),
        goal="Handle unclear or out-of-scope questions",
        llm=get_llm(),
        max_iter=CREWAI_CONFIG.agent_max_iterations,
        memory=False,
        role="Clarification Specialist",
        tools=[],
        verbose=CREWAI_CONFIG.verbose,
    )
