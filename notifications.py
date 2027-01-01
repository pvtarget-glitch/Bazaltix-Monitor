import os
import smtplib
import ssl
from email.message import EmailMessage

import httpx


def channels():
    return [name for name,keys in {
        "Telegram":("TELEGRAM_TOKEN","TELEGRAM_CHAT"),
        "Email":("SMTP_HOST","SMTP_FROM","SMTP_TO")
    }.items() if all(os.getenv(k) for k in keys)]


def send(channel,text):
    env=os.environ
    if channel=="Telegram":
        res=httpx.post("https://api.telegram.org/bot"+env["TELEGRAM_TOKEN"]+"/sendMessage",
                       json={"chat_id":env["TELEGRAM_CHAT"],"text":text},trust_env=False,timeout=8)
        if not res.raise_for_status().json().get("ok"):
            raise ValueError()
        return
    msg=EmailMessage()
    msg["From"],msg["To"],msg["Subject"]=env["SMTP_FROM"],env["SMTP_TO"],"Bazaltix Monitor"
    msg.set_content(text)
    port=int(env.get("SMTP_PORT","465"))
    context=ssl.create_default_context()
    if port==465:
        smtp=smtplib.SMTP_SSL(env["SMTP_HOST"],port,timeout=8,context=context)
    else:
        smtp=smtplib.SMTP(env["SMTP_HOST"],port,timeout=8)
    with smtp:
        if port!=465:
            smtp.starttls(context=context)
        if env.get("SMTP_USER"):
            smtp.login(env["SMTP_USER"],env["SMTP_PASSWORD"])
        smtp.send_message(msg)


def desk_url():
    import re
    key=os.getenv("DESK_KEY","")
    base=os.getenv("DESK_URL","").rstrip("/")
    if not re.fullmatch("[0-9a-f]{64}",key):
        return ""
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?|http://(?:localhost|127\.0\.0\.1):[0-9]{1,5}",base):
        return ""
    return base


def desk(payload=None):
    base=desk_url()
    if not base:
        raise ValueError()
    with httpx.Client(timeout=8,trust_env=False,headers={"X-Monitor-Key":os.environ["DESK_KEY"]}) as client:
        if payload is None:
            result=client.get(base+"/api/v1/monitor/check").raise_for_status().json()
            if result!={"id":"desk","api":"monitor.incident.v1"}:
                raise ValueError()
            return
        result=client.post(base+"/api/v1/monitor/incidents",json=payload).raise_for_status().json()
        if result.get("incident")!=payload["incident"] or type(result.get("ticket"))!=int or result["ticket"]<1:
            raise ValueError()
        return result["ticket"]
