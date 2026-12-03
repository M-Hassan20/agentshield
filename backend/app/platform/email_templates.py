from __future__ import annotations

import html
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

EmailKind = Literal[
    "email_verify",
    "admin_invite",
    "password_reset",
    "password_changed",
    "account_lockout",
]

EMAIL_LOGO_CID = "agentshield_logo"


@dataclass(frozen=True, slots=True)
class RenderedEmail:
    kind: EmailKind
    subject: str
    text_body: str
    html_body: str
    action_url: str


@lru_cache(maxsize=1)
def get_email_logo_png_bytes() -> bytes:
    asset_path = Path(__file__).resolve().parent / "assets" / "email_logo_dark.png"
    return asset_path.read_bytes()


def _wrap_email_shell(
    *,
    title: str,
    lead_html: str,
    cta_label: str,
    cta_url: str,
    callout_html: str,
    callout_tone: Literal["neutral", "danger"] = "neutral",
) -> str:
    safe_title = html.escape(title)
    safe_cta_label = html.escape(cta_label)
    safe_cta_url = html.escape(cta_url, quote=True)

    if callout_tone == "danger":
        callout_bg = "#FEF2F2"
        callout_border = "#FECDD3"
        callout_text = "#881337"
    else:
        callout_bg = "#F8FAFC"
        callout_border = "#E2E8F0"
        callout_text = "#475569"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title}</title>
