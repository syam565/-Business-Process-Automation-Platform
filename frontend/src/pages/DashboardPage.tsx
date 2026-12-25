import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, CheckCircle2, GitBranch, PlayCircle, XCircle } from "lucide-react";
import { apiClient } from "../api/client";
import type { Approval, Workflow, WorkflowExecution } from "../types";

export const DashboardPage: React.FC = () => {
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      setError("");
      try {
        const [wfRes, apRes] = await Promise.all([
          apiClient.get<Workflow[]>("/workflows"),
          apiClient.get<Approval[]>("/approvals"),
        ]);
        const wfs = wfRes.data;
        setWorkflows(wfs);
        setApprovals(apRes.data);

        const execArrays = await Promise.all(
          wfs.slice(0, 10).map((wf) =>
            apiClient
              .get<WorkflowExecution[]>(`/workflows/${wf.id}/executions`)
              .then((r) => r.data)
              .catch(() => [])
          )
        );
        setExecutions(execArrays.flat());
      } catch (err: any) {
        setError(err.response?.data?.detail || "Failed to load dashboard metrics");
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const totalWorkflows = workflows.length;
  const activeWorkflows = workflows.filter((w) => w.status === "ACTIVE").length;
  const totalExecutions = executions.length;
  const succeeded = executions.filter((e) => e.status === "COMPLETED").length;
  const failed = executions.filter((e) => e.status === "FAILED").length;
  const pendingApprovals = approvals.filter((a) => a.status === "PENDING").length;

  const chartData = [
    { name: "Completed", count: succeeded },
    { name: "Failed", count: failed },
    { name: "Waiting", count: executions.filter((e) => e.status === "WAITING_APPROVAL").length },
    { name: "Running", count: executions.filter((e) => e.status === "RUNNING").length },
  ];

  const cards = [
    { label: "Total Workflows", value: totalWorkflows, icon: GitBranch, color: "text-indigo-600" },
    { label: "Active Workflows", value: activeWorkflows, icon: PlayCircle, color: "text-emerald-600" },
    { label: "Total Executions", value: totalExecutions, icon: Activity, color: "text-blue-600" },
    { label: "Succeeded", value: succeeded, icon: CheckCircle2, color: "text-green-600" },
    { label: "Failed", value: failed, icon: XCircle, color: "text-red-600" },
    { label: "Pending Approvals", value: pendingApprovals, icon: CheckCircle2, color: "text-amber-600" },
  ];

  if (loading) {
    return <div className="text-slate-500 text-sm">Loading dashboard...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
        <p className="text-sm text-slate-500">Live overview from AutoOps Studio backend</p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-50 text-red-700 text-sm border border-red-200">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {cards.map(({ label, value, icon: Icon, color }) => (
          <div key={label} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium text-slate-500">{label}</span>
              <Icon className={`w-4 h-4 ${color}`} />
            </div>
            <div className="text-2xl font-bold text-slate-900">{value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900 mb-4">Execution Status Distribution</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#4f46e5" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900 mb-4">Recent Workflow Activity</h2>
          {executions.length === 0 ? (
            <p className="text-sm text-slate-500">No executions yet. Activate and run a workflow to see activity.</p>
          ) : (
            <div className="space-y-3">
              {executions.slice(0, 6).map((ex) => (
                <div
                  key={ex.id}
                  className="flex items-center justify-between py-2 border-b border-slate-100 last:border-0"
                >
                  <div>
                    <div className="text-sm font-medium text-slate-800">{ex.id.slice(0, 8)}…</div>
                    <div className="text-xs text-slate-400">
                      {new Date(ex.created_at).toLocaleString()}
                    </div>
                  </div>
                  <span
                    className={`px-2 py-0.5 text-xs font-semibold rounded-full ${
                      ex.status === "COMPLETED"
                        ? "bg-emerald-100 text-emerald-700"
                        : ex.status === "FAILED"
                        ? "bg-red-100 text-red-700"
                        : ex.status === "WAITING_APPROVAL"
                        ? "bg-amber-100 text-amber-700"
                        : "bg-slate-100 text-slate-700"
                    }`}
                  >
                    {ex.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
