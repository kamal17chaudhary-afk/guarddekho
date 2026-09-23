import { useAuth } from "@/context/AuthContext";
import { Navigate } from "react-router-dom";
import { LoadingScreen } from "@/components/common";

export default function ProtectedRoute({ children, role }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingScreen label="Verifying access…" />;
  if (!user) return <Navigate to="/login" replace />;
  if (role && !user.roles?.includes(role)) {
    const fallback = user.roles?.includes("admin") ? "/admin" : user.roles?.includes("agency") ? "/agency" : "/dashboard";
    return <Navigate to={fallback} replace />;
  }
  return children;
}
