"""Main flow for processing queries with CrewAI."""

from __future__ import annotations

import logging

from crewai import Agent, Crew, Task

from apps.ai.agents.clarification import create_clarification_agent
from apps.ai.common.constants import DEFAULT_VISION_MODEL, DELIMITER
from apps.ai.common.crewai_config import CREWAI_CONFIG
from apps.ai.common.utils import get_fallback_response, get_intent_to_agent_map
from apps.ai.flows.collaborative import handle_collaborative_query
from apps.ai.query_analyzer import analyze_query
from apps.ai.router import route
from apps.ai.semantic_cache import get_cached_response, store_cached_response
from apps.common.open_ai import OpenAi

logger = logging.getLogger(__name__)

CONFIDENCE_THRESHOLD = 0.7

IMAGE_DESCRIPTION_PROMPT = (
    "Describe what is shown in these images. Focus on any text, "
    "error messages, code snippets, UI elements, or technical details. "
    "Be concise."
)


def process_query(  # noqa: PLR0911
    query: str,
    images: list[str] | None = None,
    channel_id: str | None = None,
    *,
    is_app_mention: bool = False,
) -> str | None:
    """Process query using multi-agent architecture.

    Supports both single-agent and collaborative multi-agent flows.

    Args:
        query: User's question
        images (list[str] | None): A list of base64 encoded image data URIs.
        channel_id: Optional Slack channel ID where the query originated
        is_app_mention: Whether this is an explicit app mention (vs channel monitored message)

    Returns:
        Response string formatted for Slack, or None if answer should be skipped
        (for channel monitored messages with low confidence)

    """
    try:
        if images:
            image_context = (
                OpenAi(model=DEFAULT_VISION_MODEL)
                .set_prompt(IMAGE_DESCRIPTION_PROMPT)
                .set_input(query)
                .set_images(images)
                .complete()
            )
            if image_context:
                query = f"{query}{DELIMITER}Image context: {image_context}"

        # Step 1: Check semantic cache
        try:
            if (cached := get_cached_response(query)) is not None:
                return cached
        except Exception:
            logger.exception("Semantic cache lookup failed, proceeding without cache")

        # Step 2: Analyze query complexity before routing
        try:
            query_analysis = analyze_query(query)
            logger.debug(
                "Query analyzed",
                extra={
                    "is_simple": query_analysis["is_simple"],
                    "sub_query_count": len(query_analysis["sub_queries"]),
                },
            )
        except Exception:
            logger.exception("Query Analyzer failed, falling back to single agent")
            query_analysis = {"is_simple": True, "sub_queries": []}

        # Step 3: Use collaborative flow for complex query
        if not query_analysis["is_simple"] and len(query_analysis["sub_queries"]) > 1:
            try:
                if response := handle_collaborative_query(query, query_analysis["sub_queries"]):
                    try:
                        store_cached_response(
                            query=query,
                            response=response,
                        )
                    except Exception:
                        logger.exception("Failed to store semantic cache entry")
                    return response
            except Exception:
                logger.exception("Collaborative flow failed, falling back to single agent")

        # Step 4: Route to appropriate expert agent (single-agent flow)
        router_result = route(query)
        intent = router_result["intent"]
        confidence = router_result["confidence"]

        logger.info(
            "Query routed",
            extra={
                "intent": intent,
                "confidence": confidence,
                "channel_id": channel_id,
            },
        )

        # Step 5: Handle low confidence - invoke clarification agent
        if confidence < CONFIDENCE_THRESHOLD:
            logger.info(
                "Low confidence routing",
                extra={
                    "intent": intent,
                    "confidence": confidence,
                    "is_app_mention": is_app_mention,
                },
            )

            # For channel monitored messages: skip the answer
            if channel_id and not is_app_mention:
                logger.info(
                    "Skipping response for channel monitored message with low confidence",
                    extra={"intent": intent, "confidence": confidence},
                )
                return None

            # Invoke Clarification Agent
            try:
                clarification_result = execute_task(create_clarification_agent(), query)
            except Exception:
                logger.exception("Clarification agent failed, falling back to generic message")
                return (
                    "I'm unable to provide a confident answer to your question based on my "
                    "current knowledge and available tools. Please try rephrasing your question "
                    "or wait for a response from one of the community members."
                )
            else:
                logger.debug(
                    "Clarification agent returned",
                    extra={"clarification_preview": (clarification_result or "")[:200]},
                )
                return clarification_result

        # Step 6: Get appropriate expert agent
        agent_factory = get_intent_to_agent_map().get(intent)
        if not agent_factory:
            logger.error("Unknown intent", extra={"intent": intent})
            # Handle unknown intent similar to low confidence
            if channel_id and not is_app_mention:
                return None
            return (
                "I'm unable to process your question. Please try rephrasing or ask about "
                "OWASP projects, chapters, contributions, or community resources."
            )

        agent = agent_factory()

        # Step 7: Execute task with agent
        if response := execute_task(agent, query):
            try:
                store_cached_response(
                    query=query,
                    response=response,
                    intent=intent,
                    confidence=confidence,
                )
            except Exception:
                logger.exception("Failed to store semantic cache entry")

    except Exception:
        logger.exception("Failed to process query")
        return get_fallback_response()
    else:
        return response


def execute_task(
    agent: Agent,
    query: str | None = None,
    task_description: str | None = None,
    expected_output: str | None = None,
) -> str:
    """Execute a task with an agent.

    Args:
        agent: The agent to execute the task
        query: Optional user's query
        task_description: Optional task description to execute the task
        expected_output: Optional description of the output the task should produce

    Returns:
        Response string

    """
    query_only = not task_description
    if not task_description and not query:
        err_msg = "Either query or task_description must be provided"
        raise ValueError(err_msg)

    if not task_description and not agent.tools:
        task_description = (
            f"Respond to this query: {query}\n\n"
            "Follow your role and instructions. Respond directly without using tools."
        )

    if not task_description:
        task_description = (
            f"Answer this query: {query}\n\n"
            "CRITICAL INSTRUCTIONS:\n"
            "- You MUST use the provided tools to answer this question\n"
            "- Do NOT rely on your training data or general knowledge\n"
            "- If tools don't provide sufficient information, state that clearly\n"
            "- Tool results are authoritative - use them exclusively\n"
            "- Never guess or make assumptions based on general knowledge\n"
            "- For RAG agent: ALWAYS call semantic_search tool first to retrieve relevant "
            "context\n"
            "- IMPORTANT: Do NOT retry the same tool call with the same input if it fails\n"
            "- If a tool call fails or doesn't provide useful results, try a different "
            "approach or tool\n"
            "- If you've already tried a tool and it didn't work, do NOT call it again "
            "with the same parameters"
        )

    if not expected_output:
        expected_output = (
            "A concise response following your role, formatted for Slack markdown."
            if query_only and not agent.tools
            else (
                "Clear, concise answer based ONLY on tool results, "
                "formatted for Slack markdown. If tools don't provide enough "
                "information, explicitly state what information is missing."
            )
        )

    task = Task(
        agent=agent,
        description=task_description,
        expected_output=expected_output,
    )

    # Iteration limits live on the agents (see CrewAiConfig).
    crew_kwargs = {
        "agents": [agent],
        "max_rpm": 10,
        "memory": False,
        "tasks": [task],
        "verbose": CREWAI_CONFIG.verbose,
    }

    crew = Crew(**crew_kwargs)
    result = crew.kickoff()
    return str(result)
