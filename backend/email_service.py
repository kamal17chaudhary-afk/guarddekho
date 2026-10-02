"""Emergent-managed transactional email (Resend). Server-side templates only.

Used to notify the GuardDekho owner when a new contact enquiry arrives.
Recipients + bodies are built server-side; callers never supply markup or
recipient addresses (G4). Failures never propagate to the API caller.
"""
import os
import re
import ipaddress
import logging
import httpx
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlparse
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("guarddekho.email")

# Emergent managed email proxy. CONSTANT — never read from env (survives deploy).
EMAIL_BASE_URL = "https://integrations.emergentagent.com"
EMAIL_KEY = os.environ.get("EMERGENT_EMAIL_KEY")
EMAIL_FROM_NAME = os.environ.get("EMAIL_FROM_NAME", "GuardDekho.com")
EMAIL_REPLY_TO = os.environ.get("EMAIL_REPLY_TO")
ENQUIRY_ALERT_EMAIL = os.environ.get("ENQUIRY_ALERT_EMAIL")
AGENCY_ALERT_EMAIL = os.environ.get("AGENCY_ALERT_EMAIL")

_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)


def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)


def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)


class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []


def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan()
    scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks the recipient for credentials: {p!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened, numeric-host or credential-bearing URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} != real link host {real!r} (G3)")


async def _send_email(*, to: str, subject: str, html: str) -> str | None:
    _assert_safe_email(subject, html)
    payload = {"to": [to], "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    if EMAIL_REPLY_TO:
        payload["contact_email"] = EMAIL_REPLY_TO
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{EMAIL_BASE_URL}/api/v1/email/send",
            headers={"X-Email-Key": EMAIL_KEY},
            json=payload,
        )
    resp.raise_for_status()
    return resp.json().get("id")


async def send_enquiry_alert(enquiry: dict) -> None:
    """Notify the owner inbox of a new contact enquiry. Never raises."""
    if not EMAIL_KEY or not ENQUIRY_ALERT_EMAIL:
        logger.info("Enquiry alert email skipped: email not configured")
        return
    try:
        rows = [
            ("Name", enquiry.get("name")),
            ("Mobile", enquiry.get("mobile")),
            ("Email", enquiry.get("email")),
            ("City / Location", enquiry.get("city")),
            ("User Type", enquiry.get("user_type")),
            ("Requirement", enquiry.get("requirement")),
            ("Message", enquiry.get("message")),
        ]
        trs = "".join(
            f'<tr><td style="padding:6px 12px;color:#64748b;font-size:13px;vertical-align:top;'
            f'white-space:nowrap">{escape(label)}</td>'
            f'<td style="padding:6px 12px;color:#0f172a;font-size:14px">{escape(str(val))}</td></tr>'
            for label, val in rows if val
        )
        subject = f"New enquiry from {enquiry.get('name', 'a visitor')} — GuardDekho.com"
        html = (
            '<table role="presentation" width="100%" style="max-width:560px;font-family:Arial,sans-serif">'
            '<tr><td style="padding:20px 12px">'
            '<p style="font-size:16px;color:#0f172a;margin:0 0 4px">New contact enquiry received</p>'
            '<p style="font-size:13px;color:#64748b;margin:0 0 16px">A visitor submitted the enquiry form on GuardDekho.com.</p>'
            f'<table role="presentation" width="100%" style="border:1px solid #e2e8f0;border-radius:8px;border-collapse:separate">{trs}</table>'
            '<p style="font-size:12px;color:#94a3b8;margin:16px 0 0">Sent by GuardDekho.com. '
            'This is an internal notification — we never ask for passwords or payment details by email.</p>'
            '</td></tr></table>'
        )
        email_id = await _send_email(to=ENQUIRY_ALERT_EMAIL, subject=subject, html=html)
        logger.info(f"Enquiry alert email sent: {email_id}")
    except Exception as e:
        logger.warning(f"Enquiry alert email failed (non-blocking): {e}")



async def send_lead_forward_email(to_email: str, agency_name: str, lead: dict) -> None:
    """Notify an agency (server-side email) that a lead was forwarded to them. Never raises."""
    if not EMAIL_KEY or not to_email:
        logger.info("Lead forward email skipped: email not configured or no recipient")
        return
    try:
        rows = [
            ("Lead ID", lead.get("lead_no")),
            ("Requirement", lead.get("security_requirement")),
            ("Location", f"{lead.get('location', '')} {lead.get('pincode', '') or ''}".strip()),
            ("Guards Required", lead.get("num_guards")),
            ("Duty", f"{lead.get('shift_duration', '')}h x {lead.get('num_shifts', '')} shift(s)"),
            ("Start Date", lead.get("start_date")),
            ("Duration", f"{lead.get('contract_duration_months', '')} months" if lead.get("contract_duration_months") else ""),
        ]
        trs = "".join(
            f'<tr><td style="padding:6px 12px;color:#64748b;font-size:13px;vertical-align:top;'
            f'white-space:nowrap">{escape(str(label))}</td>'
            f'<td style="padding:6px 12px;color:#0f172a;font-size:14px">{escape(str(val))}</td></tr>'
            for label, val in rows if val
        )
        subject = "New security requirement forwarded to you — GuardDekho.com"
        html = (
            '<table role="presentation" width="100%" style="max-width:560px;font-family:Arial,sans-serif">'
            '<tr><td style="padding:20px 12px">'
            f'<p style="font-size:16px;color:#0f172a;margin:0 0 4px">Hi {escape(agency_name)}, you have a new lead</p>'
            '<p style="font-size:13px;color:#64748b;margin:0 0 16px">GuardDekho.com has forwarded a customer '
            'requirement to your agency. Sign in to your dashboard and open <strong>My Leads</strong> to review and respond.</p>'
            f'<table role="presentation" width="100%" style="border:1px solid #e2e8f0;border-radius:8px;border-collapse:separate">{trs}</table>'
            '<p style="font-size:12px;color:#94a3b8;margin:16px 0 0">Sent by GuardDekho.com. '
            'Customer contact is shared inside your dashboard as per the platform\'s sharing rules. '
            'We never ask for passwords or payment details by email.</p>'
            '</td></tr></table>'
        )
        email_id = await _send_email(to=to_email, subject=subject, html=html)
        logger.info(f"Lead forward email sent to {agency_name}: {email_id}")
    except Exception as e:
        logger.warning(f"Lead forward email failed (non-blocking): {e}")


