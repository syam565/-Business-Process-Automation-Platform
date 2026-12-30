import React, { useEffect, useState } from "react";
import { Shield, UserPlus } from "lucide-react";
import { apiClient } from "../api/client";
import { useAuth } from "../hooks/useAuth";
import type { User, UserRole } from "../types";

export const UsersPage: React.FC = () => {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("EMPLOYEE");

  const isAdmin = currentUser?.role === "ADMIN";

  const loadUsers = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get<User[]>("/users");
      setUsers(res.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to load users");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadUsers();
  }, []);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await apiClient.post("/users", {
        email,
        full_name: fullName,
        password,
        role,
      });
      setEmail("");
      setFullName("");
      setPassword("");
      setRole("EMPLOYEE");
      setMessage("User created successfully");
      loadUsers();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to create user");
    }
  };

  const handleRoleChange = async (userId: string, newRole: UserRole) => {
    setError("");
    setMessage("");
    try {
      await apiClient.patch(`/users/${userId}/role`, { role: newRole });
      setMessage("Role updated");
      loadUsers();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to update role");
    }
  };

  const handleToggleStatus = async (u: User) => {
    setError("");
    setMessage("");
    try {
      await apiClient.patch(`/users/${u.id}/status`, { is_active: !u.is_active });
      setMessage(`User ${!u.is_active ? "activated" : "deactivated"}`);
      loadUsers();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to update status");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <Shield className="w-6 h-6 text-indigo-600" /> User & Role Management
        </h1>
        <p className="text-sm text-slate-500">
          Manage ADMIN, MANAGER, and EMPLOYEE accounts and RBAC permissions
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-50 text-red-700 text-sm border border-red-200">
          {error}
        </div>
      )}
      {message && (
        <div className="p-3 rounded-lg bg-emerald-50 text-emerald-700 text-sm border border-emerald-200">
          {message}
        </div>
      )}

      {isAdmin && (
        <form
          onSubmit={handleCreateUser}
          className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4"
        >
          <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
            <UserPlus className="w-4 h-4 text-indigo-600" /> Create User (Admin Only)
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <input
              required
              type="text"
              placeholder="Full Name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <input
              required
              type="email"
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <input
              required
              type="password"
              minLength={8}
              placeholder="Password (min 8 chars)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as UserRole)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-sm"
            >
              <option value="EMPLOYEE">EMPLOYEE</option>
              <option value="MANAGER">MANAGER</option>
              <option value="ADMIN">ADMIN</option>
            </select>
          </div>
          <button
            type="submit"
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg"
          >
            Create User
          </button>
        </form>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600 text-left">
            <tr>
              <th className="px-4 py-3">User</th>
              <th className="px-4 py-3">Role</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-slate-400">
                  Loading users...
                </td>
              </tr>
            ) : users.length === 0 ? (
              <tr>
                <td colSpan={4} className="px-4 py-6 text-center text-slate-400">
                  No users found.
                </td>
              </tr>
            ) : (
              users.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900">{u.full_name}</div>
                    <div className="text-xs text-slate-500">{u.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    {isAdmin ? (
                      <select
                        value={u.role}
                        onChange={(e) => handleRoleChange(u.id, e.target.value as UserRole)}
                        className="px-2 py-1 border border-slate-300 rounded text-xs font-semibold"
                      >
                        <option value="EMPLOYEE">EMPLOYEE</option>
                        <option value="MANAGER">MANAGER</option>
                        <option value="ADMIN">ADMIN</option>
                      </select>
                    ) : (
                      <span className="px-2 py-0.5 text-xs font-semibold rounded bg-indigo-50 text-indigo-700">
                        {u.role}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 text-xs font-semibold rounded-full ${
                        u.is_active
                          ? "bg-emerald-100 text-emerald-700"
                          : "bg-red-100 text-red-700"
                      }`}
                    >
                      {u.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    {isAdmin && u.id !== currentUser?.id && (
                      <button
                        onClick={() => handleToggleStatus(u)}
                        className="px-2.5 py-1 text-xs border border-slate-300 rounded hover:bg-slate-50"
                      >
                        {u.is_active ? "Deactivate" : "Activate"}
                      </button>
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
