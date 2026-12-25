import React, { useEffect, useState } from "react";
import { Plug, Trash2 } from "lucide-react";
import { apiClient } from "../api/client";
import type { Connector, ConnectorType } from "../types";

export const ConnectorsPage: React.FC = () => {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [name, setName] = useState("");
  const [type, setType] = useState<ConnectorType>("WEBHOOK");
  const [endpoint, setEndpoint] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const res = await apiClient.get<Connector[]>("/connectors");
      setConnectors(res.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to load connectors");
    }
  };

  useEffect(() => {
    load();
  }, []);

  const createConnector = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    const config =
      type === "WEBHOOK"
        ? { url: endpoint }
        : type === "EMAIL_SMTP_IMAP"
        ? { smtp_host: endpoint, smtp_port: 587 }
        : type === "FILE"
        ? { base_dir: endpoint || "/tmp/autoops_files" }
        : { spreadsheet_id: endpoint };

    try {
      await apiClient.post("/connectors", { name, connector_type: type, config });
      setName("");
      setEndpoint("");
      setMessage("Connector saved with encrypted credentials");
      load();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to create connector");
    }
  };

  const testConnector = async (id: string) => {
    setError("");
    setMessage("");
    try {
      const res = await apiClient.post(`/connectors/${id}/test`);
      setMessage(`Connection test OK: ${JSON.stringify(res.data.details)}`);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Connection test failed");
    }
  };

  const removeConnector = async (id: string) => {
    try {
      await apiClient.delete(`/connectors/${id}`);
      load();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Delete failed (ADMIN only)");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Connector Library</h1>
        <p className="text-sm text-slate-500">Manage Email, File, Google Sheets, Database, and Webhook connectors</p>
      </div>
      {error && <div className="p-3 rounded-lg bg-red-50 text-red-700 text-sm border border-red-200">{error}</div>}
      {message && <div className="p-3 rounded-lg bg-emerald-50 text-emerald-700 text-sm border border-emerald-200">{message}</div>}

      <form onSubmit={createConnector} className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm grid grid-cols-1 md:grid-cols-4 gap-4">
        <input required placeholder="Connector Name" value={name} onChange={(e) => setName(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm" />
        <select value={type} onChange={(e) => setType(e.target.value as ConnectorType)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm">
          <option value="WEBHOOK">Webhook</option>
          <option value="EMAIL_SMTP_IMAP">Email (SMTP/IMAP)</option>
          <option value="FILE">File (CSV/XLSX)</option>
          <option value="GOOGLE_SHEETS">Google Sheets</option>
          <option value="DATABASE">Database</option>
        </select>
        <input placeholder="Host / URL / Path / Sheet ID" value={endpoint} onChange={(e) => setEndpoint(e.target.value)} className="px-3 py-2 border border-slate-300 rounded-lg text-sm" />
        <button type="submit" className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700">
          Add Connector
        </button>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {connectors.map((c) => (
          <div key={c.id} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-2">
                <Plug className="w-4 h-4 text-indigo-600" />
                <span className="font-semibold text-slate-900">{c.name}</span>
              </div>
              <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600">{c.connector_type}</span>
            </div>
            <div className="text-xs text-slate-500 font-mono bg-slate-50 p-2 rounded">
              {JSON.stringify(c.config)}
            </div>
            <div className="flex items-center justify-between pt-2">
              <button onClick={() => testConnector(c.id)} className="text-xs px-3 py-1.5 border border-slate-300 rounded hover:bg-slate-50">
                Test Connection
              </button>
              <button onClick={() => removeConnector(c.id)} className="text-slate-400 hover:text-red-600">
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
