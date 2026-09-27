import { useParams } from "react-router-dom";
import { Link, useNavigate } from "react-router-dom";
import { useState } from "react";
import { toast } from "sonner";
import { FileText, GitCompare, Handshake, TrendingUp, ShieldCheck, Building2, Users, Cctv, Mail, Phone, MapPin, Wallet, GraduationCap, BadgeCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { googleLogin } from "@/components/common";

function Hero({ eyebrow, title, sub }) {
  return (
    <section className="bg-navy-900 text-white">
      <div className="max-w-7xl mx-auto px-6 py-16">
        <span className="brand-label text-brand">{eyebrow}</span>
        <h1 className="mt-3 font-heading text-4xl sm:text-5xl font-extrabold tracking-tighter max-w-3xl">{title}</h1>
        {sub && <p className="mt-4 text-navy-300 max-w-2xl text-lg">{sub}</p>}
      </div>
    </section>
  );
}

export function HowItWorks() {
  const steps = [
    [FileText, "Post your requirement", "Share location, number of guards, shifts, contract duration and budget. It takes under 2 minutes."],
    [GitCompare, "Compare verified quotations", "Multiple PSARA & GST verified agencies respond. Compare price, rating, compliance and SLA side-by-side."],
    [Handshake, "Hire & sign digitally", "Accept the best quote and generate a digital contract with clear replacement and payment terms."],
    [TrendingUp, "Manage from one dashboard", "Track attendance, request replacements, report incidents, pay invoices and rate performance."],
  ];
  return (
    <div>
      <Hero eyebrow="How It Works" title="Find. Compare. Hire. Manage." sub="A transparent marketplace built specifically for private security services in India." />
      <section className="max-w-5xl mx-auto px-6 py-16 space-y-10">
        {steps.map(([Icon, t, d], i) => (
          <div key={t} className="flex gap-6 items-start">
            <div className="shrink-0 w-14 h-14 rounded-2xl bg-brand text-white flex items-center justify-center font-heading text-xl font-bold">{i + 1}</div>
            <div className="flex-1 border-b border-navy-200 pb-10">
              <div className="flex items-center gap-2"><Icon size={20} className="text-brand" /><h3 className="font-heading text-xl font-bold text-navy-900">{t}</h3></div>
              <p className="mt-2 text-navy-600 leading-relaxed">{d}</p>
            </div>
          </div>
        ))}
        <div className="text-center pt-4">
          <Link to="/post-requirement"><Button className="bg-navy-900 hover:bg-navy-800 h-12 px-8">Post a Requirement</Button></Link>
        </div>
      </section>
    </div>
  );
}

export function ForAgencies() {
  const benefits = [
    [Users, "Qualified leads", "Receive security requirements from real customers in your service areas."],
    [TrendingUp, "Grow revenue", "Win contracts, manage guards and get paid faster with digital invoicing."],
    [ShieldCheck, "Build trust", "Get verified once and display PSARA, GST and rating badges to win more business."],
    [Cctv, "Sell technology", "Offer CCTV, access control and biometric services through the marketplace."],
  ];
  return (
    <div>
      <Hero eyebrow="For Agencies" title="Win more security contracts on GuardDekho" sub="Join India's verified security marketplace. Get leads, submit quotations and manage your entire operation." />
      <section className="max-w-7xl mx-auto px-6 py-16">
        <div className="grid md:grid-cols-2 gap-5">
          {benefits.map(([Icon, t, d]) => (
            <div key={t} className="card-lift bg-white border border-navy-200 rounded-xl p-6 flex gap-4">
              <div className="w-11 h-11 rounded-lg bg-navy-900 text-white flex items-center justify-center shrink-0"><Icon size={20} /></div>
              <div><h3 className="font-heading font-semibold text-lg text-navy-900">{t}</h3><p className="mt-1 text-navy-600 text-sm">{d}</p></div>
            </div>
          ))}
        </div>

        <div className="mt-16">
          <span className="brand-label text-brand">Total Solution</span>
          <h2 className="mt-2 font-heading text-2xl sm:text-3xl font-bold text-navy-900 tracking-tight">Everything to start, certify & scale your agency</h2>
          <p className="mt-2 text-navy-600 max-w-2xl">From incorporation to execution — GuardDekho is the complete platform for security agencies.</p>
          <div className="mt-8 grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {[[Building2, "Incorporation to Execution", "End-to-end support to set up, register and run your security agency."],
              [Wallet, "Finance Solutions for All Employees", "Payroll, salary advances and financial products for your entire workforce."],
              [BadgeCheck, "PSARA Certification", "Get PSARA licensed with expert compliance and documentation assistance."],
              [GraduationCap, "Guard Training Certification", "Certified guard training courses to upskill and qualify your staff."]].map(([Icon, t, d]) => (
              <div key={t} className="card-lift bg-navy-50 border border-navy-200 rounded-xl p-6" data-testid={`fa-solution-${t.replace(/\s/g, "-").toLowerCase()}`}>
                <div className="w-11 h-11 rounded-lg bg-brand text-white flex items-center justify-center"><Icon size={20} /></div>
                <h3 className="mt-4 font-heading font-semibold text-navy-900">{t}</h3>
                <p className="mt-2 text-sm text-navy-600 leading-relaxed">{d}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-12 rounded-2xl bg-brand p-10 text-center">
          <h2 className="font-heading text-3xl font-bold text-white">Register your agency today</h2>
          <p className="mt-2 text-white/90">Sign in with Google, create your company profile and start receiving leads.</p>
          <Button className="mt-6 bg-white text-brand hover:bg-navy-900 hover:text-white h-12 px-8 font-semibold" onClick={googleLogin} data-testid="agency-register-cta">Register as Agency</Button>
        </div>
      </section>
    </div>
  );
}

export function ForBusinesses() {
  const types = ["Housing Societies", "Hotels", "Hospitals", "Factories", "Warehouses", "Offices", "Schools", "Retail Stores", "Construction", "Events", "Individuals"];
  return (
    <div>
      <Hero eyebrow="For Businesses" title="Secure your premises with verified agencies" sub="From housing societies to factories — hire trained, verified security professionals and manage everything digitally." />
      <section className="max-w-7xl mx-auto px-6 py-16">
        <div className="flex flex-wrap gap-3">
          {types.map((t) => <span key={t} className="px-4 py-2 rounded-full bg-white border border-navy-200 text-navy-700 font-medium">{t}</span>)}
        </div>
        <div className="mt-12 grid md:grid-cols-3 gap-6">
          {[[Building2, "Transparent pricing", "Compare quotations from multiple agencies with no hidden costs."],
            [ShieldCheck, "Only verified agencies", "Every legally verified agency is checked by our team before the badge is shown."],
            [TrendingUp, "Full visibility", "Attendance reports, incident logs, invoices and performance in one place."]].map(([Icon, t, d]) => (
            <div key={t} className="bg-navy-50 border border-navy-200 rounded-xl p-6">
              <Icon size={22} className="text-brand" /><h3 className="mt-3 font-heading font-semibold text-lg text-navy-900">{t}</h3><p className="mt-1 text-navy-600 text-sm">{d}</p>
            </div>
          ))}
        </div>
        <div className="text-center mt-12"><Link to="/post-requirement"><Button className="bg-navy-900 hover:bg-navy-800 h-12 px-8">Request Quotations</Button></Link></div>
      </section>
    </div>
  );
}

export function About() {
  return (
    <div>
      <Hero eyebrow="About GuardDekho" title="India's verified security services marketplace" sub="We connect customers with verified security agencies, guards and technology providers — positioning security as a technology-driven, managed service." />
      <section className="max-w-4xl mx-auto px-6 py-16 space-y-6 text-navy-700 leading-relaxed">
        <p>GuardDekho is a technology marketplace and security-management platform, not a manpower supplier. We bring transparency, compliance and accountability to a fragmented industry.</p>
        <p>Customers post requirements, compare verified quotations, sign digital contracts and manage attendance, replacements, incidents and payments from a single dashboard. Agencies get qualified leads, management tools and faster payouts.</p>
        <p>Verification status is controlled by our platform team — an agency is never marked legally verified merely because documents were uploaded.</p>
      </section>
    </div>
  );
}

export function Contact() {
  const [form, setForm] = useState({ name: "", email: "", message: "" });
  return (
    <div>
      <Hero eyebrow="Contact" title="Get in touch with our team" />
      <section className="max-w-5xl mx-auto px-6 py-16 grid md:grid-cols-2 gap-10">
        <div className="space-y-5">
          <div>
            <p className="font-heading font-semibold text-navy-900">Vent Cure Hospitality LLP</p>
            <p className="text-sm text-navy-500">Operating GuardDekho — India's Verified Security Marketplace</p>
          </div>
          <div className="flex items-start gap-3 text-navy-700"><MapPin className="text-brand mt-0.5 shrink-0" size={20} /> 215/Loha Bhavan, Near Old High Court, Income Tax, Navrangpura, Ashram Road, Ahmedabad - 380013</div>
          <div className="flex items-center gap-3 text-navy-700"><Mail className="text-brand" size={20} /> support@guarddekho.com</div>
          <div className="flex items-center gap-3 text-navy-700"><Phone className="text-brand" size={20} /> 1800-000-GUARD</div>
          <div className="text-sm text-navy-500 border-t border-navy-200 pt-4"><span className="font-semibold text-navy-700">GSTIN:</span> <span className="font-mono">24ABAFV4369A2ZE</span></div>
        </div>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); toast.success("Message sent! Our team will reach out shortly."); setForm({ name: "", email: "", message: "" }); }}>
          <Input placeholder="Your name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required data-testid="contact-name" />
          <Input placeholder="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required data-testid="contact-email" />
          <Textarea placeholder="How can we help?" rows={5} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} required data-testid="contact-message" />
          <Button type="submit" className="bg-navy-900 hover:bg-navy-800 w-full h-11" data-testid="contact-submit">Send message</Button>
        </form>
      </section>
    </div>
  );
}

