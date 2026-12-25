"""Sequential workflow execution engine with connector and approval integration."""
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.connectors.registry import build_connector
from app.core.crypto import decrypt_config
from app.models.approval import Approval
from app.models.connector import Connector
from app.models.enums import ApprovalStatus, ExecutionStatus, StepStatus
from app.models.execution import ExecutionStep, WorkflowExecution
from app.models.workflow import WorkflowVersion
from app.services.rule_evaluator import evaluate_condition

logger = logging.getLogger(__name__)


def _execute_action_list(
    db: Session,
    execution: WorkflowExecution,
    actions: list[dict[str, Any]],
    context: dict[str, Any],
    order_counter: list[int],
    start_index: int = 0,
) -> tuple[ExecutionStatus, int | None]:
    """Execute a list of actions sequentially, returning (status, resume_index)."""
    for idx in range(start_index, len(actions)):
        action = actions[idx]
        order_counter[0] += 1
        step_order = order_counter[0]
        action_key = action.get("key", f"step_{step_order}")
        action_name = action.get("name", action_key)
        action_type = action.get("type", "log")
        config = action.get("config") or {}
        now = datetime.now(timezone.utc)

        step = ExecutionStep(
            execution_id=execution.id,
            step_key=action_key,
            step_name=action_name,
            step_type=action_type,
            step_order=step_order,
            status=StepStatus.RUNNING,
            input_data={"config": config, "context_snapshot": dict(context)},
            started_at=now,
        )
        db.add(step)
        db.flush()

        try:
            if action_type == "condition_branch":
                matched = evaluate_condition(action.get("condition"), context)
                branch = action.get("then_actions", []) if matched else action.get("else_actions", [])
                step.output_data = {
                    "condition_matched": matched,
                    "branch": "then" if matched else "else",
                }
                step.status = StepStatus.COMPLETED
                step.finished_at = datetime.now(timezone.utc)
                db.flush()

                branch_status, _ = _execute_action_list(db, execution, branch, context, order_counter)
                if branch_status in (ExecutionStatus.FAILED, ExecutionStatus.WAITING_APPROVAL):
                    return branch_status, idx + 1
                continue

            if action_type == "set_variable":
                var_name = config.get("name")
                if not var_name:
                    raise ValueError("set_variable action requires config.name")
                context[var_name] = config.get("value")
                step.output_data = {"set": {var_name: config.get("value")}}

            elif action_type == "transform":
                target = config.get("target")
                source = config.get("source")
                operation = config.get("operation", "copy")
                if not target or not source:
                    raise ValueError("transform action requires config.source and config.target")
                val = context.get(source)
                if operation == "upper" and isinstance(val, str):
                    val = val.upper()
                elif operation == "lower" and isinstance(val, str):
                    val = val.lower()
                elif operation == "multiply":
                    val = float(val) * float(config.get("factor", 1))
                context[target] = val
                step.output_data = {"target": target, "value": val}

            elif action_type == "log":
                message = config.get("message", f"Executed step {action_key}")
                logger.info("Workflow log step [%s]: %s", action_key, message)
                step.output_data = {"logged": message}

            elif action_type == "approval":
                step.status = StepStatus.WAITING_APPROVAL
                step.output_data = {
                    "message": config.get("message", "Awaiting human approval"),
                    "approver_role": config.get("approver_role", "MANAGER"),
                }
                db.flush()

                approval = Approval(
                    execution_id=execution.id,
                    step_id=step.id,
                    requested_by_id=execution.triggered_by_id,
                    status=ApprovalStatus.PENDING,
                    decision_comment=config.get("message"),
                )
                db.add(approval)
                db.flush()
                return ExecutionStatus.WAITING_APPROVAL, idx + 1

            elif action_type == "connector":
                connector_id = config.get("connector_id")
                operation = config.get("operation", "")
                params = config.get("params") or {}
                if not connector_id:
                    raise ValueError("connector action requires config.connector_id")
                conn_row = db.query(Connector).filter(Connector.id == UUID(str(connector_id))).first()
                if conn_row is None or not conn_row.is_active:
                    raise ValueError("Connector not found or inactive")
                instance = build_connector(conn_row.connector_type, decrypt_config(conn_row.config or {}))
                output = instance.execute(operation, params)
                step.output_data = output
                context[f"{action_key}_result"] = output

            elif action_type == "webhook":
                step.output_data = {
                    "status": "queued",
                    "url": config.get("url"),
                    "method": config.get("method", "POST"),
                }

            elif action_type == "email":
                step.output_data = {
                    "status": "queued",
                    "to": config.get("to"),
                    "subject": config.get("subject"),
                }

            elif action_type == "fail":
                raise RuntimeError(config.get("message", "Intentional step failure"))

            else:
                raise ValueError(f"Unsupported action type: {action_type}")

            step.status = StepStatus.COMPLETED
            step.finished_at = datetime.now(timezone.utc)
            db.flush()

        except Exception as exc:
            step.status = StepStatus.FAILED
            step.error_message = str(exc)
            step.finished_at = datetime.now(timezone.utc)
            execution.error_message = f"Step '{action_key}' failed: {exc}"
            db.flush()
            return ExecutionStatus.FAILED, None

    return ExecutionStatus.COMPLETED, None


def execute_workflow_run(
    db: Session,
    execution: WorkflowExecution,
    start_index: int = 0,
) -> WorkflowExecution:
    """Run (or resume) a WorkflowExecution using its pinned WorkflowVersion definition."""
    if execution.status == ExecutionStatus.CANCELLED:
        return execution

    execution.status = ExecutionStatus.RUNNING
    if execution.started_at is None:
        execution.started_at = datetime.now(timezone.utc)
    execution.error_message = None
    db.flush()

    version = (
        db.query(WorkflowVersion)
        .filter(WorkflowVersion.id == execution.workflow_version_id)
        .first()
    )
    if version is None:
        execution.status = ExecutionStatus.FAILED
        execution.error_message = "Workflow version definition not found"
        execution.finished_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(execution)
        return execution

    definition = version.definition or {}
    existing_ctx = (execution.result_payload or {}).get("context")
    context: dict[str, Any] = dict(existing_ctx if existing_ctx is not None else (execution.trigger_payload or {}))

    try:
        top_conditions = definition.get("conditions")
        if start_index == 0 and top_conditions is not None and not evaluate_condition(top_conditions, context):
            execution.status = ExecutionStatus.COMPLETED
            execution.result_payload = {
                "conditions_matched": False,
                "context": context,
                "message": "Top-level workflow conditions did not match; actions skipped.",
            }
            execution.finished_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(execution)
            return execution

        actions = definition.get("actions") or []
        existing_step_count = db.query(ExecutionStep).filter(ExecutionStep.execution_id == execution.id).count()
        order_counter = [existing_step_count]
        final_status, resume_index = _execute_action_list(
            db, execution, actions, context, order_counter, start_index=start_index
        )

        execution.status = final_status
        payload: dict[str, Any] = {
            "conditions_matched": True,
            "context": context,
        }
        if resume_index is not None:
            payload["resume_index"] = resume_index
        execution.result_payload = payload

        if final_status in (ExecutionStatus.COMPLETED, ExecutionStatus.FAILED):
            execution.finished_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(execution)
        return execution

    except Exception as exc:
        logger.exception("Workflow execution %s failed", execution.id)
        execution.status = ExecutionStatus.FAILED
        execution.error_message = str(exc)
        execution.finished_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(execution)
        return execution
