#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Simulador do Qualificador VEGS — testa o fluxo SEM Meta e SEM WhatsApp.

Uso:
    python3 simular.py            # roda as 3 conversas de teste
    python3 simular.py <arquivo>  # roda conversas de um JSON: [{"phone": "...", "messages": [...]}]

Nao envia nada para ninguem: so imprime o que o robo responderia.
Os leads do teste vao para test-leads.json (apagado a cada execucao).
"""

import json
import os
import sys

os.environ["LEADS_FILE"] = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "test-leads.json"
)

import app  # noqa: E402  (precisa do LEADS_FILE acima antes de importar)

CENARIOS = [
    {
        "nome": "1) Lead bom — barbearia, tem site, 10-30 mensagens (QUALIFICADO)",
        "phone": "5511999990001",
        "messages": ["Oi", "Barbearia do Zé", "Sim", "umas 20 por dia"],
    },
    {
        "nome": "2) Lead sem perfil — tem site, 0-10 mensagens (DISPENSADO)",
        "phone": "5511999990002",
        "messages": ["Olá", "Loja de roupas", "Sim", "umas 5"],
    },
    {
        "nome": "3) Lead de site — sem site, 0-10 mensagens (QUALIFICADO p/ site)",
        "phone": "5511999990003",
        "messages": ["Bom dia", "Restaurante", "Não", "0 a 10"],
    },
    {
        "nome": "4) Lead que foge do roteiro — pergunta o preço e pede humano",
        "phone": "5511999990004",
        "messages": ["Oi", "Quanto custa?", "Oficina mecânica", "Não",
                     "Mais de 30", "Quero falar com uma pessoa"],
    },
    {
        "nome": "5) Lead do Instagram — DM, sem site, 10-30 mensagens (QUALIFICADO)",
        "phone": "17840000000000001",
        "channel": "instagram",
        "messages": ["Oi", "Salão de beleza", "Não", "umas 15 por dia"],
    },
]


def mostrar(outbound):
    for msg in outbound:
        alvo = "LEAD" if msg["to"] != app.CFG["VICTOR_WHATSAPP"] else "-> VICTOR"
        canal = "IG " if msg.get("channel") == "instagram" else ""
        texto = msg["text"].replace("\n", "\n      ")
        print(f"  BOT {canal}{alvo}: {texto}")
        if "buttons" in msg:
            botoes = " | ".join(t for _, t in msg["buttons"])
            print(f"      [botoes: {botoes}]")


def rodar(cenarios):
    if os.path.exists(app.CFG["LEADS_FILE"]):
        os.remove(app.CFG["LEADS_FILE"])
    for c in cenarios:
        print(f"\n=== {c['nome']} ===")
        canal = c.get("channel", "whatsapp")
        for texto in c["messages"]:
            print(f"  LEAD: {texto}")
            mostrar(app.process_incoming(c["phone"], texto, channel=canal))
    print("\n--- Resumo dos leads (test-leads.json) ---")
    for phone, lead in app.load_leads().items():
        print(f"  {phone}: canal={lead.get('channel')} status={lead['status']} "
              f"perfil={lead['profile']} segmento={lead['segment']!r} "
              f"site={lead['has_site']} volume={lead['volume']}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as f:
            rodar(json.load(f))
    else:
        rodar(CENARIOS)
