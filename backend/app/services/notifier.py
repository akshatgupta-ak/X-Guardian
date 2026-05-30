import os
import datetime
import asyncio
import httpx
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from ..core.config import settings

class AlertService:
    def __init__(self):
        self.log_dir = "logs"
        self.log_file = os.path.join(self.log_dir, "incidents.log")
        
        # Ensure log directory exists
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)

    async def send_alert(self, event_data: dict):
        """Processes a high-severity alert across all configured channels."""
        if not settings.ENABLE_NOTIFICATIONS:
            return

        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Structured Pipe-Delimited Format for Demo & Parsing
        # Format: [TIME] | TYPE: {EVENT} | SEVERITY: {SEV} | LAYER: {LAYER} | DETAILS: {DETAILS}
        alert_msg = (
            f"[{timestamp}] | "
            f"TYPE: {event_data.get('event', 'UNKNOWN')} | "
            f"SEVERITY: {event_data.get('severity', 'HIGH')} | "
            f"LAYER: {event_data.get('layer', 'L3_ENFORCED')} | "
            f"DETAILS: {event_data.get('details', 'No details')}"
        )

        # 1. Local Logging
        with open(self.log_file, "a") as f:
            f.write(alert_msg + "\n")

        # 2. Trigger Multi-Channel Notifications
        await self._send_webhook(alert_msg)
        await self._send_email(alert_msg)
        await self._send_sms(alert_msg)
        await self._send_whatsapp(alert_msg)

        # Highlight critical CRIMINAL detection in backend console output
        if event_data.get('person_status') == 'CRIMINAL' or 'CRIMINAL' in str(event_data.get('event', '')):
            criminal_name = event_data.get('person_name', 'Unknown Wanted Person')
            print("\n" + "═"*70)
            print(f"🚨 🚨 🚨  SECURITY BREACH: WANTED SUBJECT SPOTTED!  🚨 🚨 🚨")
            print(f"   Name      : {criminal_name.upper()}")
            print(f"   Status    : CRIMINAL / WANTED")
            print(f"   Severity  : CRITICAL / IMMEDIATE ACTION REQUIRED")
            print(f"   Timestamp : {timestamp}")
            print(f"   Details   : {event_data.get('details', 'No details')}")
            print("═"*70 + "\n")
        else:
            print(f"System Alert Dispatched: {alert_msg}")

    async def _send_webhook(self, message: str):
        if settings.ALERT_WEBHOOK_URL:
            async with httpx.AsyncClient() as client:
                try:
                    await client.post(settings.ALERT_WEBHOOK_URL, json={"content": f"🚨 **X-Guardian**\n{message}"})
                except Exception as e:
                    print(f"Webhook Error: {e}")

    async def _send_email(self, message: str):
        if not all([settings.SMTP_USER, settings.SMTP_PASS, settings.NOTIFY_EMAIL]):
            return
        
        try:
            msg = MIMEMultipart()
            msg['From'] = settings.SMTP_USER
            msg['To'] = settings.NOTIFY_EMAIL
            msg['Subject'] = "X-Guardian Security Alert"
            msg.attach(MIMEText(message, 'plain'))

            server = await asyncio.to_thread(smtplib.SMTP, settings.SMTP_HOST, settings.SMTP_PORT)
            await asyncio.to_thread(server.starttls)
            await asyncio.to_thread(server.login, settings.SMTP_USER, settings.SMTP_PASS)
            await asyncio.to_thread(server.send_message, msg)
            await asyncio.to_thread(server.quit)
        except Exception as e:
            print(f"Email Error: {e}")

    async def _send_sms(self, message: str):
        if not all([settings.TWILIO_SID, settings.TWILIO_AUTH_TOKEN, settings.RECIPIENT_PHONE]):
            return
        
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_SID}/Messages.json"
        auth = (settings.TWILIO_SID, settings.TWILIO_AUTH_TOKEN)
        data = {
            "To": settings.RECIPIENT_PHONE,
            "From": settings.TWILIO_PHONE_NUMBER,
            "Body": f"X-Guardian Alert: {message}"
        }
        
        async with httpx.AsyncClient() as client:
            try:
                await client.post(url, auth=auth, data=data)
            except Exception as e:
                print(f"SMS Error: {e}")

    async def _send_whatsapp(self, message: str):
        if not all([settings.TWILIO_SID, settings.TWILIO_AUTH_TOKEN, settings.WHATSAPP_NUMBER]):
            return
        
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_SID}/Messages.json"
        auth = (settings.TWILIO_SID, settings.TWILIO_AUTH_TOKEN)
        data = {
            "To": f"whatsapp:{settings.WHATSAPP_NUMBER}",
            "From": f"whatsapp:{settings.TWILIO_PHONE_NUMBER}",
            "Body": f"🚨 *X-Guardian Security Alert*\n{message}"
        }
        
        async with httpx.AsyncClient() as client:
            try:
                await client.post(url, auth=auth, data=data)
            except Exception as e:
                print(f"WhatsApp Error: {e}")

# Global instance
notifier = AlertService()
