import React, { useEffect, useState } from "react";
import { Check, X } from "lucide-react";
import { apiClient } from "../api/client";
import { useAuth } from "../hooks/useAuth";
import type { Approval } from "../types";

export const ApprovalsPage: React.FC = () => {
  const { user } = useAuth();
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const res = await apiClient.get<Approval[]>("/approvals");
      setApprovals(res.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to load approvals");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const decide = async (id: string, action: "approve" | "reject") => {
    setError("");
    try {
      await apiClient.post(`/approvals/${id}/${action}`, { comment: comment || `${action}d via dashboard` });
      setComment("");
      load();
    } catch (err: any) {
      setError(err.response?.data?.detail || `Failed to ${action}`);
    }
  };

  const canDecide = user?.role === "ADMIN" || user?.role === "MANAGER";

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Human Approvals</h1>
        <p className="text-sm text-slate-500">Review and approve or reject paused workflow steps</p>
      </div>
      {error && <div className="p-3 rounded-lg bg-red-50 text-red-700 text-sm border border-red-200">{error}</div>}
      {canDecide && (
        <input
          placeholder="Optional decision comment..."
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          className="w-full max-w-md px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
        />
      )}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600 text-left">
            <tr>
              <th className="px-4 py-3">Execution</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Comment</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {approvals.length === 0 ? (
              <tr><td colSpan={4} className="px-4 py-6 text-center text-slate-400">No approval requests.</td></tr>
            ) : (
              approvals.map((ap) => (
                <tr key={ap.id}>
                  <td className="px-4 py-3 font-mono text-xs">{ap.execution_id.slice(0, 12)}…</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 text-xs font-semibold rounded-full ${
                      ap.status === "APPROVED" ? "bg-emerald-100 text-emerald-700"
                      : ap.status === "REJECTED" ? "bg-red-100 text-red-700"
                      : "bg-amber-100 text-amber-700"
                    }`}>{ap.status}</span>
                  </td>
                  <td className="px-4 py-3 text-slate-600">{ap.decision_comment || "—"}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    {canDecide && ap.status === "PENDING" && (
                      <>
                        <button onClick={() => decide(ap.id, "approve")} className="inline-flex items-center gap-1 px-2.5 py-1 text-xs bg-emerald-600 text-white rounded hover:bg-emerald-700">
                          <Check className="w-3 h-3" /> Approve
                        </button>
                        <button onClick={() => decide(ap.id, "reject")} className="inline-flex items-center gap-1 px-2.5 py-1 text-xs bg-red-600 text-white rounded hover:bg-red-700">
                          <X className="w-3 h-3" /> Reject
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
    </div>
  );
};
