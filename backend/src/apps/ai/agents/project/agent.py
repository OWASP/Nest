"""Project Expert Agent for OWASP project queries."""

from crewai import Agent

from apps.ai.agents.project.tools import (
    get_flagship_projects,
    get_incubator_projects,
    get_lab_projects,
    get_production_projects,
    get_project_age,
    search_projects,
)
from apps.ai.common.crewai_config import CREWAI_CONFIG
from apps.ai.common.llm_config import get_llm
from apps.ai.template_loader import env


def create_project_agent() -> Agent:
    """Create Project Expert Agent.

    Returns:
        Agent: Project Expert Agent configured with project tools

    """
    return Agent(
        allow_delegation=False,
        backstory=env.get_template("agents/project/backstory.jinja").render().strip(),
        goal=(
            "Provide accurate, detailed information about OWASP projects "
            "ONLY using the provided tools. Never rely on general knowledge or training data. "
            "Always use tools to retrieve current, accurate information about projects."
        ),
        llm=get_llm(),
        max_iter=CREWAI_CONFIG.agent_max_iterations,
        memory=False,
        role="OWASP Project Specialist",
        tools=[
            get_flagship_projects,
            get_production_projects,
            get_lab_projects,
            get_incubator_projects,
            get_project_age,
            search_projects,
        ],
        verbose=CREWAI_CONFIG.verbose,
    )
