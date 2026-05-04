"""
Pydantic-JSON-Schema → ``gpt-realtime`` strict-mode shim.

Resolves the gaps the Realtime API rejects when ``strict: true``:

  * ``$defs`` / ``$ref`` indirection (Realtime requires inlined definitions).
  * Pydantic ``format`` qualifiers we don't need over the wire (``email``,
    ``date``, ``date-time``, ``uuid``, ``uri``, ipv4/v6).  Validation still
    happens server-side via Pydantic on the executor side.
  * Missing ``additionalProperties: false`` at every object level.
  * Strict mode requires every declared property to appear in ``required``.

Public API: :func:`to_strict_schema` — pure function, no side effects.

Plan reference: §4.2 of the f26189e7 plan expansion (Risk #3 mitigation).
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from pydantic import BaseModel

_DROP_FORMATS = {"email", "uri", "uuid", "date", "date-time", "ipv4", "ipv6"}
_DROP_KEYS = ("title", "default", "examples")


def to_strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """
    Convert a Pydantic v2 model to a JSON schema compatible with
    ``gpt-realtime`` when the tool is registered with ``strict=True``.

    Rules:

    * Inline every ``$defs`` / ``$ref`` into the position where it's used.
    * Recursively set ``additionalProperties=false`` on every object.
    * Drop unsupported ``format`` qualifiers (Pydantic still validates
      these locally via ``EmailStr``/``date``/etc.).
    * Force every declared property into ``required`` (strict-mode
      requirement).  Optional-ness is expressed via Pydantic's
      ``anyOf``-with-null which is preserved.
    * Strip Pydantic-only keys (``title``, ``default``, ``examples``).
    """
    raw = model.model_json_schema(mode="serialization")
    defs = raw.pop("$defs", {})

    def _inline(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node and len(node) == 1:
                ref = node["$ref"]
                if not ref.startswith("#/$defs/"):
                    raise ValueError(f"unexpected $ref: {ref}")
                return _inline(deepcopy(defs[ref.split("/")[-1]]))
            return {k: _inline(v) for k, v in node.items()}
        if isinstance(node, list):
            return [_inline(x) for x in node]
        return node

    schema = _inline(raw)

    def _normalize(node: Any) -> Any:
        if isinstance(node, dict):
            for k in _DROP_KEYS:
                node.pop(k, None)
            if node.get("format") in _DROP_FORMATS:
                node.pop("format", None)
            if node.get("type") == "object":
                node.setdefault("additionalProperties", False)
                props = node.get("properties", {})
                if props:
                    # Strict mode: every declared property must be required.
                    node["required"] = sorted(props.keys())
            for v in node.values():
                _normalize(v)
        elif isinstance(node, list):
            for v in node:
                _normalize(v)
        return node

    return _normalize(schema)
