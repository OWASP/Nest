"""LLM judge for NestBot evaluation responses."""

import logging
import time

from pydantic import BaseModel

from apps.ai.common.llm_config import get_llm
from tests.evaluation.cases import EvaluationCase

logger = logging.getLogger(__name__)

JUDGE_PROMPT = """\
You are grading an answer from NestBot, the OWASP Slack assistant.

Question:
{query}

Tool results (the only trusted source of facts):
{tool_results}

Answer:
{response}

Pass the answer only if all of these are true:
1. It addresses the question.
2. Every specific claim about OWASP (names, URLs, descriptions, rules) is supported by the
   tool results. Paraphrasing is fine.
3. It does not claim information is unavailable when the tool results contain it.

Ignore formatting, greetings, offers of help, the expansion of the OWASP acronym, and notes
about details the tool results do not cover. Explain in one or two sentences.
"""

# The first try is immediate; later ones wait for a busy provider to recover.
RETRY_DELAYS_SECONDS = (0, 5, 15)


class Verdict(BaseModel):
    """Judge verdict for one response."""

    explanation: str
    passed: bool


def judge_response(case: EvaluationCase, response: str | None) -> dict:
    """Grade the response against the case tool results with a live LLM."""
    prompt = JUDGE_PROMPT.format(
        query=case.query, response=response, tool_results=case.tool_results
    )

    for delay in RETRY_DELAYS_SECONDS:
        time.sleep(delay)
        try:
            # TODO(Mr-Rahul-Paul): use a separate judge model.
            verdict = Verdict.model_validate(get_llm().call(prompt, response_model=Verdict))
            break
        except Exception as ex:
            logger.exception("Failed to judge response for case %s", case.id)
            verdict = Verdict(explanation=f"judge error: {ex}", passed=False)

    return {
        "evidence": case.tool_results,
        "explanation": verdict.explanation,
        "passed": verdict.passed,
    }
