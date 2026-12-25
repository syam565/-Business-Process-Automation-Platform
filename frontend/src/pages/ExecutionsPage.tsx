import React, { useEffect, useState } from "react";
import { apiClient } from "../api/client";
import type { Workflow, WorkflowExecution } from "../types";

export const ExecutionsPage: React.FC = () => {
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const wfs = await apiClient.get<Workflow[]>("/workflows");
        const list = await Promise.all(
          wfs.data.map((wf) =>
            apiClient.get<WorkflowExecution[]>(`/workflows/${wf.id}/executions`).then((r) => r.data).catch(() => [])
          )
        );
        setExecutions(list.flat());
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Execution Monitoring</h1>
        <p className="text-sm text-slate-500">Inspect step-by-step workflow execution statuses and errors</p>
      </div>
      <div className="space-y-4">
        {loading ? (
          <div className="text-sm text-slate-500">Loading executions...</div>
        ) : executions.length === 0 ? (
          <div className="text-sm text-slate-500 bg-white p-6 rounded-xl border border-slate-200">No executions recorded yet.</div>
        ) : (
          executions.map((ex) => (
            <div key={ex.id} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <div className="font-mono text-xs text-slate-600">{ex.id}</div>
                <span className={`px-2 py-0.5 text-xs font-semibold rounded-full ${
                  ex.status === "COMPLETED" ? "bg-emerald-100 text-emerald-700"
                  : ex.status === "FAILED" ? "bg-red-100 text-red-700"
                  : ex.status === "WAITING_APPROVAL" ? "bg-amber-100 text-amber-700"
                  : "bg-slate-100 text-slate-700"
                }`}>{ex.status}</span>
              </div>
              {ex.error_message && <div className="text-xs text-red-600 bg-red-50 p-2 rounded">{ex.error_message}</div>}
              <div className="flex flex-wrap gap-2">
                {ex.steps.map((s) => (
                  <div key={s.id} className="px-2.5 py-1 text-xs rounded border border-slate-200 bg-slate-50">
                    {s.step_order}. {s.step_name} ({s.status})
                  </div>
                ))}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
