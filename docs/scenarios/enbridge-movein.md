# Enbridge Voice Move-In POC

**Scenario name:** `enbridge_movein`
**Status:** POC (Phase 1 — single-runtime persona swap)
**Owner:** GBB voice accelerator team
**Plan:** session `f26189e7-9997-41a9-923d-6b30facf556e`

---

## What this scenario demonstrates

A single inbound voice call to Enbridge Gas where the caller wants to set
up gas service at a new address.  The call is handled by **three logical
personas living inside one ART runtime**, sharing one `gpt-realtime`
WebSocket session, one Agent Identity, one RBAC envelope, and one
`MemoManager` slot store.

```
┌──────────────────────────────────────────────────────────────────┐
│  one gpt-realtime websocket  •  one agent identity  •  one memo │
│                                                                  │
│   EnbGreeterAuthRouter ──announced──► EnbMoveIn                 │
│           │                              │                       │
│           ├──announced──► EnbAddressChange (stub)                │
│           ▼                              │                       │
│       (caller)  ◄────discrete────────────┘                       │
└──────────────────────────────────────────────────────────────────┘
```

| Persona | Role | Tools |
| --- | --- | --- |
| `EnbGreeterAuthRouter` | front door — greet, identify intent, verify caller, route | `search_customer`, `escalate_to_human`, `log_audit_event` |
| `EnbMoveIn` | slot-fill 4 fields, read-back gate, submit | `search_service_address`, `validate_movein_payload`, `read_back_summary`, `submit_movein_staging`, `log_audit_event` |
| `EnbAddressChange` | POC stub — capture mailing-address change | `capture_new_mailing_address`, `log_audit_event` |

`announced` handoffs let the new persona greet the caller; `discrete`
handoffs are seamless and used for return-to-greeter edges.  Audit
events are written everywhere (PII-safe envelope, monotonic seq).

---

## Demo script (5 minutes)

The recommended demo has four beats — caller, greeter auth, slot-fill,
read-back-then-submit.  All names/addresses below come from the seeded
mock fixtures (`apps/artagent/backend/src/services/enbridge/sap/fixtures/`).

| Turn | Caller | Bot |
| --- | --- | --- |
| 1 | "Hi, I just moved into a new place and I need gas service set up." | (Greeter) "Welcome to Enbridge Gas.  I can help with that.  Can I get your full name and the email or phone on the existing account?" |
| 2 | "Marcus Lee, marcus dot l at example dot com." | (Greeter calls `search_customer` → `match_quality=exact`, `BP10000002`) "Thanks Marcus, I've found you.  I'll connect you to our move-in specialist." → **announced handoff to MoveIn** |
| 3 | (silence — new persona greets) | (MoveIn) "Hi Marcus, I'll set up your move-in.  What's the postal code of the new address?" |
| 4 | "M5V" | (MoveIn calls `search_service_address` postal-only → `next_drilldown=city`) "And the city?" |
| 5 | "Toronto, on Front Street West, number 100." | (MoveIn drilldown 3 more times → `next_drilldown=done`, two units returned) "I see two units at that address — 3201 and 3202.  Which one?" |
| 6 | "3201." | "When would you like the move-in to start?" |
| 7 | "May 15th." | "Owner or tenant?" |
| 8 | "Tenant.  And paperless billing, please." | (MoveIn calls `validate_movein_payload` → `valid`, then `read_back_summary`) "Just to confirm: a move-in for Marcus Lee at 100 Front Street West, unit 3201, Toronto, M5V, starting 2026-05-15, as the tenant.  We'll send confirmation to marcus@example.com and you'd like paperless billing.  Sound right?" |
| 9 | "Yes." | (MoveIn calls `submit_movein_staging` → `MI-2026-XXXXXX`) "Done — your confirmation number is M-I dash 2026 dash X X X X X X.  Anything else?" |
| 10 | "No, thanks." | (Discrete handoff back to Greeter for closing) "Thanks for calling Enbridge.  Goodbye." |

### Demo variants worth showing

| Variant | What to do | What to expect |
| --- | --- | --- |
| **Authentication failure** | Use `Zzzzz Qqqqqq` as the name | Greeter calls `search_customer` → `none`, escalates via `escalate_to_human` |
| **Past date** | Ask for a move-in *yesterday* | MoveIn calls `validate_movein_payload` → `invalid` with "in the past"; bot asks for a new date instead of submitting |
| **Address change re-route** | Say "I want to change my mailing address" instead of move-in | Greeter announces handoff to `EnbAddressChange` stub |
| **Reconnect mid-flow** *(future, Phase 2)* | Drop the call after turn 5; reconnect | New session replays state from `conversations` collection (slot snapshot already persisted) |

