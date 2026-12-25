export type UserRole = "ADMIN" | "MANAGER" | "EMPLOYEE";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  last_login_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
}

export type WorkflowStatus = "DRAFT" | "ACTIVE" | "PAUSED" | "ARCHIVED";
export type ExecutionStatus =
  | "PENDING"
  | "RUNNING"
  | "WAITING_APPROVAL"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export interface WorkflowAction {
  key: string;
  name: string;
  type:
    | "set_variable"
    | "log"
    | "transform"
    | "webhook"
    | "email"
    | "connector"
    | "approval"
    | "condition_branch"
    | "fail";
  config: Record<string, unknown>;
}

export interface WorkflowDefinition {
  trigger: { type: "manual" | "webhook" | "schedule" | "event"; config?: Record<string, unknown> };
  conditions?: { logic: "AND" | "OR"; rules: Array<Record<string, unknown>> } | null;
  actions: WorkflowAction[];
}

export interface Workflow {
  id: string;
  name: string;
  description?: string | null;
  status: WorkflowStatus;
  owner_id: string;
  current_version: number;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
  latest_definition?: WorkflowDefinition | null;
}

export interface ExecutionStep {
  id: string;
  execution_id: string;
  step_key: string;
  step_name: string;
  step_type: string;
  step_order: number;
  status: string;
  retry_count: number;
  error_message?: string | null;
  output_data?: Record<string, unknown> | null;
}

export interface WorkflowExecution {
  id: string;
  workflow_id: string;
  status: ExecutionStatus;
  idempotency_key?: string | null;
  trigger_payload: Record<string, unknown>;
  result_payload?: Record<string, unknown> | null;
  error_message?: string | null;
  created_at: string;
  steps: ExecutionStep[];
}

export type ConnectorType =
  | "EMAIL_SMTP_IMAP"
  | "GOOGLE_SHEETS"
  | "FILE"
  | "DATABASE"
  | "WEBHOOK";

export interface Connector {
  id: string;
  name: string;
  connector_type: ConnectorType;
  description?: string | null;
  config: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
}

export interface Approval {
  id: string;
  execution_id: string;
  step_id?: string | null;
  requested_by_id?: string | null;
  decided_by_id?: string | null;
  status: "PENDING" | "APPROVED" | "REJECTED";
  decision_comment?: string | null;
  decided_at?: string | null;
  created_at: string;
}

export interface AuditLog {
  id: string;
  actor_id?: string | null;
  action: string;
  entity_type: string;
  entity_id?: string | null;
  details: Record<string, unknown>;
  previous_hash?: string | null;
  record_hash: string;
  created_at: string;
}

export interface DeadLetterTask {
  id: string;
  task_name: string;
  celery_task_id?: string | null;
  execution_id?: string | null;
  error_message: string;
  retry_count: number;
  status: "OPEN" | "RETRYING" | "RESOLVED" | "DISCARDED";
  created_at: string;
}
