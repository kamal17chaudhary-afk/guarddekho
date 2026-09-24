import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { ShieldCheck, Menu, X, ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";
import { googleLogin } from "@/components/common";

const NAV = [
  { label: "Services", to: "/services" },
  { label: "Find Agencies", to: "/agencies" },
  { label: "How It Works", to: "/how-it-works" },
  { label: "For Agencies", to: "/for-agencies" },
  { label: "Pricing", to: "/pricing" },
];

export function Logo({ light }) {
  return (
    <Link to="/" className="flex items-center gap-2" data-testid="logo-home-link">
      <div className="w-9 h-9 rounded-lg bg-brand flex items-center justify-center shadow-lg shadow-brand/30">
        <ShieldCheck className="w-5 h-5 text-white" />
      </div>
      <span className={`font-heading text-xl font-extrabold tracking-tight ${light ? "text-white" : "text-navy-900"}`}>
        Guard<span className="text-brand">7</span>
      </span>
    </Link>
  );
}

export default function PublicNav() {
  const [open, setOpen] = useState(false);
  const { user } = useAuth();
  const location = useLocation();
  const dashPath = user?.roles?.includes("admin") && user?.active_role === "admin" ? "/admin"
    : user?.roles?.includes("agency") && user?.active_role === "agency" ? "/agency" : "/dashboard";

  return (
    <header className="sticky top-0 z-50 glass-nav border-b border-navy-200">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
        <div className="flex items-center gap-8">
          <Logo />
          <nav className="hidden lg:flex items-center gap-6">
            {NAV.map((n) => (
              <Link key={n.to} to={n.to} data-testid={`nav-${n.to.slice(1)}`}
                className={`text-sm font-medium transition-colors hover:text-brand ${location.pathname === n.to ? "text-brand" : "text-navy-700"}`}>
                {n.label}
              </Link>
            ))}
          </nav>
        </div>
        <div className="hidden lg:flex items-center gap-3">
          {user ? (
            <Link to={dashPath}><Button className="bg-navy-900 hover:bg-navy-800" data-testid="nav-dashboard-btn">Dashboard</Button></Link>
          ) : (
            <>
              <Button variant="ghost" className="text-navy-700 hover:text-brand" onClick={googleLogin} data-testid="nav-login-btn">Log in</Button>
              <Button className="bg-brand hover:bg-brand-600 text-white" onClick={googleLogin} data-testid="nav-getstarted-btn">Get Started</Button>
            </>
          )}
        </div>
        <button className="lg:hidden text-navy-900" onClick={() => setOpen(!open)} data-testid="nav-mobile-toggle">
          {open ? <X /> : <Menu />}
        </button>
      </div>
      {open && (
        <div className="lg:hidden bg-white border-t border-navy-200 px-4 py-4 space-y-2">
          {NAV.map((n) => (
            <Link key={n.to} to={n.to} onClick={() => setOpen(false)} className="block py-2 text-navy-700 font-medium">{n.label}</Link>
          ))}
          {user ? (
            <Link to={dashPath}><Button className="w-full bg-navy-900">Dashboard</Button></Link>
          ) : (
            <Button className="w-full bg-brand hover:bg-brand-600" onClick={googleLogin}>Get Started</Button>
          )}
        </div>
      )}
    </header>
  );
}
