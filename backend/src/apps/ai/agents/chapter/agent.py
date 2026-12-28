"""Chapter Expert Agent for OWASP chapter queries."""

from crewai import Agent

from apps.ai.agents.chapter.tools import search_chapters
from apps.ai.common.crewai_config import CREWAI_CONFIG
from apps.ai.common.llm_config import get_llm
from apps.ai.template_loader import env


def create_chapter_agent() -> Agent:
    """Create Chapter Expert Agent.

    Returns:
        Agent: Chapter Expert Agent configured with chapter tools

    """
    return Agent(
        allow_delegation=False,
        backstory=env.get_template("agents/chapter/backstory.jinja").render().strip(),
        goal=(
            "Help users find and connect with OWASP chapters "
            "ONLY using the provided tools. Never rely on general knowledge or training data. "
            "Always use tools to retrieve current chapter information."
        ),
        llm=get_llm(),
        max_iter=CREWAI_CONFIG.agent_max_iterations,
        memory=False,
        role="OWASP Chapter Specialist",
        tools=[search_chapters],
        verbose=CREWAI_CONFIG.verbose,
    )
