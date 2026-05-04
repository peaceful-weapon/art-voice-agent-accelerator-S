"""
Persona-swap tests for the Enbridge POC scenario.

Verifies the *contract* (not the live realtime websocket) between:
    1. The 3 persona agent.yaml files
    2. The single scenario YAML
    3. The auto-generated handoff tool injection
    4. The orchestrator's switch-personas mechanism

Per the f26189e7 plan §3 + §4: we never spin up new processes / agent
identities — handoff = swap prompt+tools on the same gpt-realtime session.
"""

from __future__ import annotations

import pytest

from apps.artagent.backend.registries.agentstore.loader import (
    build_handoff_map,
    discover_agents,
)
from apps.artagent.backend.registries.scenariostore.loader import (
    get_scenario_agents,
    load_scenario,
)


SCENARIO = "enbridge_movein"
GREETER = "EnbGreeterAuthRouter"
MOVEIN = "EnbMoveIn"
ADDR = "EnbAddressChange"


# ── scenario contract ──────────────────────────────────────────────────────


def test_scenario_loads():
    sc = load_scenario(SCENARIO)
    assert sc is not None
    assert sc.start_agent == GREETER
    assert sorted(sc.agents) == sorted([GREETER, MOVEIN, ADDR])


def test_scenario_handoff_edges_present():
    sc = load_scenario(SCENARIO)
    edges = {(h.from_agent, h.to_agent): h for h in sc.handoffs}

    # Greeter fans out to both specialists
    assert (GREETER, MOVEIN) in edges
    assert (GREETER, ADDR) in edges
    # Each specialist returns to the greeter
    assert (MOVEIN, GREETER) in edges
    assert (ADDR, GREETER) in edges


def test_scenario_handoff_types():
    sc = load_scenario(SCENARIO)
    edges = {(h.from_agent, h.to_agent): h for h in sc.handoffs}

    # Outbound (greeter → specialist) is announced so the new persona greets
    assert edges[(GREETER, MOVEIN)].type == "announced"
    assert edges[(GREETER, ADDR)].type == "announced"
    # Return edges are discrete — seamless in the same session
    assert edges[(MOVEIN, GREETER)].type == "discrete"
    assert edges[(ADDR, GREETER)].type == "discrete"


def test_scenario_share_context_everywhere():
    sc = load_scenario(SCENARIO)
    for h in sc.handoffs:
        assert h.share_context is True, f"edge {h.from_agent}->{h.to_agent} drops context"


# ── agent contract ─────────────────────────────────────────────────────────


def test_all_three_personas_discoverable():
    agents = discover_agents()
    for n in (GREETER, MOVEIN, ADDR):
        assert n in agents, f"missing persona: {n}"


def test_handoff_triggers_unique():
    agents = discover_agents()
    triggers = [
        agents[n].handoff.trigger
        for n in (GREETER, MOVEIN, ADDR)
        if agents[n].handoff.trigger
    ]
    assert len(triggers) == len(set(triggers)), "duplicate handoff triggers"


def test_handoff_map_routes_to_right_persona():
    agents = discover_agents()
    hm = build_handoff_map(agents)
    # Every persona's trigger must resolve back to that persona
    for name in (GREETER, MOVEIN, ADDR):
        trig = agents[name].handoff.trigger
        if trig:
            assert hm[trig] == name


def test_get_scenario_agents_filters_to_three():
    agents = get_scenario_agents(SCENARIO)
    assert set(agents.keys()) == {GREETER, MOVEIN, ADDR}


# ── tool wiring contract ──────────────────────────────────────────────────


def test_each_persona_owns_only_its_tools():
    agents = discover_agents()

    greeter_tools = set(agents[GREETER].tool_names)
    movein_tools = set(agents[MOVEIN].tool_names)
    addr_tools = set(agents[ADDR].tool_names)

    # Greeter owns customer search + escalation; NOT submission
    assert "search_customer" in greeter_tools
    assert "submit_movein_staging" not in greeter_tools

    # MoveIn owns the heavy lifters; NOT customer search (handed off post-auth)
    assert {"search_service_address", "submit_movein_staging", "read_back_summary"} <= movein_tools
    assert "search_customer" not in movein_tools

    # AddressChange is a stub — only its own capture + audit
    assert "capture_new_mailing_address" in addr_tools
    assert "submit_movein_staging" not in addr_tools


def test_audit_tool_in_every_persona():
    agents = discover_agents()
    for n in (GREETER, MOVEIN, ADDR):
        assert "log_audit_event" in agents[n].tool_names, (
            f"{n} missing log_audit_event — auditing must be wired everywhere"
        )