</head>
<body style="margin:0;padding:0;background-color:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Roboto,Helvetica,Arial,sans-serif;color:#0F172A;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F1F5F9;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;background-color:#FFFFFF;border:1px solid #E2E8F0;border-radius:16px;overflow:hidden;">
          <tr>
            <td style="background-color:#0B1324;padding:24px 32px;">
              <img src="cid:{EMAIL_LOGO_CID}" width="144" height="32" alt="AgentShield" style="display:block;border:0;outline:none;text-decoration:none;height:32px;width:auto;" />
            </td>
          </tr>
          <tr>
            <td style="padding:32px;">
              <h1 style="margin:0 0 12px 0;font-size:20px;line-height:28px;font-weight:700;color:#0F172A;">
                {safe_title}
              </h1>
              <div style="margin:0 0 24px 0;font-size:14px;line-height:22px;color:#475569;">
                {lead_html}
              </div>
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:0 0 24px 0;">
                <tr>
                  <td align="center" bgcolor="#0D9488" style="border-radius:8px;background-color:#0D9488;">
                    <a href="{safe_cta_url}" target="_blank" rel="noopener noreferrer" style="display:inline-block;padding:12px 24px;font-size:14px;line-height:20px;font-weight:600;color:#FFFFFF;text-decoration:none;border-radius:8px;">
                      {safe_cta_label}
                    </a>
                  </td>
                </tr>
              </table>
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:{callout_bg};border:1px solid {callout_border};border-radius:10px;">
                <tr>
                  <td style="padding:14px 16px;font-size:12px;line-height:18px;color:{callout_text};">
                    {callout_html}
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="background-color:#F8FAFC;border-top:1px solid #F1F5F9;padding:18px 32px;font-size:11px;line-height:16px;color:#94A3B8;">
              AgentShield Security Platform &middot; Automated transactional security message.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def render_transactional_email(
    *,
    kind: EmailKind,
    to_email: str,
    action_url: str,
    display_name: str | None = None,
    invited_by_email: str | None = None,
    ttl_hours: int | None = None,
    lockout_minutes: int | None = None,
) -> RenderedEmail:
    safe_email = html.escape(to_email)
    greeting_name = html.escape(display_name.strip()) if display_name and display_name.strip() else safe_email

    if kind == "email_verify":
        hours = ttl_hours or 24
        subject = "Verify your AgentShield email address"
        lead_html = (
            f"Hi <strong style='color:#0F172A;'>{greeting_name}</strong>, welcome to AgentShield. "
            f"Please confirm <strong style='color:#0F172A;'>{safe_email}</strong> to activate your workspace "
            "and start monitoring and protecting your AI agents."
        )
        callout_html = (
            f"<strong style='color:#1E293B;'>Expires in {hours} hours</strong> &middot; Single-use SHA-256 "
            "verification link. If you did not sign up for AgentShield, you can safely ignore this email."
        )
        text_body = (
            f"{subject}\n\n"
            f"Welcome to AgentShield ({to_email}). Open the link below within {hours} hours to verify your email:\n"
            f"{action_url}\n\n"
            "If you did not create an AgentShield account, you can safely ignore this email."
        )
        html_body = _wrap_email_shell(
            title=subject,
            lead_html=lead_html,
            cta_label="Verify Email Address \u2192",
            cta_url=action_url,
            callout_html=callout_html,
        )
        return RenderedEmail(
            kind=kind,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            action_url=action_url,
        )

    if kind == "admin_invite":
        hours = ttl_hours or 72
        inviter = html.escape(invited_by_email) if invited_by_email else "a workspace Administrator"
        subject = "You have been invited as an AgentShield Administrator"
        lead_html = (
            f"<strong style='color:#0F172A;'>{inviter}</strong> invited "
            f"<strong style='color:#0F172A;'>{safe_email}</strong> to join the AgentShield workspace "
            "with <strong style='color:#0F172A;'>Administrator</strong> privileges. Click below to set your "
            "username and password&mdash;your email address will already be pre-filled."
        )
        callout_html = (
            f"<strong style='color:#1E293B;'>Valid for {hours} hours</strong> &middot; Single-use invitation. "
            "You will not need to copy or enter any token manually."
        )
        text_body = (
            f"{subject}\n\n"
            f"You ({to_email}) have been invited to join AgentShield as an Administrator.\n"
            f"Accept your invitation within {hours} hours:\n{action_url}\n\n"
            "Your email address will be pre-filled automatically when you open the link."
        )
        html_body = _wrap_email_shell(
            title="You've been invited as an Administrator",
            lead_html=lead_html,
            cta_label="Accept Administrator Invitation \u2192",
            cta_url=action_url,
            callout_html=callout_html,
        )
        return RenderedEmail(
            kind=kind,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            action_url=action_url,
        )

    if kind == "password_reset":
        hours = ttl_hours or 1
        hour_label = "1 hour" if hours == 1 else f"{hours} hours"
        subject = "Reset your AgentShield password"
        lead_html = (
            f"We received a request to reset the password for your AgentShield account "
            f"(<strong style='color:#0F172A;'>{safe_email}</strong>). Click the button below to choose a new password."
        )
        callout_html = (
            f"<strong style='color:#881337;'>Expires in {hour_label}</strong> &middot; Confirming a new password "
            "immediately revokes all active browser sessions across your devices. If you did not request this reset, "
            "no changes have been made."
        )
        text_body = (
            f"{subject}\n\n"
            f"Open the single-use link below within {hour_label} to set a new password for {to_email}:\n"
            f"{action_url}\n\n"
            "All existing active sessions will be revoked upon confirmation. "
            "If you did not request this action, you can safely ignore this email."
        )
        html_body = _wrap_email_shell(
            title=subject,
            lead_html=lead_html,
            cta_label="Reset Password \u2192",
            cta_url=action_url,
            callout_html=callout_html,
            callout_tone="danger",
        )
        return RenderedEmail(
            kind=kind,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            action_url=action_url,
        )

    if kind == "password_changed":
        subject = "Your AgentShield password was updated"
        lead_html = (
            f"The password for <strong style='color:#0F172A;'>{safe_email}</strong> was just changed, "
            "and previous active sessions were revoked to protect your workspace."
        )
        callout_html = (
            "<strong style='color:#1E293B;'>Didn't make this change?</strong> Reset your password immediately "
            "using the button above and contact your workspace Administrator."
        )
        text_body = (
            f"{subject}\n\n"
            f"The password for {to_email} was just updated and previous sessions were signed out.\n"
            f"If you did not perform this change, reset your password immediately:\n{action_url}"
        )
        html_body = _wrap_email_shell(
            title=subject,
            lead_html=lead_html,
            cta_label="Reset Password Immediately \u2192",
            cta_url=action_url,
            callout_html=callout_html,
        )
        return RenderedEmail(
            kind=kind,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            action_url=action_url,
        )

    minutes = lockout_minutes or 15
    subject = "Security alert: AgentShield sign-in temporarily locked"
    lead_html = (
        f"Sign-in to <strong style='color:#0F172A;'>{safe_email}</strong> has been temporarily locked for "
        f"<strong style='color:#0F172A;'>{minutes} minutes</strong> following repeated unsuccessful password attempts."
    )
    callout_html = (
        "<strong style='color:#881337;'>Wasn't you?</strong> Your existing Argon2id credentials remain safe. "
        "Once the lockout expires, consider rotating your password via the button above."
    )
    text_body = (
        f"{subject}\n\n"
        f"Sign-in to {to_email} has been temporarily blocked for {minutes} minutes due to repeated failed attempts.\n"
        f"If you need to reset your password, visit:\n{action_url}"
    )
    html_body = _wrap_email_shell(
        title="Account temporarily locked",
        lead_html=lead_html,
        cta_label="Reset Password \u2192",
        cta_url=action_url,
        callout_html=callout_html,
        callout_tone="danger",
    )
    return RenderedEmail(
        kind=kind,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        action_url=action_url,
    )
