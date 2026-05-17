import os
import logging
import resend
from datetime import datetime

logger = logging.getLogger(__name__)

resend.api_key = os.getenv("RESEND_API_KEY", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", "onboarding@resend.dev")


def _fmt_date(date_str: str) -> str:
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%A, %B %-d")
    except Exception:
        return date_str


def send_notification(email: str, restaurant_name: str, url: str, found_slots: dict) -> bool:
    slots_html = ""
    for date_str, slots in found_slots.items():
        slots_html += f"""
        <div style="margin-bottom:14px;padding:14px 16px;background:#F8F7F5;border-radius:3px;">
          <div style="font-size:10px;letter-spacing:.18em;color:#9A9590;text-transform:uppercase;margin-bottom:5px;">{_fmt_date(date_str)}</div>
          <div style="font-size:17px;font-weight:300;color:#1C1C1A;">{" &nbsp;·&nbsp; ".join(slots)}</div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
<body style="margin:0;padding:0;background:#F7F5F3;font-family:-apple-system,'Inter',sans-serif;">
  <div style="max-width:520px;margin:48px auto;background:#fff;padding:48px;border-radius:2px;">

    <div style="margin-bottom:36px;">
      <div style="font-size:20px;font-weight:300;letter-spacing:.35em;color:#1C1C1A;">TABLE</div>
      <div style="font-size:9px;letter-spacing:.22em;color:#9A9590;margin-top:5px;">RESERVATION MONITOR</div>
    </div>

    <div style="width:36px;height:1px;background:#E8E4DF;margin-bottom:32px;"></div>

    <div style="font-size:10px;letter-spacing:.18em;color:#9A9590;text-transform:uppercase;margin-bottom:8px;">A table is available</div>
    <div style="font-size:28px;font-weight:300;color:#1C1C1A;margin-bottom:28px;">{restaurant_name}</div>

    {slots_html}

    <a href="{url}"
       style="display:inline-block;margin-top:8px;background:#8D6766;color:#fff;padding:14px 30px;
              text-decoration:none;font-size:10px;letter-spacing:.2em;text-transform:uppercase;border-radius:2px;">
      Book Now
    </a>

    <div style="margin-top:44px;padding-top:22px;border-top:1px solid #F0EDEA;">
      <p style="font-size:11px;color:#C4C0BB;margin:0;">
        This watch for {restaurant_name} has been fulfilled and removed automatically.
      </p>
    </div>

  </div>
</body>
</html>"""

    try:
        resend.Emails.send({
            "from": FROM_EMAIL,
            "to": [email],
            "subject": f"Table available — {restaurant_name}",
            "html": html,
        })
        logger.info(f"Notification sent to {email} for {restaurant_name}")
        return True
    except Exception as e:
        logger.error(f"Failed to send notification to {email}: {e}")
        return False
