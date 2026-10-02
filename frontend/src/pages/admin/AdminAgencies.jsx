import { useState, useEffect } from "react";
import { toast } from "sonner";
import { Building2, Eye, FileText, Loader2 } from "lucide-react";
import api from "@/lib/api";
import DashboardShell from "@/components/layout/DashboardShell";
import { adminMenu } from "@/config/menus";
import { PageHeader } from "@/components/KpiCard";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { StatusPill, VerifiedBadge, Stars, LoadingScreen } from "@/components/common";

const BACKEND = process.env.REACT_APP_BACKEND_URL;

export default function AdminAgencies() {
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState("");
  const [detail, setDetail] = useState(null); // { agency, documents } | null
  const [loadingDocs, setLoadingDocs] = useState(false);
  const load = () => api.get("/admin/agencies").then((r) => setRows(r.data)).catch(() => setRows([]));
  useEffect(() => { load(); }, []);

  const setStatus = async (a, status) => {
    try { await api.post(`/admin/agencies/${a.id}/verify`, { status }); toast.success(`${a.name} → ${status}`); load(); }
    catch (e) { if (!e.isAuthError) toast.error("Could not update status. Please try again."); }
  };

  const openDetails = async (a) => {
    setLoadingDocs(true);
    setDetail({ agency: a, documents: null });
    try {
      const { data } = await api.get(`/admin/agencies/${a.id}/documents`);
      setDetail({ agency: { ...a, ...data.agency }, documents: data.documents });
    } catch (e) {
      if (!e.isAuthError) toast.error("Could not load documents.");
      setDetail({ agency: a, documents: [] });
    } finally { setLoadingDocs(false); }
  };

  const filtered = (rows || []).filter((a) => a.name.toLowerCase().includes(q.toLowerCase()));

  return (
    <DashboardShell menu={adminMenu} title="Agencies">
      <PageHeader title="Manage Agencies" subtitle="All registered agencies with verification controls."
        action={<Input placeholder="Search agencies…" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" data-testid="agency-search" />} />
      {!rows ? <LoadingScreen /> : (
        <div className="bg-white border border-navy-200 rounded-xl overflow-x-auto">
          <table className="w-full text-sm min-w-[920px]">
            <thead className="bg-navy-50 text-navy-500 text-xs uppercase"><tr><th className="text-left p-3">Agency</th><th className="text-left p-3">City</th><th className="p-3">Rating</th><th className="p-3">Guards</th><th className="p-3">Plan</th><th className="p-3">Verified</th><th className="p-3">Set Status</th><th className="p-3">Details</th></tr></thead>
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
                  <td className="p-3 text-center">
                    <Button size="sm" variant="outline" className="border-navy-300" onClick={() => openDetails(a)} data-testid={`view-details-${a.id}`}><Eye size={14} className="mr-1" /> View</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Dialog open={!!detail} onOpenChange={(o) => !o && setDetail(null)}>
        <DialogContent className="max-w-2xl" data-testid="agency-detail-modal">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2"><Building2 size={18} className="text-brand" /> {detail?.agency?.name}</DialogTitle>
            <DialogDescription>Agency profile summary and verification documents.</DialogDescription>
          </DialogHeader>
          {detail && (
            <div className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-x-6 gap-y-1.5 text-sm text-navy-700">
                <div><span className="text-navy-400">Reference:</span> {detail.agency.reference_id || "—"}</div>
                <div><span className="text-navy-400">Status:</span> <StatusPill status={detail.agency.verification_status} /></div>
                <div><span className="text-navy-400">City:</span> {detail.agency.head_office?.city || "—"}</div>
                <div><span className="text-navy-400">PSARA:</span> {detail.agency.psara_number || "—"}</div>
                <div><span className="text-navy-400">GST:</span> {detail.agency.gst_number || "—"}</div>
                <div><span className="text-navy-400">Mobile:</span> {detail.agency.mobile || "—"}</div>
              </div>
              <div>
                <h4 className="font-heading font-semibold text-navy-900 mb-2 text-sm">Verification Documents</h4>
                {loadingDocs || detail.documents === null ? (
                  <div className="flex items-center gap-2 text-navy-500 text-sm py-4"><Loader2 size={15} className="animate-spin" /> Loading documents…</div>
                ) : detail.documents.length === 0 ? (
                  <p className="text-navy-500 text-sm py-2">No documents uploaded by this agency.</p>
                ) : (
                  <div className="border border-navy-200 rounded-lg divide-y divide-navy-100" data-testid="agency-documents-list">
                    {detail.documents.map((d) => (
                      <div key={d.id} className="flex items-center justify-between gap-3 p-3" data-testid={`agency-doc-${d.id}`}>
                        <div className="flex items-center gap-2 text-sm text-navy-800 min-w-0">
                          <FileText size={15} className="text-brand shrink-0" />
                          <span className="truncate">{d.doc_type}</span>
                          <span className="text-xs text-navy-400 truncate">{d.original_filename}</span>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <StatusPill status={d.status} />
                          {d.view_url
                            ? <a href={`${BACKEND}${d.view_url}`} target="_blank" rel="noreferrer"><Button size="sm" variant="outline" className="border-navy-300" data-testid={`doc-open-${d.id}`}><Eye size={14} className="mr-1" /> Open</Button></a>
                            : <span className="text-xs text-navy-400">No file</span>}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </DashboardShell>
  );
}
