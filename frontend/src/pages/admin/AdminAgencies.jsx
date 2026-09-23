import { useState, useEffect } from "react";
import { toast } from "sonner";
import { Building2 } from "lucide-react";
import api from "@/lib/api";
import DashboardShell from "@/components/layout/DashboardShell";
import { adminMenu } from "@/config/menus";
import { PageHeader } from "@/components/KpiCard";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { StatusPill, VerifiedBadge, Stars, inr, LoadingScreen } from "@/components/common";

export default function AdminAgencies() {
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState("");
  const load = () => api.get("/admin/agencies").then((r) => setRows(r.data)).catch(() => setRows([]));
  useEffect(() => { load(); }, []);

  const setStatus = async (a, status) => {
    try { await api.post(`/admin/agencies/${a.id}/verify`, { status }); toast.success(`${a.name} → ${status}`); load(); } catch (e) { toast.error("Failed"); }
  };

  const filtered = (rows || []).filter((a) => a.name.toLowerCase().includes(q.toLowerCase()));

  return (
    <DashboardShell menu={adminMenu} title="Agencies">
      <PageHeader title="Manage Agencies" subtitle="All registered agencies with verification controls."
        action={<Input placeholder="Search agencies…" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" data-testid="agency-search" />} />
      {!rows ? <LoadingScreen /> : (
        <div className="bg-white border border-navy-200 rounded-xl overflow-x-auto">
          <table className="w-full text-sm min-w-[860px]">
            <thead className="bg-navy-50 text-navy-500 text-xs uppercase"><tr><th className="text-left p-3">Agency</th><th className="text-left p-3">City</th><th className="p-3">Rating</th><th className="p-3">Guards</th><th className="p-3">Plan</th><th className="p-3">Verified</th><th className="p-3">Set Status</th></tr></thead>
            <tbody>
              {filtered.map((a) => (
                <tr key={a.id} className="border-t border-navy-100" data-testid={`admin-agency-${a.id}`}>
                  <td className="p-3 font-medium text-navy-900">{a.name}</td>
                  <td className="p-3 text-navy-600">{a.head_office?.city}</td>
                  <td className="p-3 text-center"><Stars value={a.rating} size={11} /></td>
                  <td className="p-3 text-center text-navy-600">{a.total_guards}</td>
                  <td className="p-3 text-center text-navy-600">{a.subscription_plan}</td>
                  <td className="p-3 text-center"><VerifiedBadge verified={a.verified} /></td>
                  <td className="p-3">
                    <Select value={a.verification_status} onValueChange={(v) => setStatus(a, v)}>
                      <SelectTrigger className="h-8 w-40" data-testid={`status-select-${a.id}`}><SelectValue /></SelectTrigger>
                      <SelectContent>{["PENDING", "UNDER_REVIEW", "VERIFIED", "REJECTED", "EXPIRED"].map((s) => <SelectItem key={s} value={s}>{s.replace(/_/g, " ")}</SelectItem>)}</SelectContent>
                    </Select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </DashboardShell>
  );
}
