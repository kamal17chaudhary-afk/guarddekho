import { Link } from "react-router-dom";
import { Logo } from "@/components/layout/PublicNav";

const COLS = [
  { title: "Platform", links: [["Find Agencies", "/agencies"], ["Services", "/services"], ["How It Works", "/how-it-works"], ["Pricing", "/pricing"]] },
  { title: "For Agencies", links: [["Join as Agency", "/for-agencies"], ["Subscription Plans", "/pricing"], ["Agency Login", "/login"]] },
  { title: "Company", links: [["About Us", "/about"], ["Contact", "/contact"], ["FAQ", "/faq"], ["Cities", "/agencies"]] },
  { title: "Legal", links: [["Terms & Conditions", "/legal/terms"], ["Privacy Policy", "/legal/privacy"], ["Marketplace Disclaimer", "/legal/disclaimer"], ["Verification Policy", "/legal/verification"]] },
];

export default function Footer() {
  return (
    <footer className="bg-navy-900 text-navy-300">
      <div className="max-w-7xl mx-auto px-6 py-16 grid gap-12 md:grid-cols-2 lg:grid-cols-6">
        <div className="lg:col-span-2">
          <Logo light />
          <p className="mt-4 text-sm text-navy-400 max-w-xs leading-relaxed">
            India's verified security services marketplace. Find. Compare. Hire. Manage — one platform for professional security services.
          </p>
          <p className="mt-4 brand-label text-brand">Find · Compare · Hire · Manage</p>
        </div>
        {COLS.map((c) => (
          <div key={c.title}>
            <h4 className="text-white font-heading font-semibold mb-4 text-sm">{c.title}</h4>
            <ul className="space-y-2.5">
              {c.links.map(([l, to]) => (
                <li key={l}><Link to={to} className="text-sm text-navy-400 hover:text-brand transition-colors">{l}</Link></li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-navy-800">
        <div className="max-w-7xl mx-auto px-6 py-6 flex flex-col md:flex-row justify-between gap-3 text-xs text-navy-500">
          <p>© {new Date().getFullYear()} GuardX Technologies. All rights reserved.</p>
          <p>GuardX is a technology marketplace facilitating connections between customers and security service providers.</p>
        </div>
      </div>
    </footer>
  );
}

export function PublicLayout({ children }) {
  return <div className="min-h-screen flex flex-col">{children}</div>;
}
