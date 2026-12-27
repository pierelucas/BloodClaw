"""Component tests for the asynchronous turn loop."""

from __future__ import annotations

import asyncio
import unittest

from bloodclaw.core.turn import (
    ModelResponse,
    SystemClock,
    ToolCall,
    TurnInput,
    run_turn,
)
from bloodclaw.tools.runtime_info import RuntimeInfoHandler


class _Registry:
    def __init__(self, handlers: dict[str, object]) -> None:
        self._handlers = handlers

    def get(self, name: str) -> object | None:
        return self._handlers.get(name)

    def definitions(self) -> list[dict[str, object]]:
        return [
            h.definition() for h in self._handlers.values() if hasattr(h, "definition")
        ]


class _ScriptedModel:
    def __init__(self, responses: list[ModelResponse]) -> None:
        self._responses = responses
        self._index = 0
        self.calls: list[list[dict[str, object]]] = []

    async def complete(
        self,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]],
    ) -> ModelResponse:
        self.calls.append(list(messages))
        if self._index >= len(self._responses):
            return ModelResponse(finished=True)
        response = self._responses[self._index]
        self._index += 1
        return response


class _FakeClock:
    def __init__(self) -> None:
        self._now = 0.0

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds


def _registry() -> _Registry:
    handler = RuntimeInfoHandler()
    return _Registry({handler.name: handler})


class TurnTests(unittest.IsolatedAsyncioTestCase):
    async def test_simple_response_no_tools(self) -> None:
        model = _ScriptedModel([ModelResponse(text="Hallo", finished=True)])
        result = await run_turn(
            TurnInput(user_input="Hi", session_id="s1"),
            model,
            _registry(),
            SystemClock(),
        )
        self.assertEqual(result.responses, ("Hallo",))
        self.assertEqual(result.tool_calls, ())
        self.assertFalse(result.aborted)
        self.assertIsNone(result.error)

    async def test_tool_call_then_followup(self) -> None:
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c1", name="runtime_info", arguments={}),
                    )
                ),
                ModelResponse(text="Fertig", finished=True),
            ]
        )
        result = await run_turn(
            TurnInput(user_input="Info", session_id="s1"),
            model,
            _registry(),
            SystemClock(),
        )
        self.assertEqual(len(result.tool_calls), 1)
        self.assertEqual(result.tool_calls[0].name, "runtime_info")
        self.assertEqual(len(result.tool_results), 1)
        self.assertTrue(result.tool_results[0].success)
        self.assertEqual(result.responses, ("Fertig",))

    async def test_unknown_tool_never_executes(self) -> None:
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(
                            call_id="c1",
                            name="shell",
                            arguments={"command": "rm -rf /"},
                        ),
                    )
                ),
                ModelResponse(text="Nicht erlaubt", finished=True),
            ]
        )
        result = await run_turn(
            TurnInput(user_input="Hazard", session_id="s1"),
            model,
            _registry(),
            SystemClock(),
        )
        self.assertEqual(len(result.tool_calls), 1)
        self.assertFalse(result.tool_results[0].success)
        self.assertEqual(result.tool_results[0].error, "tool_not_available")

    async def test_max_steps_enforced(self) -> None:
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id=f"c{i}", name="runtime_info", arguments={}),
                    )
                )
                for i in range(10)
            ]
        )
        result = await run_turn(
            TurnInput(user_input="Loop", session_id="s1"),
            model,
            _registry(),
            SystemClock(),
            max_steps=3,
        )
        self.assertEqual(result.error, "max_steps_exceeded")
        self.assertEqual(result.steps_used, 3)

    async def test_abort_before_second_call(self) -> None:
        abort_event = asyncio.Event()
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c1", name="runtime_info", arguments={}),
                    )
                ),
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c2", name="runtime_info", arguments={}),
                    )
                ),
                ModelResponse(text="Ende", finished=True),
            ]
        )

        handler = RuntimeInfoHandler()
        original_call = handler.call
        call_count = 0

        async def call_and_abort(arguments: dict[str, object]) -> object:
            nonlocal call_count
            call_count += 1
            result = await original_call(arguments)
            if call_count == 1:
                abort_event.set()
            return result

        handler.call = call_and_abort  # type: ignore[method-assign]
        registry = _Registry({handler.name: handler})

        result = await run_turn(
            TurnInput(user_input="Abort", session_id="s1"),
            model,
            registry,
            SystemClock(),
            abort_event=abort_event,
        )
        self.assertTrue(result.aborted)
        self.assertEqual(len(result.tool_calls), 1)
        self.assertEqual(result.tool_calls[0].call_id, "c1")
        self.assertEqual(len(result.tool_results), 1)
        self.assertTrue(result.tool_results[0].success)

    async def test_timeout_enforced(self) -> None:
        clock = _FakeClock()
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c1", name="runtime_info", arguments={}),
                    )
                ),
                ModelResponse(text="Spaet", finished=True),
            ]
        )

        original_complete = model.complete

        async def slow_complete(
            messages: list[dict[str, object]],
            tools: list[dict[str, object]],
        ) -> ModelResponse:
            clock.advance(100.0)
            return await original_complete(messages, tools)

        model.complete = slow_complete  # type: ignore[method-assign]

        result = await run_turn(
            TurnInput(user_input="Slow", session_id="s1"),
            model,
            _registry(),
            clock,
            timeout_seconds=1.0,
        )
        self.assertTrue(result.aborted)

    async def test_determinism_same_fixture_twice(self) -> None:
        """Same scripted input produces identical results on two runs."""
        responses = [
            ModelResponse(
                tool_calls=(ToolCall(call_id="c1", name="runtime_info", arguments={}),)
            ),
            ModelResponse(text="Deterministisch", finished=True),
        ]
        results = []
        for _ in range(2):
            model = _ScriptedModel(list(responses))
            result = await run_turn(
                TurnInput(user_input="Det", session_id="s1"),
                model,
                _registry(),
                SystemClock(),
            )
            results.append(result)
        first, second = results
        self.assertEqual(first.responses, second.responses)
        self.assertEqual(
            [(c.name, c.arguments) for c in first.tool_calls],
            [(c.name, c.arguments) for c in second.tool_calls],
        )
        self.assertEqual(
            [r.success for r in first.tool_results],
            [r.success for r in second.tool_results],
        )


if __name__ == "__main__":
    unittest.main()
