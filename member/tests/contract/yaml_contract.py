"""발행 계약(yaml)을 읽어 검증 틀로 바꾸고 예시 값으로 사건 본문을 만드는 도우미(서비스 간 계약 시험 공용)."""

from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

API_DIR = Path(__file__).resolve().parents[3] / "docs" / "design" / "api"


def load_spec(name: str) -> dict[str, Any]:
    """docs/design/api/{name} yaml을 읽음."""
    return yaml.safe_load((API_DIR / name).read_text(encoding="utf-8"))


def _resolve(node: Any, spec: dict[str, Any]) -> Any:
    """$ref를 풀고 allOf를 하나의 객체 틀로 합침. nullable은 null 허용으로 바꿈."""
    if isinstance(node, list):
        return [_resolve(item, spec) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        target: Any = spec
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        return _resolve(target, spec)
    node = {key: _resolve(value, spec) for key, value in node.items()}
    if "allOf" in node:
        merged: dict[str, Any] = {"type": "object", "properties": {}, "required": []}
        for part in node.pop("allOf"):
            merged["properties"].update(part.get("properties", {}))
            merged["required"] += part.get("required", [])
        node.update({"properties": {**merged["properties"], **node.get("properties", {})},
                     "required": merged["required"] + node.get("required", [])})
    if node.pop("nullable", False) and "type" in node:
        node["type"] = [node["type"], "null"]
    return node


def event_schema(spec_name: str, schema_name: str) -> dict[str, Any]:
    """사건 틀(components.schemas.{schema_name})을 풀어서 반환함."""
    spec = load_spec(spec_name)
    return _resolve(spec["components"]["schemas"][schema_name], spec)


def example_of(schema: dict[str, Any]) -> Any:
    """틀의 example · enum · 형식으로 계약을 만족하는 값을 만듦(필수 칸 중심)."""
    if "example" in schema:
        return schema["example"]
    kind = schema.get("type")
    kind = next(item for item in kind if item != "null") if isinstance(kind, list) else kind
    if "enum" in schema:
        return schema["enum"][0]
    if kind == "object":
        return {name: example_of(sub) for name, sub in schema.get("properties", {}).items()
                if name in schema.get("required", [])}
    if kind == "array":
        return [example_of(schema["items"])] if schema.get("minItems", 0) else []
    return {"string": "x", "integer": schema.get("minimum", 1), "number": 0.5, "boolean": True}[kind]


def contract_errors(schema: dict[str, Any], instance: Any) -> list[str]:
    """계약 위반 목록(빈 목록이면 통과)."""
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in Draft202012Validator(schema).iter_errors(instance)]
