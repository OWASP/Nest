"""Scoped observation of the production assistant flow."""

import sys
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from functools import wraps
from time import perf_counter_ns
from unittest.mock import patch

from apps.ai.evaluation.cache import CacheExperiment
from apps.ai.flows import assistant


def observe_stage(name, function, events):
    """Wrap a stage while preserving its results and exceptions."""

    @wraps(function)  # keep original
    def wrapped(*args, **kwargs):
        event = {"stage": name}
        events.append(event)

        if name == "execute_task":
            agent = args[0] if args else kwargs["agent"]
            event.update(
                role=agent.role,
                model=getattr(agent.llm, "model", None),
                query=args[1] if len(args) > 1 else kwargs.get("query"),
            )

        started_ns = perf_counter_ns()

        try:
            result = function(*args, **kwargs)
        except Exception as error:
            event["error"] = f"{type(error).__name__}: {error}"
            raise
        else:
            if name == "cache_store":
                event["stored"] = result is not None
            else:
                event["result"] = deepcopy(result)
                if name == "cache_lookup":
                    event["hit"] = result is not None
            return result
        finally:
            event["elapsed_ms"] = round(
                (perf_counter_ns() - started_ns) / 1_000_000,
                3,
            )

    return wrapped


@contextmanager
def observe_flow(*, cache: CacheExperiment | None = None):
    """Observe one sequential evaluation, bypassing cache unless isolated."""
    events = []
    original_log_exception = assistant.logger.exception

    def record_logged_error(message, *args, **kwargs):
        error = sys.exception()
        events.append(
            {
                "stage": "logged_error",
                "message": str(message),
                "error": (f"{type(error).__name__}: {error}" if error is not None else None),
            }
        )
        return original_log_exception(message, *args, **kwargs)

    with ExitStack() as stack:
        if cache is None:
            stack.enter_context(patch.object(assistant, "get_cached_response", return_value=None))
            stack.enter_context(
                patch.object(assistant, "store_cached_response", return_value=None)
            )
        else:
            stack.enter_context(
                patch.object(
                    assistant,
                    "get_cached_response",
                    new=observe_stage("cache_lookup", cache.lookup, events),
                )
            )
            stack.enter_context(
                patch.object(
                    assistant,
                    "store_cached_response",
                    new=observe_stage("cache_store", cache.store, events),
                )
            )
        stack.enter_context(
            patch.object(
                assistant.logger,
                "exception",
                new=record_logged_error,
            )
        )

        for name in (
            "process_query",
            "analyze_query",
            "route",
            "handle_collaborative_query",
            "execute_task",
        ):
            function = getattr(assistant, name)
            stack.enter_context(
                patch.object(
                    assistant,
                    name,
                    new=observe_stage(name, function, events),
                )
            )

        yield events