async def send_agency_registration_admin_alert(agency: dict, owner_email: str) -> None:
    """Notify the ops inbox that a new agency has registered. Never raises."""
    recipient = AGENCY_ALERT_EMAIL or ENQUIRY_ALERT_EMAIL
    if not EMAIL_KEY or not recipient:
        logger.info("Agency registration admin alert skipped: email not configured")
        return
    try:
        ho = agency.get("head_office") or {}
        rows = [
            ("Agency", agency.get("name")),
            ("Reference ID", agency.get("reference_id")),
            ("Owner / Director", agency.get("owner_name")),
            ("Contact Person", agency.get("contact_person")),
            ("Owner Email", owner_email),
            ("Mobile", agency.get("mobile")),
            ("City / State", f"{ho.get('city', '')} {ho.get('state', '')}".strip()),
            ("Pincode", ho.get("pincode")),
            ("PSARA Licence", agency.get("psara_number")),
            ("GST Number", agency.get("gst_number")),
            ("Business Type", agency.get("business_type")),
            ("Services", ", ".join(agency.get("services", []) or [])),
        ]
        trs = "".join(
            f'<tr><td style="padding:6px 12px;color:#64748b;font-size:13px;vertical-align:top;'
            f'white-space:nowrap">{escape(str(label))}</td>'
            f'<td style="padding:6px 12px;color:#0f172a;font-size:14px">{escape(str(val))}</td></tr>'
            for label, val in rows if val
        )
        subject = f"New agency registered: {agency.get('name', 'Unknown')} — GuardDekho.com"
        html = (
            '<table role="presentation" width="100%" style="max-width:560px;font-family:Arial,sans-serif">'
            '<tr><td style="padding:20px 12px">'
            '<p style="font-size:16px;color:#0f172a;margin:0 0 4px">New security agency registered</p>'
            '<p style="font-size:13px;color:#64748b;margin:0 0 16px">A new agency has signed up on GuardDekho.com and '
            'is awaiting verification. Sign in to the Admin panel to review their details and documents.</p>'
            f'<table role="presentation" width="100%" style="border:1px solid #e2e8f0;border-radius:8px;border-collapse:separate">{trs}</table>'
            '<p style="font-size:12px;color:#94a3b8;margin:16px 0 0">Sent by GuardDekho.com. '
            'This is an internal notification — we never ask for passwords or payment details by email.</p>'
            '</td></tr></table>'
        )
        email_id = await _send_email(to=recipient, subject=subject, html=html)
        logger.info(f"Agency registration admin alert sent: {email_id}")
    except Exception as e:
        logger.warning(f"Agency registration admin alert failed (non-blocking): {e}")


async def send_agency_registration_confirmation(owner_email: str, agency: dict, reference_id: str) -> None:
    """Confirm to the agency owner that their registration was received. Never raises."""
    if not EMAIL_KEY or not owner_email:
        logger.info("Agency registration confirmation skipped: email not configured or no recipient")
        return
    try:
        agency_name = agency.get("name", "your agency")
        subject = "Your GuardDekho.com agency registration was received"
        html = (
            '<table role="presentation" width="100%" style="max-width:560px;font-family:Arial,sans-serif">'
            '<tr><td style="padding:20px 12px">'
            f'<p style="font-size:16px;color:#0f172a;margin:0 0 4px">Thank you for registering {escape(agency_name)}</p>'
            '<p style="font-size:13px;color:#475569;margin:0 0 16px;line-height:1.6">Your agency registration has been '
            'received by GuardDekho.com. Our team will review your details and verification documents. You will be '
            'notified once your agency is verified. Until then your status stays <strong>Pending Verification</strong>.</p>'
            '<table role="presentation" width="100%" style="border:1px solid #e2e8f0;border-radius:8px;border-collapse:separate">'
            f'<tr><td style="padding:6px 12px;color:#64748b;font-size:13px">Reference ID</td>'
            f'<td style="padding:6px 12px;color:#0f172a;font-size:14px;font-weight:bold">{escape(str(reference_id))}</td></tr>'
            f'<tr><td style="padding:6px 12px;color:#64748b;font-size:13px">Status</td>'
            f'<td style="padding:6px 12px;color:#b45309;font-size:14px">Pending Verification</td></tr>'
            '</table>'
            '<p style="font-size:13px;color:#475569;margin:16px 0 0;line-height:1.6">You can sign in to your '
            'Agency Dashboard anytime to add documents, manage your profile and respond to leads.</p>'
            '<p style="font-size:12px;color:#94a3b8;margin:16px 0 0">Sent by GuardDekho.com, operated by Vent Cure '
            'Hospitality LLP. We never ask for passwords or payment details by email.</p>'
            '</td></tr></table>'
        )
        email_id = await _send_email(to=owner_email, subject=subject, html=html)
        logger.info(f"Agency registration confirmation sent to {owner_email}: {email_id}")
    except Exception as e:
        logger.warning(f"Agency registration confirmation failed (non-blocking): {e}")
