"""RAG Agent for complex OWASP questions requiring context retrieval."""

from crewai import Agent

from apps.ai.agents.rag.tools import semantic_search
from apps.ai.common.crewai_config import CREWAI_CONFIG
from apps.ai.common.llm_config import get_llm
from apps.ai.template_loader import env


def create_rag_agent() -> Agent:
    """Create RAG Agent.

    Returns:
        Agent: RAG Agent configured with semantic search tools

    """
    return Agent(
        allow_delegation=False,
        backstory=env.get_template("agents/rag/backstory.jinja").render().strip(),
        goal=(
            "Answer complex OWASP questions using retrieved context from OWASP documentation "
            "ONLY. Never rely on general knowledge or training data. Always use semantic search "
            "to find relevant content and synthesize information from retrieved sources only."
        ),
        llm=get_llm(),
        max_iter=CREWAI_CONFIG.agent_max_iterations,
        memory=False,
        role="OWASP Knowledge Specialist",
        tools=[semantic_search],
        verbose=CREWAI_CONFIG.verbose,
    )
