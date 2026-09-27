import { useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Building2, Upload, X, Loader2, ArrowLeft, CheckCircle2 } from "lucide-react";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const ALL_SERVICES = ["Unarmed Security Guard", "Armed Security Guard", "Male Security Guard", "Female Security Guard", "Security Supervisor", "Bouncer", "Event Security", "Personal Security", "Factory Security", "Warehouse Security", "Industrial Security", "Office Security", "Retail Security", "Hotel Security", "Hospital Security", "School Security", "Society Security", "CCTV Installation"];
const BIZ_TYPES = ["Proprietorship", "Partnership", "LLP", "Private Limited", "Public Limited"];

function Chips({ options, value, onChange }) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => {
        const on = value.includes(o);
        return (
          <button type="button" key={o} onClick={() => onChange(on ? value.filter((x) => x !== o) : [...value, o])}
            className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${on ? "bg-brand text-white border-brand" : "border-navy-300 text-navy-700 hover:border-brand"}`}
            data-testid={`svc-${o.replace(/\s/g, "-").toLowerCase()}`}>{o}</button>
        );
      })}
    </div>
  );
}

export default function AgencyRegister() {
  const navigate = useNavigate();
  const { checkAuth } = useAuth();
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const logoRef = useRef();
  const [f, setF] = useState({
    name: "", owner_name: "", contact_person: "", mobile: "", email: "", established_year: 2015,
    business_type: "", registration_number: "", pan: "", gst_number: "", psara_number: "", license_validity: "",
    years_experience: 0, description: "", logo: "",
    address: "", state: "", city: "", district: "", pincode: "",
    service_states: [], service_cities: [], service_districts: [], service_locations: [], service_pincodes: [],
    services: [],
    male_guards: 0, female_guards: 0, supervisors: 0, bouncers: 0, armed_personnel: 0, available_guards: 0,
    price_per_guard_month: 15000,
  });
  const set = (k, v) => setF((s) => ({ ...s, [k]: v }));
  const csv = (k) => (Array.isArray(f[k]) ? f[k].join(", ") : f[k]);
  const setCsv = (k, v) => set(k, v.split(",").map((s) => s.trim()).filter(Boolean));

  const uploadLogo = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData(); fd.append("file", file);
      const { data } = await api.post("/uploads", fd, { headers: { "Content-Type": "multipart/form-data" } });
      set("logo", data.url); toast.success("Logo uploaded");
    } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
    finally { setUploading(false); }
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!f.name.trim()) return toast.error("Agency name is required");
    if (f.services.length === 0) return toast.error("Select at least one service");
    setBusy(true);
    try {
      const payload = {
        ...f,
        head_office: { address: f.address, state: f.state, city: f.city, district: f.district, pincode: f.pincode },
        established_year: Number(f.established_year) || 2015,
        years_experience: Number(f.years_experience) || 0,
        price_per_guard_month: Number(f.price_per_guard_month) || 15000,
        male_guards: Number(f.male_guards) || 0, female_guards: Number(f.female_guards) || 0,
        supervisors: Number(f.supervisors) || 0, bouncers: Number(f.bouncers) || 0,
        armed_personnel: Number(f.armed_personnel) || 0, available_guards: Number(f.available_guards) || 0,
      };
      await api.post("/agencies", payload);
      await checkAuth?.();
      toast.success("Agency registered! Pending admin verification.");
      navigate("/agency");
    } catch (err) { toast.error(err.response?.data?.detail || "Registration failed"); }
    finally { setBusy(false); }
  };

  const Section = ({ title, children }) => (
    <div className="bg-white border border-navy-200 rounded-xl p-6">
      <h3 className="font-heading font-semibold text-navy-900 mb-4">{title}</h3>
      {children}
    </div>
  );
  const F = ({ label, k, type = "text", ph, col }) => (
    <div className={col}>
      <Label className="text-xs font-semibold text-navy-600">{label}</Label>
      <Input type={type} className="mt-1" placeholder={ph} value={f[k]} onChange={(e) => set(k, e.target.value)} data-testid={`ar-${k}`} />
    </div>
  );

  return (
    <div className="min-h-screen bg-navy-50">
      <div className="bg-navy-900 text-white">
        <div className="max-w-4xl mx-auto px-6 py-10">
          <button onClick={() => navigate(-1)} className="inline-flex items-center gap-1 text-sm text-navy-300 hover:text-white mb-4"><ArrowLeft size={16} /> Back</button>
          <span className="brand-label text-brand flex items-center gap-2"><Building2 size={16} /> Join GuardDekho</span>
          <h1 className="mt-2 font-heading text-3xl font-extrabold tracking-tight">Register your Security Agency</h1>
          <p className="mt-2 text-navy-300">List your agency to receive verified customer leads. Your profile is reviewed before the Verified badge is granted.</p>
        </div>
      </div>

      <form onSubmit={submit} className="max-w-4xl mx-auto px-6 py-8 space-y-5" data-testid="agency-register-form">
        <Section title="Basic Details">
          <div className="grid sm:grid-cols-2 gap-4">
            <F label="Agency / Company Name *" k="name" ph="e.g. Sentinel Shield Security" />
            <F label="Owner / Director Name" k="owner_name" />
            <F label="Contact Person" k="contact_person" />
            <F label="Mobile Number" k="mobile" />
            <F label="Email Address" k="email" type="email" />
            <F label="Year Established" k="established_year" type="number" />
          </div>
          <div className="mt-4 flex items-center gap-4">
            <div className="w-20 h-20 rounded-xl border border-navy-200 bg-navy-50 flex items-center justify-center overflow-hidden shrink-0">
              {f.logo ? <img src={`${process.env.REACT_APP_BACKEND_URL}${f.logo}`} alt="logo" className="w-full h-full object-contain" /> : <Building2 className="text-navy-300" />}
            </div>
            <div>
              <Label className="text-xs font-semibold text-navy-600">Company Logo</Label>
              <input ref={logoRef} type="file" accept="image/*" hidden onChange={uploadLogo} data-testid="ar-logo-input" />
              <div className="flex gap-2 mt-1">
                <Button type="button" variant="outline" className="border-navy-300" disabled={uploading} onClick={() => logoRef.current?.click()} data-testid="ar-logo-btn">
                  {uploading ? <Loader2 size={15} className="animate-spin mr-1" /> : <Upload size={15} className="mr-1" />} Upload logo
                </Button>
                {f.logo && <Button type="button" variant="ghost" className="text-red-500" onClick={() => set("logo", "")}><X size={15} /></Button>}
              </div>
            </div>
          </div>
          <div className="mt-4"><Label className="text-xs font-semibold text-navy-600">Company Description</Label>
            <Textarea rows={3} className="mt-1" value={f.description} onChange={(e) => set("description", e.target.value)} data-testid="ar-description" /></div>
        </Section>

        <Section title="Business & Licence Details">
          <div className="grid sm:grid-cols-2 gap-4">
            <div><Label className="text-xs font-semibold text-navy-600">Business Type</Label>
              <Select value={f.business_type} onValueChange={(v) => set("business_type", v)}>
                <SelectTrigger className="mt-1" data-testid="ar-business_type"><SelectValue placeholder="Select" /></SelectTrigger>
                <SelectContent>{BIZ_TYPES.map((b) => <SelectItem key={b} value={b}>{b}</SelectItem>)}</SelectContent>
              </Select></div>
            <F label="Company Registration Number" k="registration_number" />
            <F label="PAN Number" k="pan" />
            <F label="GST Number" k="gst_number" />
            <F label="PSARA Licence Number" k="psara_number" />
            <F label="Licence Validity" k="license_validity" type="date" />
            <F label="Years of Experience" k="years_experience" type="number" />
            <F label="Price / guard / month (₹)" k="price_per_guard_month" type="number" />
          </div>
        </Section>

        <Section title="Registered Office Address">
          <div className="grid sm:grid-cols-2 gap-4">
            <F label="Office Address" k="address" col="sm:col-span-2" />
            <F label="State" k="state" />
            <F label="City" k="city" />
            <F label="District" k="district" />
            <F label="Pincode" k="pincode" />
          </div>
        </Section>

        <Section title="Service Areas (where you operate)">
          <div className="grid sm:grid-cols-2 gap-4">
            <div><Label className="text-xs font-semibold text-navy-600">Cities served (comma separated)</Label>
              <Input className="mt-1" placeholder="Ahmedabad, Surat" value={csv("service_locations")} onChange={(e) => setCsv("service_locations", e.target.value)} data-testid="ar-service_locations" /></div>
            <div><Label className="text-xs font-semibold text-navy-600">States (comma separated)</Label>
              <Input className="mt-1" placeholder="Gujarat" value={csv("service_states")} onChange={(e) => setCsv("service_states", e.target.value)} data-testid="ar-service_states" /></div>
            <div><Label className="text-xs font-semibold text-navy-600">Districts (comma separated)</Label>
              <Input className="mt-1" value={csv("service_districts")} onChange={(e) => setCsv("service_districts", e.target.value)} data-testid="ar-service_districts" /></div>
            <div><Label className="text-xs font-semibold text-navy-600">Pincodes served (comma separated)</Label>
              <Input className="mt-1" placeholder="380001, 395001" value={csv("service_pincodes")} onChange={(e) => setCsv("service_pincodes", e.target.value)} data-testid="ar-service_pincodes" /></div>
          </div>
        </Section>

        <Section title="Services Offered *">
          <Chips options={ALL_SERVICES} value={f.services} onChange={(v) => set("services", v)} />
        </Section>

        <Section title="Manpower">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
            <F label="Male Guards" k="male_guards" type="number" />
            <F label="Female Guards" k="female_guards" type="number" />
            <F label="Supervisors" k="supervisors" type="number" />
            <F label="Bouncers" k="bouncers" type="number" />
            <F label="Armed Personnel" k="armed_personnel" type="number" />
            <F label="Available Guards" k="available_guards" type="number" />
          </div>
        </Section>

        <div className="flex items-center gap-3">
          <Button type="submit" className="bg-brand hover:bg-brand-600 h-12 px-8 font-semibold" disabled={busy} data-testid="ar-submit">
            {busy ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <CheckCircle2 className="w-4 h-4 mr-2" />} Register Agency
          </Button>
          <p className="text-sm text-navy-500">You can upload verification documents from your dashboard after registering.</p>
        </div>
      </form>
    </div>
  );
}
