#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Qualificador VEGS — robo proprio de WhatsApp e Instagram (Meta, SEM GPT Maker)
================================================================================
Uso INTERNO da VEGS Solution: qualifica quem vem do anuncio do Instagram
(Reel "site demora 13 segundos") antes de chegar no WhatsApp comercial.
No WhatsApp atende pelo numero proprio da Meta; no Instagram responde as
DMs do @vegssolution com o mesmo fluxo de 3 perguntas.

Como funciona:
  1. O lead clica no anuncio e cai neste numero (WhatsApp oficial da Meta).
  2. O robo faz 3 perguntas fixas, uma de cada vez:
       (1) qual e o seu negocio/segmento
       (2) voce ja tem site? (Sim / Nao)
       (3) quantas mensagens recebe por dia no WhatsApp? (0-10 / 10-30 / mais de 30)
  3. O fluxo e DETERMINISTICO. A IA (por uso, opcional) so ajuda a entender
     resposta livre quando as palavras-chave nao resolvem. Ela nunca inventa
     perguntas nem muda o fluxo.
  4. Lead com perfil -> o robo manda um resumo para o WhatsApp comercial da
     VEGS (11) 93930-5252 e avisa o lead que alguem vai chamar.
  5. Lead sem perfil -> dispensa com educacao, sem insistir.

Regras duras (nunca quebrar):
  - Preco e sempre o da tabela: R$ 1.500 de instalacao + R$ 800/mes.
    O site novo e gratuito (cliente paga dominio + hospedagem, ~R$ 200-300).
  - Nunca prometer o que a VEGS nao faz.
  - Quando fugir do roteiro, passar para humano.

Sem dependencias externas: so biblioteca padrao do Python 3.10+.
    python3 app.py
Configuracao: arquivo .env (veja .env.example). Nada de senha/token no codigo.

Arquivos:
  - leads.json  -> registro de todos os leads (criado automaticamente)
  - .env        -> segredos (nunca subir no Git)
"""

import hashlib
import hmac
import json
import os
import re
import threading
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# ---------------------------------------------------------------------------
# Configuracao (.env)
# ---------------------------------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path):
    """Le um arquivo .env simples (CHAVE=valor) para as variaveis de ambiente."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


load_dotenv(os.path.join(BASE_DIR, ".env"))

CFG = {
    "VERIFY_TOKEN": os.environ.get("VERIFY_TOKEN", ""),
    "WHATSAPP_TOKEN": os.environ.get("WHATSAPP_TOKEN", ""),
    "PHONE_NUMBER_ID": os.environ.get("PHONE_NUMBER_ID", ""),
    "APP_SECRET": os.environ.get("APP_SECRET", ""),
    # Numero que recebe o resumo do lead qualificado: WhatsApp comercial VEGS.
    "VICTOR_WHATSAPP": os.environ.get("VICTOR_WHATSAPP", "5511939305252"),
    # Instagram (DMs do @vegssolution): token da PAGINA ligada ao Instagram
    # (System User, permanente) e ID da conta profissional do Instagram.
    # Sem o token, o robo nao envia nada no Instagram (so registra o log).
    # O envio usa POST /me/messages no graph.facebook.com — com token de
    # Pagina, esse e o endpoint documentado pela Meta para a Instagram
    # Messaging API (o /{ig-user-id}/messages pertence ao caminho com
    # Instagram Login, no graph.instagram.com, com outro tipo de token).
    "IG_PAGE_ACCESS_TOKEN": os.environ.get("IG_PAGE_ACCESS_TOKEN", ""),
    "IG_USER_ID": os.environ.get("IG_USER_ID", "17841410092414937"),
    # Template de utilidade no Meta (opcional, recomendado p/ producao).
    "NOTIFY_TEMPLATE": os.environ.get("NOTIFY_TEMPLATE", ""),
    # Webhook do CRM (opcional): se preenchido, cada lead e enviado via POST.
    "CRM_WEBHOOK_URL": os.environ.get("CRM_WEBHOOK_URL", ""),
    # IA por uso (opcional): so classifica resposta livre quando as
    # palavras-chave nao resolvem. Sem chave, o robo usa so as regras.
    "LLM_API_KEY": os.environ.get("LLM_API_KEY", ""),
    "LLM_API_URL": os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    ),
    "LLM_MODEL": os.environ.get("LLM_MODEL", "gpt-4o-mini"),
    "LEADS_FILE": os.environ.get(
        "LEADS_FILE", os.path.join(BASE_DIR, "leads.json")
    ),
    "PORT": int(os.environ.get("PORT", "5000")),
    "GRAPH_VERSION": "v21.0",
}

