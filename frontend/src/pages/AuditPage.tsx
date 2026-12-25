import React, { useEffect, useState } from "react";
import { Download, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { apiClient } from "../api/client";
import { useAuth } from "../hooks/useAuth";
import type { AuditLog, DeadLetterTask } from "../types";

export const AuditPage: React.FC = () => {
  const { user } = useAuth();
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [dlq, setDlq] = useState<DeadLetterTask[]>([]);
  const [verifyMsg, setVerifyMsg] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const logRes = await apiClient.get<AuditLog[]>("/audit-logs");
      setLogs(logRes.data);
      if (user?.role === "ADMIN") {
        const dlqRes = await apiClient.get<DeadLetterTask[]>("/dead-letters");
        setDlq(dlqRes.data);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to load audit data");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const verifyChain = async () => {
    setError("");
    try {
      const res = await apiClient.post("/audit-logs/verify");
      setVerifyMsg(
        res.data.valid
          ? `Chain VALID (${res.data.checked} records verified)`
          : `Chain BROKEN: ${res.data.reason}`
      );
    } catch (err: any) {
      setError(err.response?.data?.detail || "Verification failed");
    }
  };

  const exportCsv = async () => {
    const res = await apiClient.get("/audit-logs/export?format=csv", { responseType: "blob" });
    const url = window.URL.createObjectURL(new Blob([res.data]));
    const a = document.createElement("a");
    a.href = url;
    a.download = "audit_logs.csv";
    a.click();
  };

  const dlqAction = async (id: string, action: "retry" | "discard") => {
    await apiClient.post(`/dead-letters/${id}/${action}`);
    load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Audit Logs & Dead-Letter Queue</h1>
          <p className="text-sm text-slate-500">Tamper-evident SHA-256 hash chain and failed task management</p>
        </div>
        <div className="flex gap-2">
          <button onClick={exportCsv} className="inline-flex items-center gap-1.5 px-3 py-2 text-sm border border-slate-300 bg-white rounded-lg hover:bg-slate-50">
            <Download className="w-4 h-4" /> Export CSV
          </button>
          {user?.role === "ADMIN" && (
            <button onClick={verifyChain} className="inline-flex items-center gap-1.5 px-3 py-2 text-sm bg-indigo-600 text-white rounded-lg hover:bg-indigo-700">
              <ShieldCheck className="w-4 h-4" /> Verify Integrity
            </button>
          )}
        </div>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 text-red-700 text-sm border border-red-200">{error}</div>}
      {verifyMsg && <div className="p-3 rounded-lg bg-emerald-50 text-emerald-700 text-sm border border-emerald-200">{verifyMsg}</div>}

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 font-semibold text-sm text-slate-800">Audit Trail</div>
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-600 text-left">
            <tr>
              <th className="px-4 py-2">Action</th>
              <th className="px-4 py-2">Entity</th>
              <th className="px-4 py-2">Record Hash</th>
              <th className="px-4 py-2">Time</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {logs.length === 0 ? (
              <tr><td colSpan={4} className="px-4 py-4 text-center text-slate-400">No audit records yet.</td></tr>
            ) : (
              logs.map((l) => (
                <tr key={l.id}>
                  <td className="px-4 py-2 font-medium text-slate-800">{l.action}</td>
                  <td className="px-4 py-2 text-slate-600">{l.entity_type}</td>
                  <td className="px-4 py-2 font-mono text-slate-500">{l.record_hash.slice(0, 16)}…</td>
                  <td className="px-4 py-2 text-slate-500">{new Date(l.created_at).toLocaleString()}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {user?.role === "ADMIN" && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 font-semibold text-sm text-slate-800">Dead-Letter Queue</div>
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-600 text-left">
              <tr>
                <th className="px-4 py-2">Task</th>
                <th className="px-4 py-2">Error</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {dlq.length === 0 ? (
                <tr><td colSpan={4} className="px-4 py-4 text-center text-slate-400">No dead-letter tasks.</td></tr>
              ) : (
                dlq.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-2 font-medium">{item.task_name}</td>
                    <td className="px-4 py-2 text-red-600">{item.error_message}</td>
                    <td className="px-4 py-2">{item.status}</td>
                    <td className="px-4 py-2 text-right space-x-2">
                      {item.status === "OPEN" && (
                        <>
                          <button onClick={() => dlqAction(item.id, "retry")} className="inline-flex items-center gap-1 px-2 py-1 bg-indigo-600 text-white rounded">
                            <RefreshCw className="w-3 h-3" /> Retry
                          </button>
                          <button onClick={() => dlqAction(item.id, "discard")} className="inline-flex items-center gap-1 px-2 py-1 bg-slate-200 text-slate-700 rounded">
                            <Trash2 className="w-3 h-3" /> Discard
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
