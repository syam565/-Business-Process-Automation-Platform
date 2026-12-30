import React from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  CheckCircle2,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Plug,
  ShieldCheck,
  Users,
  Zap,
} from "lucide-react";
import { useAuth } from "../hooks/useAuth";

export const Layout: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const navItems = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, show: true },
    { to: "/workflows", label: "Workflows", icon: GitBranch, show: true },
    { to: "/connectors", label: "Connectors", icon: Plug, show: user?.role !== "EMPLOYEE" },
    { to: "/approvals", label: "Approvals", icon: CheckCircle2, show: true },
    { to: "/executions", label: "Executions", icon: Activity, show: true },
    { to: "/audit", label: "Audit & DLQ", icon: ShieldCheck, show: user?.role !== "EMPLOYEE" },
    { to: "/users", label: "Users & Roles", icon: Users, show: user?.role !== "EMPLOYEE" },
  ];

  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col shrink-0">
        <div className="h-16 px-6 flex items-center gap-2 border-b border-slate-800">
          <Zap className="w-6 h-6 text-indigo-400" />
          <span className="font-bold text-lg tracking-tight">AutoOps Studio</span>
        </div>

        <nav className="flex-1 p-4 space-y-1">
          {navItems
            .filter((item) => item.show)
            .map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                    isActive
                      ? "bg-indigo-600 text-white"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`
                }
              >
                <Icon className="w-4 h-4" />
                {label}
              </NavLink>
            ))}
        </nav>

        <div className="p-4 border-t border-slate-800">
          <div className="text-xs text-slate-400 mb-1 truncate">{user?.email}</div>
          <div className="flex items-center justify-between">
            <span className="inline-block px-2 py-0.5 text-xs font-semibold rounded bg-indigo-500/20 text-indigo-300">
              {user?.role}
            </span>
            <button
              onClick={handleLogout}
              className="flex items-center gap-1 text-xs text-slate-300 hover:text-white"
            >
              <LogOut className="w-3.5 h-3.5" /> Logout
            </button>
          </div>
        </div>
      </aside>

      <main className="flex-1 overflow-auto p-8">
        <Outlet />
      </main>
    </div>
  );
};
