import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { AuditPage } from "./pages/AuditPage";
import { ConnectorsPage } from "./pages/ConnectorsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ExecutionsPage } from "./pages/ExecutionsPage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { UsersPage } from "./pages/UsersPage";
import { WorkflowsPage } from "./pages/WorkflowsPage";
import type { UserRole } from "./types";

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-500 text-sm">
        Loading AutoOps Studio...
      </div>
    );
  }
  return user ? <>{children}</> : <Navigate to="/login" replace />;
};

const RoleRoute: React.FC<{ allowed: UserRole[]; children: React.ReactNode }> = ({
  allowed,
  children,
}) => {
  const { user } = useAuth();
  if (!user || !allowed.includes(user.role)) {
    return (
      <div className="bg-white rounded-xl border border-red-200 p-8 text-center max-w-lg mx-auto mt-12">
        <h2 className="text-lg font-bold text-red-700 mb-2">Access Denied (403)</h2>
        <p className="text-sm text-slate-600">
          Your role ({user?.role || "UNKNOWN"}) does not have permission to view this page.
        </p>
      </div>
    );
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="workflows" element={<WorkflowsPage />} />
            <Route
              path="connectors"
              element={
                <RoleRoute allowed={["ADMIN", "MANAGER"]}>
                  <ConnectorsPage />
                </RoleRoute>
              }
            />
            <Route path="approvals" element={<ApprovalsPage />} />
            <Route path="executions" element={<ExecutionsPage />} />
            <Route
              path="audit"
              element={
                <RoleRoute allowed={["ADMIN", "MANAGER"]}>
                  <AuditPage />
                </RoleRoute>
              }
            />
            <Route
              path="users"
              element={
                <RoleRoute allowed={["ADMIN", "MANAGER"]}>
                  <UsersPage />
                </RoleRoute>
              }
            />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
