import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_otp_email(to_email: str, recipient_name: str, otp: str) -> bool:
    """
    Sends a 6-digit random OTP to the recipient's email via SMTP (Brevo).
    """
    to_email = to_email.strip()
    name = (recipient_name or "Team Member").strip()

    subject = f"Kongos Rice Mill — Your Login Verification Code is {otp}"
    from_header = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"

    # Plain text version
    text_content = (
        f"Hello {name},\n\n"
        f"Your verification code for Kongos Rice Mill CRM is: {otp}\n\n"
        f"This code will expire in 10 minutes.\n"
        f"If you did not request this login, please contact the mill administrator immediately.\n\n"
        f"Regards,\nKongos Rice Mill Team"
    )

    # Branded HTML version
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <title>Login Verification Code</title>
      <style>
        body {{
          font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
          background-color: #f4f6f9;
          margin: 0;
          padding: 20px;
        }}
        .container {{
          max-width: 520px;
          margin: 0 auto;
          background-color: #ffffff;
          border-radius: 8px;
          border: 1px solid #e1e4e8;
          overflow: hidden;
          box-shadow: 0 4px 12px rgba(0,0,0,0.05);
        }}
        .header {{
          background-color: #1F4E79;
          color: #ffffff;
          padding: 24px;
          text-align: center;
        }}
        .header h1 {{
          margin: 0;
          font-size: 20px;
          letter-spacing: 1px;
        }}
        .content {{
          padding: 30px 24px;
          color: #333333;
          line-height: 1.6;
        }}
        .otp-box {{
          background-color: #F2F5F8;
          border: 2px dashed #1F4E79;
          border-radius: 6px;
          padding: 16px;
          margin: 24px 0;
          text-align: center;
        }}
        .otp-code {{
          font-family: 'Consolas', 'Courier New', monospace;
          font-size: 32px;
          font-weight: bold;
          letter-spacing: 8px;
          color: #1F4E79;
          margin: 0;
        }}
        .footer {{
          background-color: #f8f9fa;
          padding: 16px 24px;
          text-align: center;
          font-size: 12px;
          color: #6c757d;
          border-top: 1px solid #e9ecef;
        }}
      </style>
    </head>
    <body>
      <div class="container">
        <div class="header">
          <h1>KONGOS RICE MILL CRM</h1>
        </div>
        <div class="content">
          <p>Hello <strong>{name}</strong>,</p>
          <p>You have requested to sign in to the Kongos Rice Mill CRM Portal. Please use the verification code below to complete your login:</p>
          
          <div class="otp-box">
            <div class="otp-code">{otp}</div>
          </div>
          
          <p style="font-size: 13px; color: #555555;">
            • This verification code is valid for <strong>10 minutes</strong>.<br>
            • Do not share this code with anyone.
          </p>
          <p style="font-size: 12px; color: #888888; margin-top: 20px;">
            If you did not initiate this login request, please contact the mill administrator immediately.
          </p>
        </div>
        <div class="footer">
          &copy; Kongos Rice Mill. All rights reserved. • Automated notification, please do not reply.
        </div>
      </div>
    </body>
    </html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_header
    msg["To"] = to_email

    msg.attach(MIMEText(text_content, "plain"))
    msg.attach(MIMEText(html_content, "html"))

    try:
        if not settings.SMTP_HOST or not settings.SMTP_USER or not settings.SMTP_PASSWORD:
            logger.warning("SMTP configuration is incomplete. Skipping actual email dispatch.")
            return False

        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15)
        if settings.SMTP_USE_TLS:
            server.starttls()
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.sendmail(settings.SMTP_FROM_EMAIL, [to_email], msg.as_string())
        server.quit()
        logger.info(f"OTP successfully delivered to {to_email} via SMTP")
        return True
    except Exception as e:
        logger.error(f"Failed to send OTP email to {to_email}: {e}")
        # Re-raise so caller can report SMTP failures if needed, or handle gracefully
        raise RuntimeError(f"Failed to send email verification code: {str(e)}")
