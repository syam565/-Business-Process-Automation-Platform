import React, { useEffect, useState } from "react";
import { ArrowDown, Pause, Play, Plus, Trash2 } from "lucide-react";
import { apiClient } from "../api/client";
import type { Workflow, WorkflowAction } from "../types";

export const WorkflowsPage: React.FC = () => {
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [triggerType, setTriggerType] = useState<"manual" | "webhook" | "schedule" | "event">("manual");
  const [steps, setSteps] = useState<WorkflowAction[]>([
    { key: "log_start", name: "Log Start", type: "log", config: { message: "Workflow started" } },
  ]);

  const loadWorkflows = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<Workflow[]>("/workflows");
      setWorkflows(res.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to load workflows");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadWorkflows();
  }, []);

  const addStep = (type: WorkflowAction["type"]) => {
    const idx = steps.length + 1;
    const defaultCfg =
      type === "approval"
        ? { message: "Manager approval required", approver_role: "MANAGER" }
        : type === "set_variable"
        ? { name: "status_flag", value: "DONE" }
        : { message: `Step ${idx} executed` };
    setSteps([
      ...steps,
      { key: `step_${idx}`, name: `${type.replace("_", " ")} ${idx}`, type, config: defaultCfg },
    ]);
  };

  const removeStep = (index: number) => {
    setSteps(steps.filter((_, i) => i !== index));
  };

  const createWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await apiClient.post("/workflows", {
        name,
        description,
        definition: { trigger: { type: triggerType }, actions: steps },
      });
      setName("");
      setDescription("");
      setMessage("Workflow created successfully");
      loadWorkflows();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to create workflow");
    }
  };

  const toggleActive = async (wf: Workflow) => {
    const endpoint = wf.status === "ACTIVE" ? "deactivate" : "activate";
    await apiClient.post(`/workflows/${wf.id}/${endpoint}`);
    loadWorkflows();
  };

  const executeWorkflow = async (wf: Workflow) => {
    setError("");
    setMessage("");
    try {
      const res = await apiClient.post(`/workflows/${wf.id}/execute`, { trigger_payload: {} });
      setMessage(`Executed "${wf.name}" — status: ${res.data.status}`);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Execution failed");
    }
  };

  const deleteWorkflow = async (wf: Workflow) => {
    if (!confirm(`Delete workflow "${wf.name}"?`)) return;
    await apiClient.delete(`/workflows/${wf.id}`);
    loadWorkflows();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Workflows & Visual Builder</h1>
        <p className="text-sm text-slate-500">Create, chain steps, activate, and execute rule-based workflows</p>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 text-red-700 text-sm border border-red-200">{error}</div>}
      {message && (
        <div className="p-3 rounded-lg bg-emerald-50 text-emerald-700 text-sm border border-emerald-200">
          {message}
        </div>
      )}

      <form onSubmit={createWorkflow} className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-semibold text-slate-900">Structured Visual Builder</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <input
            required
            placeholder="Workflow Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
          />
          <input
            placeholder="Description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
          />
          <select
            value={triggerType}
            onChange={(e) => setTriggerType(e.target.value as any)}
            className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
          >
            <option value="manual">Trigger: Manual</option>
            <option value="webhook">Trigger: Webhook</option>
            <option value="schedule">Trigger: Schedule</option>
            <option value="event">Trigger: Event</option>
          </select>
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => addStep("log")} className="px-3 py-1.5 text-xs bg-slate-100 hover:bg-slate-200 rounded-lg font-medium flex items-center gap-1">
            <Plus className="w-3.5 h-3.5" /> Log Step
          </button>
          <button type="button" onClick={() => addStep("set_variable")} className="px-3 py-1.5 text-xs bg-blue-50 text-blue-700 hover:bg-blue-100 rounded-lg font-medium flex items-center gap-1">
            <Plus className="w-3.5 h-3.5" /> Set Variable
          </button>
          <button type="button" onClick={() => addStep("approval")} className="px-3 py-1.5 text-xs bg-amber-50 text-amber-700 hover:bg-amber-100 rounded-lg font-medium flex items-center gap-1">
            <Plus className="w-3.5 h-3.5" /> Approval Node
          </button>
          <button type="button" onClick={() => addStep("webhook")} className="px-3 py-1.5 text-xs bg-indigo-50 text-indigo-700 hover:bg-indigo-100 rounded-lg font-medium flex items-center gap-1">
            <Plus className="w-3.5 h-3.5" /> Webhook Node
          </button>
        </div>

        <div className="flex flex-col items-start gap-1 bg-slate-50 p-4 rounded-lg border border-dashed border-slate-300">
          <div className="px-3 py-1.5 rounded bg-indigo-600 text-white text-xs font-semibold">
            TRIGGER: {triggerType.toUpperCase()}
          </div>
          {steps.map((step, i) => (
            <React.Fragment key={step.key}>
              <ArrowDown className="w-4 h-4 text-slate-400 ml-4" />
              <div className="w-full max-w-md flex items-center justify-between px-3 py-2 bg-white border border-slate-200 rounded-lg shadow-sm">
                <div>
                  <div className="text-sm font-medium text-slate-800">{step.name}</div>
                  <div className="text-xs text-slate-400">{step.type}</div>
                </div>
                <button
                  type="button"
                  onClick={() => removeStep(i)}
                  className="text-slate-400 hover:text-red-600"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </React.Fragment>
          ))}
        </div>

        <button
          type="submit"
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg"
        >
          Save Workflow
        </button>
      </form>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600 text-left">
            <tr>
              <th className="px-4 py-3 font-medium">Name</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Version</th>
              <th className="px-4 py-3 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr><td colSpan={4} className="px-4 py-6 text-center text-slate-400">Loading...</td></tr>
            ) : workflows.length === 0 ? (
              <tr><td colSpan={4} className="px-4 py-6 text-center text-slate-400">No workflows yet.</td></tr>
            ) : (
              workflows.map((wf) => (
                <tr key={wf.id}>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900">{wf.name}</div>
                    <div className="text-xs text-slate-500">{wf.description || "—"}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 text-xs font-semibold rounded-full ${
                      wf.status === "ACTIVE" ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-600"
                    }`}>
                      {wf.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-600">v{wf.current_version}</td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <button
                      onClick={() => toggleActive(wf)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 text-xs border border-slate-300 rounded hover:bg-slate-50"
                    >
                      {wf.status === "ACTIVE" ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                      {wf.status === "ACTIVE" ? "Pause" : "Activate"}
                    </button>
                    {wf.status === "ACTIVE" && (
                      <button
                        onClick={() => executeWorkflow(wf)}
                        className="px-2.5 py-1 text-xs bg-indigo-600 text-white rounded hover:bg-indigo-700"
                      >
                        Run
                      </button>
                    )}
                    <button
                      onClick={() => deleteWorkflow(wf)}
                      className="p-1 text-slate-400 hover:text-red-600"
                    >
                      <Trash2 className="w-4 h-4 inline" />
                    </button>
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