# Versao do codigo — aparece no GET / para confirmar o deploy no Render.
APP_VERSION = "2026-12-25-ig1"

# Janela padrao de mensagens do Instagram: 24h a partir da mensagem do
# usuario. Fora dela, o robo nao envia (so um humano pode responder,
# com a tag HUMAN_AGENT, ate 7 dias — e isso nao e automatizavel).
IG_WINDOW_MS = 24 * 3600 * 1000

# Precos da tabela VEGS (nunca mudar no codigo sem o Victor confirmar).
PRECO_INSTALACAO = "R$ 1.500"
PRECO_MENSAL = "R$ 800"

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

LOCK = threading.Lock()

# IDs (mid) de mensagens do Instagram ja processadas — a Meta pode
# reentregar um evento; sem isso o robo andaria o fluxo duas vezes.
# So em memoria: zera quando o servidor reinicia.
SEEN_MIDS = set()


def log(msg):
    print(f"[{datetime.now(timezone.utc).isoformat()}] {msg}", flush=True)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def norm(text):
    """Minusculas, sem acento, sem espacos extras — para comparar palavras."""
    text = (text or "").strip().lower()
    text = "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", text)


# ---------------------------------------------------------------------------
# Armazenamento dos leads (JSON local)
# ---------------------------------------------------------------------------