---

## Running locally

### Prereqs

- Python 3.11+ via `uv`
- `AZURE_OPENAI_*` env for `gpt-realtime` + cascade model
- `AZURE_COSMOS_CONNECTION_STRING` + `AZURE_COSMOS_CLUSTER_NAME` for Cosmos vCore
  (POC uses Mongo on Cosmos; serverless NoSQL is the documented Phase-2 target)

### Optional env

| Var | Default | Purpose |
| --- | --- | --- |
| `SAP_BACKEND` | `mock` | Switch to `live` to wire real SAP CIS (Phase 2; raises `NotImplementedError` today) |
| `SAP_DETERMINISTIC` | `0` | When `1`, mock SAP returns deterministic confirmation numbers (used by tests) |
| `AZURE_COSMOS_ENBRIDGE_DB` | `enbridge_voice_poc` | Database name for Enbridge collections |
| `ENBRIDGE_BOOTSTRAP` | `1` | Set to `0` to skip the collection-bootstrap startup step |

### Start

```pwsh
cd apps\artagent\backend
uv run uvicorn main:app --reload --port 8000
```

The startup banner will list a new `enbridge` step (alongside `services`,
`agents`, `mcp`, etc.) — it idempotently creates the 3 Enbridge
collections + indexes on Cosmos vCore.

### Pick the scenario

The frontend / scenario picker exposes `enbridge_movein` once the agent
discovery step has run.  Programmatic load:

```python
from apps.artagent.backend.registries.scenariostore.loader import load_scenario
sc = load_scenario("enbridge_movein")
print(sc.start_agent, sc.agents)
```

---

## Test suite

```pwsh
uv run python -m pytest tests/enbridge -q
```

| Layer | File | Count |
| --- | --- | --- |
| Pydantic schemas + extra-field rejection | `sap/test_schema_roundtrip.py` | 10 |
| Strict-schema shim (gpt-realtime contract) | `sap/test_strict_schema.py` | 17 |
| Mock SAP client (customer / address / staging) | `sap/test_mock_client.py` | 16 |
| SAP factory env-toggle | `sap/test_factory_swap.py` | 4 |
| PII redactors | `test_pii.py` | 8 |
| Persona-swap scenario contract | `agents/test_persona_swap_contract.py` | 10 |
| End-to-end happy-path Move-In flow | `agents/test_e2e_movein_flow.py` | 9 |
| **Total** | | **74** |

The realtime websocket itself is **not** unit-tested here — the e2e tests
verify the *tool contract* the LLM has to satisfy, which is what the
prompts are written against.

---

## Architecture notes

- **Layering, not forking.** Everything ships under
  `apps/artagent/backend/src/services/enbridge/` (services),
  `registries/agentstore/enb_*` (personas),
  `registries/scenariostore/enbridge_movein/` (scenario), and
  `registries/toolstore/enbridge/` (tools).  The only edits to existing
  ART files are: 3 `tool_modules` entries in `registry.py::initialize_tools()`,
  one `register_enbridge_step` import + call in `lifecycle/steps.py` /
  `main.py`, and a `encoding="utf-8"` fix on three loader `open()` calls
  (Windows compatibility).
- **No new agent identity.** All three personas run inside the same RBAC
  envelope.  Cross-runtime A2A is a deliberate Phase-2 non-goal.
- **Cosmos: Mongo on Cosmos vCore** for POC; serverless NoSQL is the
  documented Phase-2 migration target.  Repo abstraction
  (`repositories/_client.py`) is the swap point.
- **Strict schemas** for every tool: Pydantic v2 → `to_strict_schema()`
  shim → no `$ref` / `$defs` / unsupported `format`, every property
  required, `additionalProperties=false` everywhere.  Required for
  `gpt-realtime`'s strict mode.
- **Audit events** use a closed enum vocabulary (`AuditEventType`); the
  tool refuses unknown values to keep the demo dataset clean.
- **PII** redacted at write time via `pii.redact_email` / `redact_phone`;
  raw values are hashed with `sha256_hex` for joinable analytics.
