"""NestBot evaluation cases with fixed snapshots (checked 2026-11-15).

Sources:
    https://owasp.org/policy/bylaws
    https://owasp.org/policy/code-of-conduct
    https://owasp.org/policy/owasp-word-mark-usage-guidelines
    https://owasp.org/projects/dependency-check
    https://owasp.org/projects/juice-shop
"""

from dataclasses import dataclass

from apps.ai.agents.project.tools import get_flagship_projects, search_projects
from apps.ai.agents.rag.tools import semantic_search
from apps.ai.common.intent import Intent


@dataclass(frozen=True)
class EvaluationCase:
    """Single evaluation test case specification."""

    expected_intent: Intent
    expected_tools: tuple[str, ...]
    id: str
    query: str
    tool_results: dict[str, list[dict]]


# inputs
CASES: tuple[EvaluationCase, ...] = (
    EvaluationCase(
        expected_intent=Intent.PROJECT,
        expected_tools=(get_flagship_projects.name,),
        id="proj-001",
        query="What are some flagship OWASP projects?",
        tool_results={
            get_flagship_projects.name: [
                {
                    "idx_level": "flagship",
                    "idx_name": "OWASP Dependency-Check",
                    "idx_summary": (
                        "A software composition analysis tool that identifies "
                        "project dependencies with known vulnerabilities."
                    ),
                    "idx_url": "https://owasp.org/projects/dependency-check",
                },
                {
                    "idx_level": "flagship",
                    "idx_name": "OWASP Juice Shop",
                    "idx_summary": (
                        "An intentionally insecure web application for security training, "
                        "awareness demonstrations, and capture-the-flag exercises."
                    ),
                    "idx_url": "https://owasp.org/projects/juice-shop",
                },
            ],
        },
    ),
    EvaluationCase(
        expected_intent=Intent.PROJECT,
        expected_tools=(search_projects.name,),
        id="proj-004",
        query="What does OWASP Dependency-Check do?",
        tool_results={
            search_projects.name: [
                {
                    "idx_level": "flagship",
                    "idx_name": "OWASP Dependency-Check",
                    "idx_summary": (
                        "A software composition analysis tool that identifies "
                        "project dependencies with known vulnerabilities."
                    ),
                    "idx_url": "https://owasp.org/projects/dependency-check",
                },
            ],
        },
    ),
    EvaluationCase(
        expected_intent=Intent.RAG,
        expected_tools=(semantic_search.name,),
        id="rag-001",
        query="What is the OWASP Foundation's purpose according to its bylaws?",
        tool_results={
            semantic_search.name: [
                {
                    "context": "OWASP Bylaws, Section 1.4; snapshot checked 2026-11-15",
                    "distance": 0.1,
                    "text": (
                        "OWASP Foundation's bylaws describe its purpose as improving "
                        "software security. Its activities include supporting projects, "
                        "community events and chapters, educational resources, and "
                        "branding programs."
                    ),
                },
            ],
        },
    ),
    EvaluationCase(
        expected_intent=Intent.RAG,
        expected_tools=(semantic_search.name,),
        id="rag-002",
        query="What is the policy for using the official OWASP trademark and logo?",
        tool_results={
            semantic_search.name: [
                {
                    "context": "OWASP Word Mark Usage Guidelines; snapshot checked 2026-11-15",
                    "distance": 0.1,
                    "text": (
                        "OWASP trademark policy requires licensed users to use logo "
                        "artwork supplied by the Foundation. They must preserve the "
                        "logo's proportions, colors, and arrangement. Use of the mark "
                        "must not imply OWASP endorsement of a company or its products."
                    ),
                },
            ],
        },
    ),
    EvaluationCase(
        expected_intent=Intent.RAG,
        expected_tools=(semantic_search.name,),
        id="rag-003",
        query="What is the OWASP code of conduct policy for event speakers?",
        tool_results={
            semantic_search.name: [
                {
                    "context": "OWASP Code of Conduct; snapshot checked 2026-11-15",
                    "distance": 0.1,
                    "text": (
                        "OWASP's code of conduct policy requires participants in "
                        "OWASP activities to follow its rules. This includes speakers "
                        "participating in events. Participants must treat others "
                        "respectfully and must avoid harassment, intimidation, "
                        "discrimination and abusive conduct."
                    ),
                },
            ],
        },
    ),
)
