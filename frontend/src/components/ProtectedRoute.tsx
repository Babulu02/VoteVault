import React from "react";
import { Navigate } from "react-router-dom";
import { Spinner } from "./ui";
import { useSession } from "../context/SessionContext";

export interface ProtectedRouteProps {
  requiredRole: "voter" | "admin" | "approver";
  children: React.ReactElement;
}

export default function ProtectedRoute({ requiredRole, children }: ProtectedRouteProps) {
  const { user, loading } = useSession();

  if (loading) {
    return (
      <div style={{ padding: "2rem", textAlign: "center" }}>
        <Spinner label="Checking session..." />
      </div>
    );
  }

  if (!user || !user.authenticated || user.role !== requiredRole) {
    return <Navigate to="/access-denied" replace />;
  }

  return children;
}
