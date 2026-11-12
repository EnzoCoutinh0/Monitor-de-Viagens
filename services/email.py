"""Envio de e-mails por SMTP (Brevo, Gmail ou outro provedor).

Configure no .env:
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_SECURITY
Sem essas variáveis, o app continua funcionando: os convites mostram o link
para copiar e os alertas aparecem só no perfil.
"""
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape


class EmailError(Exception):
    """Erro com mensagem amigável para mostrar ao usuário."""


def _cfg():
    return {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": int(os.getenv("SMTP_PORT", "587") or 587),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", "").replace(" ", ""),
        "sender": os.getenv("SMTP_FROM", "").strip() or os.getenv("SMTP_USER", "").strip(),
        "name": os.getenv("SMTP_FROM_NAME", "Travel Monitor").strip(),
        "security": os.getenv("SMTP_SECURITY", "starttls").strip().lower(),  # starttls | ssl
    }


def email_configurado() -> bool:
    c = _cfg()
    return bool(c["host"] and c["user"] and c["password"] and c["sender"])


def remetente() -> str:
    return _cfg()["sender"]


def enviar_email(para: str, assunto: str, html: str, texto: str) -> None:
    if not email_configurado():
        raise EmailError("O envio de e-mails não está configurado no .env.")
    c = _cfg()
    msg = EmailMessage()
    msg["From"] = formataddr((c["name"], c["sender"]))
    msg["To"] = para
    msg["Subject"] = assunto.replace("\r", " ").replace("\n", " ")
    msg["Message-ID"] = make_msgid(domain=c["sender"].split("@")[-1])
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")

    contexto = ssl.create_default_context()
    try:
        if c["security"] == "ssl":
            with smtplib.SMTP_SSL(c["host"], c["port"], timeout=15, context=contexto) as s:
                s.login(c["user"], c["password"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(c["host"], c["port"], timeout=15) as s:
                s.starttls(context=contexto)
                s.login(c["user"], c["password"])
                s.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailError("O servidor de e-mail recusou o usuário ou a senha (no Gmail, use uma senha de app).") from exc
    except smtplib.SMTPRecipientsRefused as exc:
        raise EmailError("O servidor de e-mail recusou o destinatário.") from exc
    except smtplib.SMTPSenderRefused as exc:
        raise EmailError("O remetente não foi aceito. No Brevo, o SMTP_FROM precisa ser um remetente verificado.") from exc
    except (smtplib.SMTPException, OSError, ssl.SSLError) as exc:
        raise EmailError(f"Não foi possível enviar o e-mail ({exc.__class__.__name__}).") from exc


# ---------------------------------------------------------------- modelos de e-mail

def _layout(titulo: str, corpo_html: str, botao_texto: str = "", botao_link: str = "", rodape: str = "") -> str:
    botao = (f'<a href="{escape(botao_link)}" style="display:inline-block;margin-top:22px;background:#5f8a66;color:#fff;'
             f'text-decoration:none;font-weight:700;font-size:15px;padding:13px 22px;border-radius:12px">{escape(botao_texto)}</a>'
             if botao_link else "")
    return (
        '<!DOCTYPE html><html><body style="margin:0;background:#faf6f0;font-family:Segoe UI,Arial,sans-serif;color:#101419">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="padding:28px 12px"><tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:540px;background:#fff;border-radius:18px;overflow:hidden;border:1px solid #e4ddd4">'
        '<tr><td style="background:#101419;padding:22px 28px">'
        '<span style="display:inline-block;background:#bacdb0;color:#101419;font-weight:900;border-radius:10px;padding:6px 9px;font-size:13px">TM</span>'
        '<span style="color:#faf6f0;font-weight:700;margin-left:10px;font-size:15px">Travel Monitor</span></td></tr>'
        f'<tr><td style="padding:28px"><h1 style="margin:0 0 14px;font-size:22px;line-height:1.25">{escape(titulo)}</h1>'
        f'<div style="font-size:15px;line-height:1.6;color:#2a3138">{corpo_html}</div>{botao}'
        + (f'<p style="margin:24px 0 0;color:#8a8f8b;font-size:12.5px">{rodape}</p>' if rodape else "") +
        '</td></tr></table></td></tr></table></body></html>'
    )


def email_convite_roteiro(quem_convidou: str, destino: str, inicio: str, dias: int, link: str, ja_tem_conta: bool):
    assunto = f"{quem_convidou} convidou você para planejar a viagem para {destino}"
    passo = ("Você já tem conta: o roteiro já aparece em <b>Roteiro compartilhado</b>."
             if ja_tem_conta else
             "Abra o link, crie sua conta (leva um minuto) e o roteiro já aparece para você.")
    html = _layout(
        "Você foi convidado para um roteiro ✈️",
        f"<p style='margin:0 0 12px'><b>{escape(quem_convidou)}</b> chamou você para montar junto o roteiro de "
        f"<b>{escape(destino)}</b>: {dias} dia(s), começando em {escape(inicio)}.</p>"
        f"<p style='margin:0'>Vocês podem incluir e retirar atividades de cada dia, e tudo aparece no mapa. {passo}</p>",
        "Abrir o roteiro", link,
        f"Se o botão não funcionar, copie este endereço: {escape(link)}",
    )
    texto = (f"{quem_convidou} convidou você para o roteiro de {destino} ({dias} dia(s), a partir de {inicio}).\n\n"
             f"Abra o link para participar: {link}\n")
    return assunto, html, texto


def email_alerta_preco(nome: str, hits: list, link: str):
    primeiro = hits[0]
    assunto = (f"Alerta de preço: {primeiro['destino']} por {brl(primeiro['preco'])}" if len(hits) == 1
               else f"{len(hits)} alertas de preço atingidos")
    linhas = "".join(
        f"<tr><td style='padding:10px 0;border-top:1px solid #eee'><b>{escape(h['destino'])}</b><br>"
        f"<span style='color:#5f6a63;font-size:13px'>{escape(h['destaque'])} · seu limite: {brl(h['alvo'])}</span></td>"
        f"<td style='padding:10px 0;border-top:1px solid #eee;text-align:right;font-weight:800;white-space:nowrap'>{brl(h['preco'])}</td></tr>"
        for h in hits
    )
    html = _layout(
        "Seu alerta de preço foi atingido 🎉",
        f"<p style='margin:0 0 14px'>Olá, {escape(nome.split(' ')[0])}! Encontramos pacotes dentro do valor que você definiu:</p>"
        f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0'>{linhas}</table>",
        "Ver no Travel Monitor", link,
        "Os pacotes do simulador são exemplos com valores fictícios, usados para planejar o orçamento. "
        "Você recebe cada aviso uma única vez.",
    )
    texto = "Alertas atingidos:\n" + "\n".join(
        f"- {h['destino']}: {brl(h['preco'])} (seu limite: {brl(h['alvo'])})" for h in hits) + f"\n\n{link}\n"
    return assunto, html, texto


def email_teste(nome: str):
    html = _layout("Tudo certo com os e-mails ✅",
                   f"<p style='margin:0'>Olá, {escape(nome.split(' ')[0])}! Os convites e alertas de preço do "
                   "Travel Monitor vão chegar neste endereço.</p>")
    return "Teste de e-mail do Travel Monitor", html, "Os e-mails do Travel Monitor estão funcionando."


def brl(valor) -> str:
    return "R$ " + f"{float(valor or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
