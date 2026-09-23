import { ShieldCheck, ArrowLeft, BadgeCheck, Lock } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { googleLogin } from "@/components/common";
import { useAuth } from "@/context/AuthContext";
import { Navigate } from "react-router-dom";

export default function Login() {
  const { user, loading } = useAuth();
  if (!loading && user) {
    const to = user.roles?.includes("admin") ? "/admin" : user.roles?.includes("agency") && user.active_role === "agency" ? "/agency" : "/dashboard";
    return <Navigate to={to} replace />;
  }
  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between bg-navy-900 text-white p-12 relative overflow-hidden">
        <div className="absolute inset-0 hero-grid opacity-[0.06]" />
        <Link to="/" className="flex items-center gap-2 relative z-10">
          <div className="w-9 h-9 rounded-lg bg-brand flex items-center justify-center"><ShieldCheck className="w-5 h-5" /></div>
          <span className="font-heading text-xl font-extrabold">Guard<span className="text-brand">X</span></span>
        </Link>
        <div className="relative z-10">
          <h1 className="font-heading text-4xl font-extrabold tracking-tighter leading-tight">One platform for<br />professional security.</h1>
          <p className="mt-4 text-navy-300 max-w-md">Find, compare, hire and manage verified security agencies, guards and technology — all in one place.</p>
          <div className="mt-8 space-y-3">
            {["PSARA & GST verified agencies", "Transparent quotation marketplace", "Digital contracts & attendance"].map((t) => (
              <div key={t} className="flex items-center gap-2 text-sm text-navy-200"><BadgeCheck size={16} className="text-brand" /> {t}</div>
            ))}
          </div>
        </div>
        <p className="relative z-10 text-xs text-navy-500">Secured with encrypted authentication · Role-based access</p>
      </div>

      <div className="flex flex-col items-center justify-center p-8">
        <div className="w-full max-w-sm">
          <Link to="/" className="inline-flex items-center gap-1 text-sm text-navy-500 hover:text-brand mb-8"><ArrowLeft size={16} /> Back to home</Link>
          <h2 className="font-heading text-3xl font-bold text-navy-900 tracking-tight">Welcome to GuardX</h2>
          <p className="mt-2 text-navy-500">Sign in or create your account to continue.</p>
          <Button className="mt-8 w-full h-12 bg-white border border-navy-200 text-navy-900 hover:bg-navy-50 font-semibold" onClick={googleLogin} data-testid="google-login-btn">
            <img src="https://www.svgrepo.com/show/475656/google-color.svg" alt="" className="w-5 h-5 mr-2" /> Continue with Google
          </Button>
          <div className="mt-6 flex items-start gap-2 text-xs text-navy-500 bg-navy-50 border border-navy-200 rounded-lg p-3">
            <Lock size={14} className="mt-0.5 shrink-0 text-brand" />
            <span>New customers get a Customer account automatically. Register your agency after signing in to access the Agency portal.</span>
          </div>
          <p className="mt-6 text-xs text-navy-400 text-center">By continuing you agree to our <Link to="/legal/terms" className="underline">Terms</Link> & <Link to="/legal/privacy" className="underline">Privacy Policy</Link>.</p>
        </div>
      </div>
    </div>
  );
}
