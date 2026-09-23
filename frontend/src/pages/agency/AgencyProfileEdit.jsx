import { useState, useEffect } from "react";
import { toast } from "sonner";
import { Upload, FileCheck, Crown } from "lucide-react";
import api from "@/lib/api";
import DashboardShell from "@/components/layout/DashboardShell";
import { agencyMenu } from "@/config/menus";
import { PageHeader } from "@/components/KpiCard";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { StatusPill, VerifiedBadge, LoadingScreen, inr } from "@/components/common";

const DOC_TYPES = ["PSARA Licence", "GST Certificate", "PAN", "Company Registration", "Address Proof", "Owner/Director KYC", "Insurance", "Labour Registration", "Training Records"];
const PLANS = [["FREE", 0], ["PRO", 2999], ["PREMIUM", 7999]];

export default function AgencyProfileEdit() {
  const [a, setA] = useState(null);
  const [docs, setDocs] = useState([]);
  const [newDoc, setNewDoc] = useState({ doc_type: "", expiry_date: "" });

  const load = async () => {
    const { data } = await api.get("/agencies/mine/profile"); setA(data);
    api.get("/agencies/documents/mine").then((r) => setDocs(r.data)).catch(() => {});
  };
  useEffect(() => { load().catch(() => {}); }, []);
  if (!a) return <DashboardShell menu={agencyMenu} title="Agency Profile"><LoadingScreen /></DashboardShell>;

  const save = async () => {
    try {
      await api.put("/agencies/mine/profile", {
        ...a, service_locations: Array.isArray(a.service_locations) ? a.service_locations : String(a.service_locations).split(",").map((s) => s.trim()),
      });
      toast.success("Profile updated");
    } catch (e) { toast.error("Failed"); }
  };

  const upload = async () => {
    if (!newDoc.doc_type) return toast.error("Select document type");
    try {
      await api.post("/agencies/documents", { ...newDoc, file_url: "https://example.com/uploaded-doc.pdf" });
      toast.success("Document submitted for verification (status: PENDING)");
      setNewDoc({ doc_type: "", expiry_date: "" }); load();
    } catch (e) { toast.error("Failed"); }
  };

  const setPlan = async (plan) => {
    try { await api.post("/subscription/set", { plan }); toast.success(`Subscription set to ${plan}`); load(); } catch (e) { toast.error("Failed"); }
  };

  return (
    <DashboardShell menu={agencyMenu} title="Agency Profile">
      <div className="flex items-center gap-3 mb-6"><VerifiedBadge verified={a.verified} /><StatusPill status={a.verification_status} /><span className="text-sm text-navy-500">Plan: <b>{a.subscription_plan}</b></span></div>
      <Tabs defaultValue="profile">
        <TabsList className="mb-5"><TabsTrigger value="profile" data-testid="tab-profile">Company Profile</TabsTrigger><TabsTrigger value="docs" data-testid="tab-docs">Documents</TabsTrigger><TabsTrigger value="plan" data-testid="tab-plan">Subscription</TabsTrigger></TabsList>

        <TabsContent value="profile">
          <div className="bg-white border border-navy-200 rounded-xl p-6 space-y-4 max-w-3xl">
            <div className="grid sm:grid-cols-2 gap-4">
              <div><Label className="text-xs">Agency Name</Label><Input value={a.name} onChange={(e) => setA({ ...a, name: e.target.value })} data-testid="p-name" /></div>
              <div><Label className="text-xs">Price/guard/month (₹)</Label><Input type="number" value={a.price_per_guard_month} onChange={(e) => setA({ ...a, price_per_guard_month: Number(e.target.value) })} data-testid="p-price" /></div>
              <div><Label className="text-xs">PSARA Number</Label><Input value={a.psara_number || ""} onChange={(e) => setA({ ...a, psara_number: e.target.value })} data-testid="p-psara" /></div>
              <div><Label className="text-xs">GST Number</Label><Input value={a.gst_number || ""} onChange={(e) => setA({ ...a, gst_number: e.target.value })} data-testid="p-gst" /></div>
              <div><Label className="text-xs">Years Experience</Label><Input type="number" value={a.years_experience} onChange={(e) => setA({ ...a, years_experience: Number(e.target.value) })} data-testid="p-exp" /></div>
              <div><Label className="text-xs">Replacement SLA (hours)</Label><Input type="number" value={a.replacement_sla_hours} onChange={(e) => setA({ ...a, replacement_sla_hours: Number(e.target.value) })} data-testid="p-sla" /></div>
              <div className="sm:col-span-2"><Label className="text-xs">Service Locations (comma separated)</Label><Input value={Array.isArray(a.service_locations) ? a.service_locations.join(", ") : a.service_locations} onChange={(e) => setA({ ...a, service_locations: e.target.value.split(",").map((s) => s.trim()) })} data-testid="p-locations" /></div>
            </div>
            <div><Label className="text-xs">Description</Label><Textarea rows={3} value={a.description || ""} onChange={(e) => setA({ ...a, description: e.target.value })} data-testid="p-desc" /></div>
            <Button className="bg-brand hover:bg-brand-600" onClick={save} data-testid="save-profile-btn">Save Changes</Button>
          </div>
        </TabsContent>

        <TabsContent value="docs">
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 text-sm text-amber-800 mb-4">
            Uploading a document does not make your agency verified. Our platform team reviews each document before granting the Verified badge.
          </div>
          <div className="bg-white border border-navy-200 rounded-xl p-6 max-w-3xl">
            <div className="flex flex-wrap items-end gap-3 mb-5">
              <div className="flex-1 min-w-[180px]"><Label className="text-xs">Document Type</Label>
                <Select value={newDoc.doc_type} onValueChange={(v) => setNewDoc({ ...newDoc, doc_type: v })}><SelectTrigger data-testid="doc-type"><SelectValue placeholder="Select" /></SelectTrigger><SelectContent>{DOC_TYPES.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent></Select>
              </div>
              <div><Label className="text-xs">Expiry Date</Label><Input type="date" value={newDoc.expiry_date} onChange={(e) => setNewDoc({ ...newDoc, expiry_date: e.target.value })} data-testid="doc-expiry" /></div>
              <Button className="bg-navy-900 hover:bg-navy-800" onClick={upload} data-testid="upload-doc-btn"><Upload size={16} className="mr-1" /> Submit</Button>
            </div>
            {docs.length === 0 ? <p className="text-navy-500 text-sm">No documents submitted yet.</p> : (
              <table className="w-full text-sm">
                <thead className="bg-navy-50 text-navy-500 text-xs uppercase"><tr><th className="text-left p-3">Document</th><th className="p-3">Expiry</th><th className="p-3">Status</th></tr></thead>
                <tbody>{docs.map((d) => (<tr key={d.id} className="border-t border-navy-100"><td className="p-3 flex items-center gap-2 text-navy-800"><FileCheck size={16} className="text-brand" /> {d.doc_type}</td><td className="p-3 text-center text-navy-600">{d.expiry_date || "—"}</td><td className="p-3 text-center"><StatusPill status={d.status} /></td></tr>))}</tbody>
              </table>
            )}
          </div>
        </TabsContent>

        <TabsContent value="plan">
          <div className="grid md:grid-cols-3 gap-5 max-w-4xl">
            {PLANS.map(([name, price]) => (
              <div key={name} className={`rounded-xl border p-6 ${a.subscription_plan === name ? "border-brand ring-2 ring-brand" : "border-navy-200"} bg-white`}>
                <div className="flex items-center gap-2">{name === "PREMIUM" && <Crown size={18} className="text-amber-500" />}<h3 className="font-heading font-bold text-lg text-navy-900">{name}</h3></div>
                <div className="mt-2 font-heading text-2xl font-extrabold">{price === 0 ? "₹0" : inr(price)}<span className="text-sm text-navy-500 font-normal">/mo</span></div>
                <Button className={`mt-4 w-full ${a.subscription_plan === name ? "bg-navy-200 text-navy-500" : "bg-brand hover:bg-brand-600"}`} disabled={a.subscription_plan === name} onClick={() => setPlan(name)} data-testid={`set-plan-${name}`}>
                  {a.subscription_plan === name ? "Current Plan" : "Choose"}
                </Button>
              </div>
            ))}
          </div>
        </TabsContent>
      </Tabs>
    </DashboardShell>
  );
}
