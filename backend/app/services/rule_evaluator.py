"""Safe rule-based condition evaluator (no eval() or exec())."""
from typing import Any

from app.schemas.workflow import ConditionGroup, ConditionRule

_MISSING = object()


def resolve_field(context: dict[str, Any], field_path: str) -> Any:
    """Safely resolve a dot-notated field path from a nested dictionary context.

    Returns `_MISSING` if any segment does not exist.
    """
    current: Any = context
    for part in field_path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return _MISSING
    return current


def _to_number(val: Any) -> float | None:
    if isinstance(val, bool) or val is _MISSING or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def evaluate_rule(rule: ConditionRule | dict[str, Any], context: dict[str, Any]) -> bool:
    """Evaluate a single leaf ConditionRule against execution context."""
    parsed = rule if isinstance(rule, ConditionRule) else ConditionRule.model_validate(rule)
    actual = resolve_field(context, parsed.field)
    expected = parsed.value
    op = parsed.operator

    if op == "exists":
        return actual is not _MISSING and actual is not None
    if op == "not_exists":
        return actual is _MISSING or actual is None

    if actual is _MISSING:
        return op == "not_equals"

    if op == "equals":
        return actual == expected
    if op == "not_equals":
        return actual != expected

    if op in ("greater_than", "less_than", "greater_than_or_equal", "less_than_or_equal"):
        actual_num = _to_number(actual)
        expected_num = _to_number(expected)
        if actual_num is None or expected_num is None:
            return False
        if op == "greater_than":
            return actual_num > expected_num
        if op == "less_than":
            return actual_num < expected_num
        if op == "greater_than_or_equal":
            return actual_num >= expected_num
        if op == "less_than_or_equal":
            return actual_num <= expected_num

    if op == "contains":
        if isinstance(actual, str):
            return str(expected) in actual
        if isinstance(actual, (list, tuple, set, dict)):
            return expected in actual
        return False

    if op == "not_contains":
        if isinstance(actual, str):
            return str(expected) not in actual
        if isinstance(actual, (list, tuple, set, dict)):
            return expected not in actual
        return True

    raise ValueError(f"Unsupported condition operator: {op}")


def evaluate_condition(
    condition: ConditionGroup | ConditionRule | dict[str, Any] | None,
    context: dict[str, Any],
) -> bool:
    """Recursively evaluate a ConditionGroup (AND/OR) or single ConditionRule."""
    if condition is None:
        return True

    if isinstance(condition, ConditionRule):
        return evaluate_rule(condition, context)

    if isinstance(condition, ConditionGroup):
        group = condition
    elif isinstance(condition, dict):
        if "logic" in condition or "rules" in condition:
            group = ConditionGroup.model_validate(condition)
        else:
            return evaluate_rule(ConditionRule.model_validate(condition), context)
    else:
        raise ValueError("Invalid condition structure")

    results = [evaluate_condition(item, context) for item in group.rules]
    if group.logic == "AND":
        return all(results)
    if group.logic == "OR":
        return any(results)
    raise ValueError(f"Unsupported logical operator: {group.logic}")
