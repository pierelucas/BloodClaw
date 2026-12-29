"""Component tests for the asynchronous turn loop."""

from __future__ import annotations

import asyncio
import threading
import unittest

from bloodclaw.core.turn import (
    ModelResponse,
    SystemClock,
    ToolCall,
    TurnControlRegistry,
    TurnEvent,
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
        model = _ScriptedModel([ModelResponse(text="Hello", finished=True)])
        result = await run_turn(
            TurnInput(user_input="Hi", session_id="s1"),
            model,
            _registry(),
            SystemClock(),
        )
        self.assertEqual(result.responses, ("Hello",))
        self.assertEqual(result.tool_calls, ())
        self.assertFalse(result.aborted)
        self.assertIsNone(result.error)
        self.assertEqual(result.session_id, "s1")
        self.assertEqual(
            result.events,
            (
                TurnEvent(role="user", content="Hi"),
                TurnEvent(role="assistant", content="Hello"),
            ),
        )

    async def test_tool_call_then_followup(self) -> None:
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c1", name="runtime_info", arguments={}),
                    )
                ),
                ModelResponse(text="Done", finished=True),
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
        self.assertEqual(result.responses, ("Done",))
        self.assertEqual(
            [event.role for event in result.events],
            ["user", "assistant", "tool", "assistant"],
        )
        self.assertEqual(result.events[0].content, "Info")
        self.assertEqual(result.events[1].call, result.tool_calls[0])
        self.assertEqual(result.events[2].result, result.tool_results[0])
        self.assertEqual(result.events[3].content, "Done")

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
                ModelResponse(text="Not allowed", finished=True),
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
        self.assertEqual(result.session_id, "s1")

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
                ModelResponse(text="End", finished=True),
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
        self.assertEqual(result.session_id, "s1")
        self.assertEqual(
            [event.role for event in result.events],
            ["user", "assistant", "tool"],
        )

    async def test_timeout_enforced(self) -> None:
        clock = _FakeClock()
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c1", name="runtime_info", arguments={}),
                    )
                ),
                ModelResponse(text="Late", finished=True),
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

    async def test_empty_session_id_rejected_before_model_call(self) -> None:
        model = _ScriptedModel([ModelResponse(text="Not called", finished=True)])

        with self.assertRaisesRegex(ValueError, "invalid_session_id"):
            await run_turn(
                TurnInput(user_input="Invalid", session_id="   "),
                model,
                _registry(),
                _FakeClock(),
            )

        self.assertEqual(model.calls, [])

    async def test_result_carries_session_id(self) -> None:
        model = _ScriptedModel([ModelResponse(text="Hello", finished=True)])

        result = await run_turn(
            TurnInput(user_input="Hi", session_id="  trimmed-session  "),
            model,
            _registry(),
            _FakeClock(),
        )

        self.assertEqual(result.session_id, "trimmed-session")

    async def test_final_deadline_returns_result_not_exception(self) -> None:
        clock = _FakeClock()
        model = _ScriptedModel([ModelResponse(text="Late", finished=True)])
        original_complete = model.complete

        async def slow_complete(
            messages: list[dict[str, object]],
            tools: list[dict[str, object]],
        ) -> ModelResponse:
            clock.advance(100.0)
            return await original_complete(messages, tools)

        model.complete = slow_complete  # type: ignore[method-assign]

        result = await run_turn(
            TurnInput(user_input="Slow finish", session_id="s1"),
            model,
            _registry(),
            clock,
            timeout_seconds=1.0,
        )

        self.assertTrue(result.aborted)
        self.assertEqual(result.error, "deadline_exceeded")
        self.assertEqual(result.session_id, "s1")

    async def test_user_abort_keeps_error_none(self) -> None:
        abort_event = asyncio.Event()
        abort_event.set()
        model = _ScriptedModel([ModelResponse(text="Not called", finished=True)])

        result = await run_turn(
            TurnInput(user_input="Abort", session_id="s1"),
            model,
            _registry(),
            _FakeClock(),
            abort_event=abort_event,
        )

        self.assertTrue(result.aborted)
        self.assertIsNone(result.error)
        self.assertEqual(result.session_id, "s1")
        self.assertEqual(result.events, (TurnEvent(role="user", content="Abort"),))
        self.assertEqual(model.calls, [])

    async def test_abort_during_final_response_discards_late_output(self) -> None:
        abort_event = asyncio.Event()
        model = _ScriptedModel([ModelResponse(text="Late", finished=True)])
        original_complete = model.complete

        async def complete_and_abort(
            messages: list[dict[str, object]],
            tools: list[dict[str, object]],
        ) -> ModelResponse:
            response = await original_complete(messages, tools)
            abort_event.set()
            return response

        model.complete = complete_and_abort  # type: ignore[method-assign]
        result = await run_turn(
            TurnInput(user_input="Abort", session_id="s1"),
            model,
            _registry(),
            _FakeClock(),
            abort_event=abort_event,
        )
        self.assertTrue(result.aborted)
        self.assertEqual(result.responses, ())
        self.assertEqual(result.events, (TurnEvent(role="user", content="Abort"),))

    async def test_no_tool_dispatch_after_deadline(self) -> None:
        clock = _FakeClock()
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c1", name="runtime_info", arguments={}),
                    )
                )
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
        handler = RuntimeInfoHandler()
        original_call = handler.call
        call_count = 0

        async def counting_call(arguments: dict[str, object]) -> object:
            nonlocal call_count
            call_count += 1
            return await original_call(arguments)

        handler.call = counting_call  # type: ignore[method-assign]
        result = await run_turn(
            TurnInput(user_input="Slow tool", session_id="s1"),
            model,
            _Registry({handler.name: handler}),
            clock,
            timeout_seconds=1.0,
        )

        self.assertTrue(result.aborted)
        self.assertEqual(result.error, "deadline_exceeded")
        self.assertEqual(call_count, 0)
        self.assertEqual(result.tool_calls, ())

    async def test_deadline_between_two_calls_in_one_response(self) -> None:
        clock = _FakeClock()
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c1", name="runtime_info", arguments={}),
                        ToolCall(call_id="c2", name="runtime_info", arguments={}),
                    )
                )
            ]
        )
        handler = RuntimeInfoHandler()
        original_call = handler.call
        call_count = 0

        async def call_and_advance(arguments: dict[str, object]) -> object:
            nonlocal call_count
            call_count += 1
            result = await original_call(arguments)
            clock.advance(100.0)
            return result

        handler.call = call_and_advance  # type: ignore[method-assign]
        result = await run_turn(
            TurnInput(user_input="Two tools", session_id="s1"),
            model,
            _Registry({handler.name: handler}),
            clock,
            timeout_seconds=1.0,
        )

        self.assertTrue(result.aborted)
        self.assertEqual(result.error, "deadline_exceeded")
        self.assertEqual(call_count, 1)
        self.assertEqual([call.call_id for call in result.tool_calls], ["c1"])
        self.assertEqual(len(result.tool_results), 1)

    async def test_deadline_after_final_step_is_controlled(self) -> None:
        clock = _FakeClock()
        model = _ScriptedModel(
            [
                ModelResponse(
                    tool_calls=(
                        ToolCall(call_id="c1", name="runtime_info", arguments={}),
                    )
                )
            ]
        )
        handler = RuntimeInfoHandler()
        original_call = handler.call

        async def call_and_advance(arguments: dict[str, object]) -> object:
            result = await original_call(arguments)
            clock.advance(100.0)
            return result

        handler.call = call_and_advance  # type: ignore[method-assign]
        result = await run_turn(
            TurnInput(user_input="Last step", session_id="s1"),
            model,
            _Registry({handler.name: handler}),
            clock,
            max_steps=1,
            timeout_seconds=1.0,
        )

        self.assertTrue(result.aborted)
        self.assertEqual(result.error, "deadline_exceeded")
        self.assertEqual(result.session_id, "s1")
        self.assertEqual(len(result.tool_calls), 1)
        self.assertEqual(len(result.tool_results), 1)

    async def test_determinism_same_fixture_twice(self) -> None:
        """Same scripted input produces identical results on two runs."""
        responses = [
            ModelResponse(
                tool_calls=(ToolCall(call_id="c1", name="runtime_info", arguments={}),)
            ),
            ModelResponse(text="Deterministic", finished=True),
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

    async def test_control_registry_aborts_only_registered_events(self) -> None:
        registry = TurnControlRegistry()
        first = asyncio.Event()
        second = asyncio.Event()
        registry.register("turn-1", first)
        registry.register("turn-2", second)
        with self.assertRaisesRegex(ValueError, "duplicate_turn"):
            registry.register("turn-1", asyncio.Event())
        registry.unregister("turn-2")

        self.assertEqual(registry.abort_all(), 1)
        await asyncio.sleep(0)
        self.assertTrue(first.is_set())
        self.assertFalse(second.is_set())

        third = asyncio.Event()
        registry.register("turn-3", third)
        registry.on_pause(3)
        await asyncio.sleep(0)
        self.assertTrue(third.is_set())
        registry.unregister("turn-1")
        registry.unregister("turn-3")
        self.assertEqual(registry.abort_all(), 0)
        with self.assertRaisesRegex(ValueError, "invalid_pause_epoch"):
            registry.on_pause(-1)

    async def test_control_registry_cross_thread_prunes_closed_loop(self) -> None:
        registry = TurnControlRegistry()
        ready = threading.Event()
        loops: dict[str, asyncio.AbstractEventLoop] = {}
        stale_event = asyncio.Event()

        def stale_worker() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loops["stale"] = loop

            async def register_stale() -> None:
                registry.register("stale", stale_event)
                ready.set()

            try:
                loop.run_until_complete(register_stale())
                loop.run_forever()
            finally:
                loop.close()

        thread = threading.Thread(target=stale_worker, daemon=True)
        thread.start()
        try:
            self.assertTrue(await asyncio.to_thread(ready.wait, 5))
            active_event = asyncio.Event()
            registry.register("active", active_event)
            stale_loop = loops["stale"]
            stale_loop.call_soon_threadsafe(stale_loop.stop)
            await asyncio.to_thread(thread.join, 5)
            self.assertFalse(thread.is_alive())
            self.assertTrue(stale_loop.is_closed())

            scheduled = await asyncio.to_thread(registry.abort_all)
            self.assertEqual(scheduled, 1)
            await asyncio.sleep(0)
            self.assertTrue(active_event.is_set())
            self.assertFalse(stale_event.is_set())
            registry.unregister("active")
            self.assertEqual(registry.abort_all(), 0)
        finally:
            if thread.is_alive():
                loops["stale"].call_soon_threadsafe(loops["stale"].stop)
                await asyncio.to_thread(thread.join, 5)


if __name__ == "__main__":
    unittest.main()