export function FAQ() {
  const faqs = [
    ["What is GuardDekho?", "GuardDekho is India's verified security services marketplace connecting customers with security agencies, guards and technology providers."],
    ["How are agencies verified?", "Agencies submit compliance documents (PSARA, GST, registration, KYC). Our platform team reviews them before granting the Verified badge. Uploading documents alone does not make an agency verified."],
    ["Is it free for customers?", "Yes. Posting requirements and comparing quotations is free for customers. Agencies pay via subscriptions, commissions and lead fees."],
    ["How do payments work?", "Invoices are raised against contracts and paid online. GuardDekho deducts a platform commission and pays out the balance to the agency."],
    ["What if a guard is absent?", "Use Emergency Replacement to request a replacement guard. Eligible agencies respond with an ETA."],
    ["Which cities are covered?", "We operate across major Indian cities including Ahmedabad, Mumbai, Delhi, Bangalore, Pune, Surat, Hyderabad and more."],
  ];
  return (
    <div>
      <Hero eyebrow="FAQ" title="Frequently asked questions" />
      <section className="max-w-3xl mx-auto px-6 py-16">
        <Accordion type="single" collapsible className="space-y-3">
          {faqs.map(([q, a], i) => (
            <AccordionItem key={q} value={`i${i}`} className="bg-white border border-navy-200 rounded-xl px-5" data-testid={`faq-${i}`}>
              <AccordionTrigger className="font-heading font-semibold text-navy-900 hover:no-underline">{q}</AccordionTrigger>
              <AccordionContent className="text-navy-600">{a}</AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </section>
    </div>
  );
}

const LEGAL = {
  terms: ["Terms & Conditions", "GuardDekho operates as a technology marketplace that facilitates connections and contracts between customers and independent security service providers. GuardDekho is not the employer of any security guard and does not directly provide security services. Regulatory responsibility, including compliance with the PSARA Act and applicable labour laws, remains with the relevant service provider and customer as applicable. By using the platform you agree to use it lawfully and provide accurate information."],
  privacy: ["Privacy Policy", "We collect only the information necessary to operate the marketplace. Sensitive KYC and compliance documents are stored securely and are not publicly accessible. We do not expose personal phone numbers until the platform's business rules allow it. You may request access to or deletion of your data subject to legal retention requirements."],
  disclaimer: ["Marketplace Disclaimer", "Listings, ratings and quotations are provided by third-party agencies. While GuardDekho verifies compliance documents before granting a Verified badge, customers are responsible for their own due diligence before entering into a contract. Numerical claims shown on the platform reflect actual platform data."],
  verification: ["Agency Verification Policy", "Verification status is controlled exclusively by the GuardDekho platform administration. An agency is never marked legally verified merely because documents have been uploaded. Documents may include PSARA licence, GST certificate, company registration, KYC, insurance and other applicable regulatory records. Verification may be set to Pending, Under Review, Verified, Rejected or Expired, with expiry alerts."],
  refund: ["Refund Policy", "Refunds for platform fees and prepaid services are handled case-by-case in line with the specific service terms. Contract-level payments between customers and agencies are governed by the executed contract's payment and cancellation terms."],
  cancellation: ["Cancellation Policy", "Contracts may be cancelled subject to the notice period specified in the digital contract (typically 30 days). Cancellation of subscriptions takes effect at the end of the current billing cycle."],
  data: ["Data Protection Policy", "We implement role-based access control, encrypted storage of sensitive data, audit logging and secure document handling. Backups are maintained to protect against data loss. Access to KYC documents is restricted to authorized platform administrators."],
};

export function Legal() {
  const { doc } = useParams();
  const [title, body] = LEGAL[doc] || ["Legal", "Document not found."];
  return (
    <div>
      <Hero eyebrow="Legal" title={title} />
      <section className="max-w-3xl mx-auto px-6 py-16 text-navy-700 leading-relaxed">
        <p>{body}</p>
        <div className="mt-10 flex flex-wrap gap-3">
          {Object.entries(LEGAL).map(([k, v]) => (
            <Link key={k} to={`/legal/${k}`} className={`text-sm px-3 py-1.5 rounded-full border ${k === doc ? "bg-navy-900 text-white border-navy-900" : "border-navy-200 text-navy-600 hover:border-brand"}`}>{v[0]}</Link>
          ))}
        </div>
      </section>
    </div>
  );
}