def load_leads():
    path = CFG["LEADS_FILE"]
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_leads(leads):
    path = CFG["LEADS_FILE"]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(leads, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def new_lead(phone, channel="whatsapp"):
    return {
        "phone": phone,         # WhatsApp: numero; Instagram: IGSID
        "channel": channel,     # "whatsapp" | "instagram"
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "last_incoming_at": None,  # ISO da ultima mensagem recebida
        "segment": None,        # resposta livre da pergunta 1
        "has_site": None,       # True / False / None
        "volume": None,         # "0-10" / "10-30" / "30+"
        "state": "q1",          # q1 -> q2 -> q3 -> done
        "status": "em_qualificacao",  # em_qualificacao | qualificado | dispensado | humano
        "profile": None,        # "atendimento+site" | "site" | None
        "attempts": 0,          # tentativas na pergunta 1
        "history": [],          # [{"at":..., "from":"lead"|"bot", "text":...}]
    }


# ---------------------------------------------------------------------------
# Mensagens do roteiro (ver roteiro-qualificador.md)
# ---------------------------------------------------------------------------

MSG_SAUDACAO = (
    "Opa! Aqui e o assistente da VEGS Solution. "
    "Vi que voce veio pelo nosso video sobre site lento. "
    "Vou te fazer 3 perguntas rapidinhas pra entender seu negocio, beleza?"
)
MSG_P1 = (
    "Primeiro: qual e o seu negocio? Pode escrever como quiser — "
    "por exemplo: salao, loja de roupas, restaurante, oficina..."
)
MSG_P1_REPETIR = (
    "So pra eu anotar certinho: qual e o seu negocio? "
    "(salao, loja, restaurante, oficina, outro...)"
)
MSG_P2 = "Voce ja tem site?"
MSG_P3 = "Ultima: quantas mensagens voce recebe por dia no WhatsApp do negocio?"
MSG_PRECO = (
    f"Nosso preco e fechado: {PRECO_INSTALACAO} de instalacao + "
    f"{PRECO_MENSAL} por mes. O site novo e gratuito — voce so paga o "
    "dominio e a hospedagem (uns R$ 200 a R$ 300)."
)
MSG_SOBRE = (
    "A VEGS cria um site novo e rapido pro seu negocio e atende seus "
    "clientes no WhatsApp com IA, 24h por dia."
)
MSG_QUALIFICADO = (
    "Fechado! Pelo que voce me contou, a gente consegue te ajudar. "
    "Ja passei seus dados pra equipe da VEGS e alguem vai te chamar "
    "aqui no WhatsApp ainda hoje. Valeu!"
)
# Mesma mensagem no Instagram: la o contato continua na DM, nao no WhatsApp.
MSG_QUALIFICADO_IG = (
    "Fechado! Pelo que voce me contou, a gente consegue te ajudar. "
    "Ja passei seus dados pra equipe da VEGS e alguem vai te chamar "
    "aqui no Instagram ainda hoje. Valeu!"
)
MSG_DISPENSADO_VOLUME = (
    "Entendi. Com esse volume de mensagens, o atendimento com IA ainda "
    "nao faria diferenca pra voce agora. Mas quando o movimento crescer, "
    "chama a gente aqui. Valeu!"
)
MSG_DISPENSADO_SEM_PERFIL = (
    "Sem problema! Quando quiser um site novo ou atendimento com IA "
    "pro seu negocio, e so chamar aqui. Valeu!"
)
MSG_HUMANO = (
    "Claro, vou chamar uma pessoa da VEGS pra falar com voce. So um instante."
)
MSG_REINICIO = "Beleza, vamos recomecar."
MSG_SO_TEXTO = (
    "Por aqui eu consigo te atender por texto. Pode escrever sua resposta?"
)

BTN_P2 = [("site_sim", "Sim"), ("site_nao", "Nao")]
BTN_P3 = [("vol_0_10", "0 a 10"), ("vol_10_30", "10 a 30"), ("vol_30_mais", "Mais de 30")]

# Id de botao -> resposta em texto (para o webhook e para o simulador).
BUTTON_TEXT = {
    "site_sim": "Sim",
    "site_nao": "Nao",
    "vol_0_10": "0 a 10",
    "vol_10_30": "10 a 30",
    "vol_30_mais": "Mais de 30",
}

HUMAN_WORDS = [
    "atendente", "humano", "pessoa", "falar com alguem",
    "falar com uma pessoa", "falar com o dono", "ajuda", "suporte",
    "quero falar com alguem",
]
RESET_WORDS = ["reiniciar", "recomecar", "comecar de novo", "comecar novamente"]
PRICE_WORDS = ["preco", "valor", "quanto custa", "quanto e", "custa quanto",
               "qual o valor", "qual e o preco"]
NO_PROFILE_WORDS = ["nao sei", "sei la", "tanto faz", "nada", "nenhum"]


# ---------------------------------------------------------------------------
# Classificacao das respostas (regras primeiro, IA so se precisar)
# ---------------------------------------------------------------------------

def classify_site(text):
    """True/False/None: a pessoa ja tem site?"""
    t = norm(text)
    if t in ("sim", "s", "tenho", "ja tenho", "ja", "temos"):
        return True
    if t in ("nao", "n", "nao tenho", "ainda nao", "nunca tive", "nao tem"):
        return False
    if re.search(r"\bnao (tenho|tem|possui|possuo)\b", t) or "ainda nao" in t:
        return False
    if re.search(r"\b(ja )?(tenho|temos|possui|possuo)\b", t):
        return True
    return llm_classify("site", text)


def classify_volume(text):
    """'0-10' / '10-30' / '30+' / None: mensagens por dia no WhatsApp."""
    t = norm(text)
    if "mais de 30" in t or "mais de trinta" in t or "30+" in t or "30 mais" in t:
        return "30+"
    if "10 a 30" in t or "10-30" in t or "10 e 30" in t:
        return "10-30"
    if "0 a 10" in t or "0-10" in t or "0 e 10" in t:
        return "0-10"
    numbers = [int(n) for n in re.findall(r"\d+", t)]
    if numbers:
        n = max(numbers)
        if n <= 10:
            return "0-10"
        if n <= 30:
            return "10-30"
        return "30+"
    if any(w in t for w in ["pouca", "pouco", "quase nada", "bem pouca", "raramente"]):
        return "0-10"
    if any(w in t for w in ["bastante", "muita", "muitas", "o dia todo", "sem parar"]):
        return "30+"
    return llm_classify("volume", text)


def llm_classify(kind, text):
    """Classifica resposta livre via modelo por uso. None se nao der."""
    key = CFG["LLM_API_KEY"]
    if not key:
        return None
    prompts = {
        "site": (
            "A pessoa tem um site para o negocio dela? Responda SOMENTE "
            'com JSON: {"has_site": true} ou {"has_site": false} ou '
            '{"has_site": null} se nao der pra saber.'
        ),
        "volume": (
            "Quantas mensagens por dia a pessoa recebe no WhatsApp do "
            "negocio? Responda SOMENTE com JSON: "
            '{"volume": "0-10"} ou {"volume": "10-30"} ou '
            '{"volume": "30+"} ou {"volume": null} se nao der pra saber.'
        ),
    }
    payload = {
        "model": CFG["LLM_MODEL"],
        "temperature": 0,
        "messages": [
            {"role": "system", "content": prompts[kind]},
            {"role": "user", "content": text},
        ],
    }
    try:
        req = urllib.request.Request(
            CFG["LLM_API_URL"],
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.load(resp)
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(re.search(r"\{.*\}", content, re.S).group(0))
        return parsed.get("has_site") if kind == "site" else parsed.get("volume")
    except Exception as exc:  # noqa: BLE001 - qualquer falha: volta pras regras
        log(f"LLM indisponivel ({kind}): {exc}")
        return None


# ---------------------------------------------------------------------------
# Decisao de qualificacao (regra fixa — ver roteiro-qualificador.md)
# ---------------------------------------------------------------------------

def decide(lead):
    """Retorna (status, profile) ou (None, None) se ainda nao da pra decidir."""
    if lead["volume"] in ("10-30", "30+"):
        return "qualificado", "atendimento+site"
    if lead["volume"] == "0-10" and lead["has_site"] is False:
        return "qualificado", "site"
    if lead["volume"] == "0-10" and lead["has_site"] is True:
        return "dispensado", None
    return None, None


def build_summary(lead, motivo="Lead qualificado"):
    contact = lead["phone"]
    site = {True: "Sim", False: "Nao"}.get(lead["has_site"], "nao informado")
    if lead.get("channel") == "instagram":
        # No Instagram nao ha telefone: o contato e a DM, pelo IGSID.
        contato_linha = f"Instagram: {contact}"
        origem = "Origem: Instagram DM (@vegssolution)"
    else:
        contato_linha = f"Telefone: +{contact}"
        origem = "Origem: Instagram (Reel site lento)"
    return (
        f"{motivo} — VEGS\n"
        f"{contato_linha}\n"
        f"Negocio: {lead['segment'] or 'nao informado'}\n"
        f"Tem site: {site}\n"
        f"Mensagens/dia: {lead['volume'] or 'nao informado'}\n"
        f"Perfil: {lead['profile'] or '-'}\n"
        f"{origem}"
    )


def post_to_crm(lead):
    """Se CRM_WEBHOOK_URL estiver configurado, envia o lead (JSON)."""
    url = CFG["CRM_WEBHOOK_URL"]
    if not url:
        return
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(lead, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            log(f"CRM: lead enviado ({resp.status})")
    except Exception as exc:  # noqa: BLE001
        log(f"CRM: falha ao enviar lead: {exc}")


# ---------------------------------------------------------------------------
# Maquina de estados — o coracao do robo
# ---------------------------------------------------------------------------

def out_text(to, text):
    return {"to": to, "text": text}


def out_buttons(to, text, buttons):
    return {"to": to, "text": text, "buttons": buttons}


def process_incoming(phone, text, channel="whatsapp", event_ts_ms=None):
    """Recebe (contato, texto) e devolve a lista de mensagens a enviar.

    channel: "whatsapp" (phone = numero) ou "instagram" (phone = IGSID).
    As respostas para o lead carregam o canal, para o envio escolher a
    API certa; o resumo para o Victor continua sendo WhatsApp.
    event_ts_ms: timestamp (ms) da mensagem recebida — usado para
    respeitar a janela de 24h do Instagram na hora de enviar.

    Nao envia nada sozinho: quem chama decide como entregar (webhook real
    manda pela Cloud API / Send API do Instagram; o simulador so imprime).
    O estado e gravado em leads.json a cada mensagem.
    """
    text = (text or "").strip()
    t = norm(text)
    # Chave do lead: WhatsApp mantem o numero puro (leads antigos nao
    # mudam); Instagram usa "ig:<IGSID>" para nunca colidir com numero.
    key = phone if channel == "whatsapp" else f"ig:{phone}"
    with LOCK:
        leads = load_leads()
        lead = leads.get(key) or new_lead(phone, channel)
        lead["channel"] = channel
        if event_ts_ms:
            try:
                lead["last_incoming_at"] = datetime.fromtimestamp(
                    event_ts_ms / 1000, tz=timezone.utc
                ).isoformat()
            except (ValueError, OSError, OverflowError):
                pass
        lead["history"].append({"at": now_iso(), "from": "lead", "text": text})
        lead["updated_at"] = now_iso()

        replies = []

        def answer(message):
            lead["history"].append(
                {"at": now_iso(), "from": "bot", "text": message["text"]}
            )
            replies.append(message)

        def finish():
            # Marca o canal nas respostas para o lead (o resumo para o
            # Victor nao leva marca: ele sempre vai por WhatsApp).
            for message in replies:
                if message["to"] == phone:
                    message["channel"] = channel
                    if channel == "instagram" and event_ts_ms:
                        message["ig_event_ts_ms"] = event_ts_ms
            lead["updated_at"] = now_iso()
            leads[key] = lead
            save_leads(leads)
            post_to_crm(lead)
            return replies

        # --- Pedido de humano tem prioridade em qualquer estado ------------
        if any(w in t for w in HUMAN_WORDS):
            lead["status"] = "humano"
            lead["state"] = "done"
            answer(out_text(phone, MSG_HUMANO))
            answer(out_text(
                CFG["VICTOR_WHATSAPP"],
                build_summary(lead, "Lead pediu atendimento humano"),
            ))
            return finish()

        # --- Reiniciar ------------------------------------------------------
        if any(w in t for w in RESET_WORDS):
            lead.update({
                "segment": None, "has_site": None, "volume": None,
                "state": "q1", "status": "em_qualificacao",
                "profile": None, "attempts": 0,
            })
            answer(out_text(phone, MSG_REINICIO))
            answer(out_text(phone, MSG_SAUDACAO))
            answer(out_text(phone, MSG_P1))
            return finish()

        # --- Ja terminou e escreveu de novo: recomeca o fluxo --------------
        if lead["state"] == "done":
            lead.update({
                "segment": None, "has_site": None, "volume": None,
                "state": "q1", "status": "em_qualificacao",
                "profile": None, "attempts": 0,
            })
            answer(out_text(phone, MSG_SAUDACAO))
            answer(out_text(phone, MSG_P1))
            return finish()

        # --- Pergunta de preco: responde a tabela e volta a pergunta atual --
        if any(w in t for w in PRICE_WORDS):
            answer(out_text(phone, MSG_PRECO))
            if lead["state"] == "q1":
                answer(out_text(phone, MSG_P1))
            elif lead["state"] == "q2":
                answer(out_buttons(phone, MSG_P2, BTN_P2))
            else:
                answer(out_buttons(phone, MSG_P3, BTN_P3))
            return finish()

        # --- Pergunta 1: qual e o negocio? ---------------------------------
        if lead["state"] == "q1":
            lead_msgs = [h for h in lead["history"] if h["from"] == "lead"]
            if len(lead_msgs) == 1:
                # Primeira mensagem do lead ("Oi", "Ola", "Bom dia"): o robo
                # se apresenta e faz a pergunta — NAO usa a saudacao como
                # resposta do negocio.
                answer(out_text(phone, MSG_SAUDACAO))
                answer(out_text(phone, MSG_P1))
                return finish()
            if not text or norm(text) in NO_PROFILE_WORDS or len(text) < 3:
                lead["attempts"] += 1
                if lead["attempts"] >= 2:
                    lead["state"] = "done"
                    lead["status"] = "dispensado"
                    answer(out_text(phone, MSG_DISPENSADO_SEM_PERFIL))
                else:
                    answer(out_text(phone, MSG_P1_REPETIR))
                return finish()
            if text.endswith("?"):
                lead["attempts"] += 1
                if lead["attempts"] >= 2:
                    lead["state"] = "done"
                    lead["status"] = "dispensado"
                    answer(out_text(phone, MSG_DISPENSADO_SEM_PERFIL))
                else:
                    answer(out_text(phone, MSG_SOBRE))
                    answer(out_text(phone, MSG_P1))
                return finish()
            lead["segment"] = text[:100]
            lead["state"] = "q2"
            answer(out_buttons(phone, MSG_P2, BTN_P2))
            return finish()

        # --- Pergunta 2: ja tem site? ---------------------------------------
        if lead["state"] == "q2":
            has_site = classify_site(text)
            if has_site is None:
                answer(out_text(
                    phone,
                    "So pra confirmar: voce ja tem site? Responde Sim ou Nao.",
                ))
                answer(out_buttons(phone, MSG_P2, BTN_P2))
                return finish()
            lead["has_site"] = has_site
            lead["state"] = "q3"
            answer(out_buttons(phone, MSG_P3, BTN_P3))
            return finish()

        # --- Pergunta 3: volume de mensagens --------------------------------
        if lead["state"] == "q3":
            volume = classify_volume(text)
            if volume is None:
                answer(out_text(
                    phone,
                    "Me diz em numero, mais ou menos: quantas mensagens por "
                    "dia chegam no WhatsApp do negocio? Pode ser 5, 20, 50...",
                ))
                answer(out_buttons(phone, MSG_P3, BTN_P3))
                return finish()
            lead["volume"] = volume
            status, profile = decide(lead)
            lead["status"] = status or "dispensado"
            lead["profile"] = profile
            lead["state"] = "done"
            if status == "qualificado":
                msg_fim = (
                    MSG_QUALIFICADO_IG
                    if channel == "instagram"
                    else MSG_QUALIFICADO
                )
                answer(out_text(phone, msg_fim))
                answer(out_text(
                    CFG["VICTOR_WHATSAPP"], build_summary(lead)
                ))
            else:
                answer(out_text(phone, MSG_DISPENSADO_VOLUME))
            return finish()

        return finish()


# ---------------------------------------------------------------------------
# Envio pela WhatsApp Cloud API (Meta)
# ---------------------------------------------------------------------------

def graph_post(payload):
    token = CFG["WHATSAPP_TOKEN"]
    phone_id = CFG["PHONE_NUMBER_ID"]
    if not token or not phone_id:
        log("Sem WHATSAPP_TOKEN ou PHONE_NUMBER_ID — mensagem NAO enviada.")
        return False
    url = f"https://graph.facebook.com/{CFG['GRAPH_VERSION']}/{phone_id}/messages"
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.load(resp)
        log(f"WhatsApp enviado: id={body.get('messages', [{}])[0].get('id')}")
        return True
    except urllib.error.HTTPError as exc:
        log(f"Erro da Meta ({exc.code}): {exc.read().decode('utf-8', 'replace')}")
        return False
    except Exception as exc:  # noqa: BLE001
        log(f"Erro ao enviar WhatsApp: {exc}")
        return False


def send_outbound(message):
    """Envia uma mensagem devolvida por process_incoming()."""
    if message.get("channel") == "instagram":
        return send_instagram(message)
    to = message["to"]
    template = CFG["NOTIFY_TEMPLATE"]
    # Resumo para o Victor: usa template se configurado (funciona fora da
    # janela de 24h); senao tenta texto simples.
    if to == CFG["VICTOR_WHATSAPP"] and template:
        params = re.findall(
            r"(?:Telefone: \+|Instagram: )(\S+)\nNegocio: (.*)\nTem site: (.*)\n"
            r"Mensagens/dia: (.*)\nPerfil: (.*)",
            message["text"],
        )
        if params:
            phone, segment, site, volume, profile = params[0]
            return graph_post({
                "messaging_product": "whatsapp",
                "to": to,
                "type": "template",
                "template": {
                    "name": template,
                    "language": {"code": "pt_BR"},
                    "components": [{
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": v}
                            for v in [phone, segment, site, volume, profile]
                        ],
                    }],
                },
            })
    if "buttons" in message:
        return graph_post({
            "messaging_product": "whatsapp",
            "to": to,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": message["text"]},
                "action": {"buttons": [
                    {"type": "reply", "reply": {"id": bid, "title": title}}
                    for bid, title in message["buttons"]
                ]},
            },
        })
    return graph_post({
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": message["text"]},
    })


# ---------------------------------------------------------------------------
# Envio pela Instagram Send API (Meta — Instagram Messaging API)
# ---------------------------------------------------------------------------

def ig_graph_post(payload):
    """POST no graph.facebook.com com o token da Pagina (Instagram)."""
    token = CFG["IG_PAGE_ACCESS_TOKEN"]
    if not token:
        log("Sem IG_PAGE_ACCESS_TOKEN — mensagem do Instagram NAO enviada.")
        return False
    url = f"https://graph.facebook.com/{CFG['GRAPH_VERSION']}/me/messages"
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.load(resp)
        log(f"Instagram enviado: id={body.get('message_id')}")
        return True
    except urllib.error.HTTPError as exc:
        log(f"Erro da Meta no Instagram ({exc.code}): "
            f"{exc.read().decode('utf-8', 'replace')}")
        return False
    except Exception as exc:  # noqa: BLE001
        log(f"Erro ao enviar Instagram: {exc}")
        return False


def send_instagram(message):
    """Envia uma mensagem do robo para um lead no Instagram (DM).

    Respeita a janela de 24h do Instagram: se a mensagem que gerou a
    resposta chegou ha mais de 24h, nao envia (a Meta rejeitaria).
    Botoes viram quick replies (max. 13, titulo ate 20 caracteres).
    """
    to = message["to"]
    event_ts = message.get("ig_event_ts_ms")
    if event_ts:
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        if now_ms - int(event_ts) > IG_WINDOW_MS:
            log(f"Instagram: fora da janela de 24h (IGSID {to}) — nao enviado.")
            return False
    payload = {
        "recipient": {"id": to},
        "messaging_type": "RESPONSE",
        "message": {"text": message["text"]},
    }
    if "buttons" in message:
        payload["message"]["quick_replies"] = [
            {"content_type": "text", "title": title[:20], "payload": bid}
            for bid, title in message["buttons"]
        ]
    return ig_graph_post(payload)


# ---------------------------------------------------------------------------
# Webhook (Meta Cloud API + Instagram Messaging API)
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silencioso: usamos log()
        pass

    def _send(self, code, body, ctype="text/plain"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/webhook":
            qs = parse_qs(parsed.query)
            mode = qs.get("hub.mode", [""])[0]
            token = qs.get("hub.verify_token", [""])[0]
            challenge = qs.get("hub.challenge", [""])[0]
            if mode == "subscribe" and token and token == CFG["VERIFY_TOKEN"]:
                log("Webhook verificado pela Meta.")
                self._send(200, challenge)
            else:
                self._send(403, "Token de verificacao invalido.")
            return
        self._send(
            200,
            f"Qualificador VEGS no ar. versao {APP_VERSION} "
            "(whatsapp+instagram).",
        )

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/webhook":
            self._send(404, "Nao encontrado.")
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        # Assinatura (se APP_SECRET configurado).
        secret = CFG["APP_SECRET"]
        if secret:
            sig = self.headers.get("X-Hub-Signature-256", "")
            expected = "sha256=" + hmac.new(
                secret.encode("utf-8"), raw, hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(sig, expected):
                log("Assinatura invalida — mensagem ignorada.")
                self._send(403, "Assinatura invalida.")
                return
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send(400, "JSON invalido.")
            return
        obj = body.get("object", "")
        if obj == "whatsapp":
            self._handle_whatsapp(body)
        elif obj == "instagram":
            self._handle_instagram(body)
        else:
            log(f"Webhook: objeto desconhecido ({obj!r}) — ignorado.")
        self._send(200, "EVENT_RECEIVED")

    def _handle_whatsapp(self, body):
        """Eventos do WhatsApp Cloud API (object 'whatsapp')."""
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for msg in value.get("messages", []):
                    sender = msg.get("from", "")
                    if not sender:
                        continue
                    text = None
                    if msg.get("type") == "text":
                        text = msg.get("text", {}).get("body", "")
                    elif msg.get("type") == "interactive":
                        btn = msg.get("interactive", {}).get("button_reply", {})
                        text = BUTTON_TEXT.get(btn.get("id", ""), "")
                    if text is None:
                        send_outbound(out_text(sender, MSG_SO_TEXTO))
                        continue
                    log(f"Recebido de +{sender}: {text[:120]}")
                    for outbound in process_incoming(sender, text):
                        send_outbound(outbound)

    def _handle_instagram(self, body):
        """Eventos de DM do Instagram (object 'instagram').

        Formato da Meta (Instagram Messaging API, via webhook da Pagina):
        entry[].messaging[] com sender.id (IGSID), recipient.id, timestamp
        (ms) e message {mid, text, quick_reply: {payload}, is_echo}.
        Postbacks de botoes de template chegam em "messaging_postbacks"
        ou dentro de messaging[] com chave "postback".
        """
        for entry in body.get("entry", []):
            entry_id = entry.get("id", "")
            if entry_id and entry_id != CFG["IG_USER_ID"]:
                log(f"Instagram: entry id diferente do IG_USER_ID ({entry_id}).")
            events = list(entry.get("messaging", []) or [])
            for pb in entry.get("messaging_postbacks", []) or []:
                events.append(dict(pb, postback=pb.get("postback", {})))
            for ev in events:
                sender = (ev.get("sender") or {}).get("id", "")
                if not sender or sender == CFG["IG_USER_ID"]:
                    continue
                ts_ms = ev.get("timestamp")
                text = None
                mid = None
                msg = ev.get("message") or {}
                if msg:
                    if msg.get("is_echo"):
                        continue  # mensagem enviada por nos mesmos
                    mid = msg.get("mid")
                    qr = msg.get("quick_reply") or {}
                    if qr.get("payload"):
                        text = BUTTON_TEXT.get(qr["payload"], "")
                    elif "text" in msg:
                        text = msg.get("text", "")
                elif ev.get("postback"):
                    pb = ev["postback"]
                    text = BUTTON_TEXT.get(pb.get("payload", ""), "")
                if mid:
                    with LOCK:
                        if mid in SEEN_MIDS:
                            continue  # reentrega da Meta: nao processar 2x
                        SEEN_MIDS.add(mid)
                        if len(SEEN_MIDS) > 2000:
                            SEEN_MIDS.clear()
                if text is None:
                    # Anexo, sticker, reacao etc.: o robo so atende texto.
                    send_outbound({
                        "to": sender,
                        "text": MSG_SO_TEXTO,
                        "channel": "instagram",
                        "ig_event_ts_ms": ts_ms,
                    })
                    continue
                log(f"Recebido no Instagram (IGSID {sender}): {text[:120]}")
                for outbound in process_incoming(
                    sender, text, channel="instagram", event_ts_ms=ts_ms
                ):
                    send_outbound(outbound)


def main():
    port = CFG["PORT"]
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    log(f"Qualificador VEGS no ar na porta {port} (GET / para saude).")
    log(f"Versao {APP_VERSION} (whatsapp+instagram).")
    log("Leads em: " + CFG["LEADS_FILE"])
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("Encerrando.")
        server.shutdown()


if __name__ == "__main__":
    main()
