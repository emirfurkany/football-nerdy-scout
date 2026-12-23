"""E-posta gönderme (şifre sıfırlama ve e-posta doğrulama bağlantıları için).

Ücretsiz yol: Gmail hesabının "uygulama şifresi" ile Gmail'in SMTP sunucusu (günde birkaç yüz e-posta).
Ayarlar .env dosyasından okunur; şifre koda ya da GitHub'a girmez:

    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587
    SMTP_USER=adresin@gmail.com
    SMTP_PASSWORD=16 haneli uygulama şifresi
    MAIL_FROM=Football Nerdy <adresin@gmail.com>     (isteğe bağlı)
    SITE_URL=http://127.0.0.1:8000                   (e-postadaki bağlantının başı)

SMTP ayarı yoksa "deneme modu" çalışır: e-posta gönderilmez, data/giden-epostalar/ klasörüne
.eml dosyası olarak yazılır ve konsola da basılır. Böylece site e-posta servisi olmadan da denenebilir.
"""
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
import logging
import os
import smtplib
import ssl

from fn import config

log = logging.getLogger("fn.mail")
OUTBOX = config.ROOT / "data" / "giden-epostalar"


class MailError(Exception):
    pass


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def configured() -> bool:
    return bool(_env("SMTP_HOST") and _env("SMTP_USER") and _env("SMTP_PASSWORD"))


def site_url() -> str:
    return (_env("SITE_URL") or "http://127.0.0.1:8000").rstrip("/")


def _sender() -> str:
    return _env("MAIL_FROM") or formataddr(("Football Nerdy", _env("SMTP_USER") or "noreply@localhost"))


def send(to: str, subject: str, text: str, html: str | None = None) -> str:
    """E-postayı gönderir. Dönüş: "smtp" (gönderildi) ya da "outbox" (deneme modu, dosyaya yazıldı)."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = _sender(), to, subject
    msg["Message-ID"] = make_msgid(domain="football-nerdy")
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")

    if not configured():
        OUTBOX.mkdir(parents=True, exist_ok=True)
        path = OUTBOX / f"{datetime.now():%Y%m%d-%H%M%S-%f}.eml"
        path.write_bytes(bytes(msg))
        log.warning("E-posta servisi ayarlı değil (deneme modu). %s adresine gidecek e-posta: %s\n%s",
                    to, path, text)
        print(f"\n[deneme modu] {to} adresine gidecek e-posta {path} dosyasına yazıldı:\n{text}\n", flush=True)
        return "outbox"

    host, port = _env("SMTP_HOST"), int(_env("SMTP_PORT", "587") or 587)
    try:
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as smtp:
                smtp.login(_env("SMTP_USER"), _env("SMTP_PASSWORD"))
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as smtp:
                smtp.starttls(context=ctx)
                smtp.login(_env("SMTP_USER"), _env("SMTP_PASSWORD"))
                smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        log.error("E-posta gönderilemedi (%s): %s", to, e)
        raise MailError("E-posta gönderilemedi. .env dosyasındaki SMTP ayarlarını kontrol et.") from e
    return "smtp"


def _html(title: str, intro: str, button: str, link: str, outro: str) -> str:
    from html import escape as e
    return f"""<!doctype html><html><body style="font-family:Arial,sans-serif;background:#f4f4f4;padding:24px">
<div style="max-width:480px;margin:auto;background:#fff;border-radius:12px;padding:24px;color:#222">
<h2 style="margin-top:0">{e(title)}</h2><p>{e(intro)}</p>
<p style="margin:24px 0"><a href="{e(link)}" style="background:#1f7a4d;color:#fff;padding:12px 20px;border-radius:8px;text-decoration:none;font-weight:bold">{e(button)}</a></p>
<p style="font-size:13px;color:#666">Düğme çalışmazsa bu adresi tarayıcına yapıştır:<br>{e(link)}</p>
<p style="font-size:13px;color:#666">{e(outro)}</p></div></body></html>"""


def send_reset(to: str, name: str, link: str, minutes: int) -> str:
    intro = f"Merhaba {name}, Football Nerdy hesabın için şifre sıfırlama istendi."
    outro = (f"Bağlantı {minutes} dakika geçerli ve bir kez kullanılabilir. "
             "Bu isteği sen yapmadıysan bu e-postayı yok say; şifren değişmez.")
    text = f"{intro}\n\nYeni şifre belirlemek için bu bağlantıyı aç:\n{link}\n\n{outro}\n"
    return send(to, "Football Nerdy: şifre sıfırlama", text,
                _html("Şifre sıfırlama", intro, "Yeni şifre belirle", link, outro))


def send_verify(to: str, name: str, link: str, hours: int) -> str:
    intro = f"Merhaba {name}, bu e-posta adresinin sana ait olduğunu doğrulamak için düğmeye bas."
    outro = (f"Bağlantı {hours} saat geçerli. Football Nerdy'ye bu adresle üye olmadıysan "
             "bu e-postayı yok say.")
    text = f"{intro}\n\n{link}\n\n{outro}\n"
    return send(to, "Football Nerdy: e-posta adresini doğrula", text,
                _html("E-posta doğrulama", intro, "E-postamı doğrula", link, outro))
