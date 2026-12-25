# Teste do qualificador — antes de ligar no anúncio

Teste em 3 etapas. As duas primeiras não gastam nada e não precisam de
conta na Meta. Só a terceira usa o número de teste.

## Etapa 1 — Simulação no computador (2 min)

Roda as 4 conversas prontas e mostra o que o robô responderia:

```bash
cd vegs-qualificador-robo-proprio
python3 simular.py
```

Resultado esperado:

| Cenário | Esperado |
|---|---|
| 1) Barbearia, tem site, ~20 msg/dia | QUALIFICADO (atendimento+site) + resumo para o Victor |
| 2) Loja, tem site, ~5 msg/dia | DISPENSADO (volume baixo), sem aviso ao Victor |
| 3) Restaurante, sem site, 0 a 10 | QUALIFICADO (site) + resumo para o Victor |
| 4) Oficina, pergunta o preço, 30+, pede humano | Preço da tabela, QUALIFICADO, depois repasse humano + aviso ao Victor |

Exemplo da conversa 1 (transcrição completa):

```
LEAD: Oi
BOT:  Opa! Aqui é o assistente da VEGS Solution. Vi que você veio pelo
      nosso vídeo sobre site lento. Vou te fazer 3 perguntas rapidinhas
      pra entender seu negócio, beleza?
      Primeiro: qual é o seu negócio? ...
LEAD: Barbearia do Zé
BOT:  Você já tem site? [Sim | Não]
LEAD: Sim
BOT:  Última: quantas mensagens você recebe por dia no WhatsApp do negócio?
      [0 a 10 | 10 a 30 | Mais de 30]
LEAD: umas 20 por dia
BOT:  Fechado! Pelo que você me contou, a gente consegue te ajudar. Já
      passei seus dados pra equipe da VEGS e alguém vai te chamar aqui
      no WhatsApp ainda hoje. Valeu!
BOT -> VICTOR: Lead qualificado — VEGS / Telefone: +... / Negócio:
      Barbearia do Zé / Tem site: Sim / Mensagens/dia: 10-30 /
      Perfil: atendimento+site / Origem: Instagram (Reel site lento)
```

Os leads do teste ficam em `test-leads.json` (apagado a cada execução).
Para testar outras falas, crie um JSON `[{"phone": "...", "messages": [...]}]`
e rode `python3 simular.py seu-arquivo.json`.

## Etapa 2 — Webhook local (5 min)

Sobe o servidor na sua máquina e finge ser a Meta:

```bash
VERIFY_TOKEN=teste123 LEADS_FILE=/tmp/teste-leads.json PORT=5001 python3 app.py
```

Em outro terminal:

```bash
# Saúde
curl http://127.0.0.1:5001/

# Verificação do webhook (a Meta faz igual na hora de cadastrar)
curl "http://127.0.0.1:5001/webhook?hub.mode=subscribe&hub.verify_token=teste123&hub.challenge=12345"
# Esperado: 12345

# Mensagem de texto chegando (formato da Meta)
curl -X POST http://127.0.0.1:5001/webhook -H "Content-Type: application/json" -d \
'{"entry":[{"changes":[{"value":{"messages":[{"from":"5511999990001","type":"text","text":{"body":"Oi"}}]}}]}]}'
# Esperado: HTTP 200. Sem token, o log mostra "mensagem NAO enviada" — normal.
```

Confira em `/tmp/teste-leads.json` se o lead foi gravado com
`state: q1` e o histórico da conversa.

## Etapa 2b — Webhook do Instagram (local, 5 min)

Com o servidor ainda no ar, finja ser a Meta no Instagram:

```bash
# DM chegando (formato da Meta: object "instagram", messaging[])
curl -X POST http://127.0.0.1:5001/webhook -H "Content-Type: application/json" -d \
'{"object":"instagram","entry":[{"id":"17841410092414937","time":1766680000000,"messaging":[{"sender":{"id":"17840000000000001"},"recipient":{"id":"17841410092414937"},"timestamp":1766680000000,"message":{"mid":"ig-msg-1","text":"Oi"}}]}]}'
# Esperado: HTTP 200. Sem IG_PAGE_ACCESS_TOKEN, o log mostra
# "mensagem do Instagram NAO enviada" — normal. O lead fica gravado
# em /tmp/teste-leads.json com channel "instagram" e state q1.

# Toque numa resposta rápida (o payload volta em quick_reply)
curl -X POST http://127.0.0.1:5001/webhook -H "Content-Type: application/json" -d \
'{"object":"instagram","entry":[{"id":"17841410092414937","time":1766680001000,"messaging":[{"sender":{"id":"17840000000000001"},"recipient":{"id":"17841410092414937"},"timestamp":1766680001000,"message":{"mid":"ig-msg-2","text":"Sim","quick_reply":{"payload":"site_sim"}}}]}]}'
# Esperado: HTTP 200; o fluxo avança para a pergunta 3.

# Eco (mensagem enviada pelo próprio robô) é ignorado — não gera loop
curl -X POST http://127.0.0.1:5001/webhook -H "Content-Type: application/json" -d \
'{"object":"instagram","entry":[{"id":"17841410092414937","time":1766680002000,"messaging":[{"sender":{"id":"17841410092414937"},"recipient":{"id":"17840000000000001"},"timestamp":1766680002000,"message":{"mid":"ig-msg-3","text":"Você já tem site?","is_echo":true}}]}]}'
# Esperado: HTTP 200 e nenhum lead novo no arquivo.

# Fora da janela de 24h: evento com timestamp de 2 dias atrás
curl -X POST http://127.0.0.1:5001/webhook -H "Content-Type: application/json" -d \
'{"object":"instagram","entry":[{"id":"17841410092414937","time":1766500000000,"messaging":[{"sender":{"id":"17840000000000002"},"recipient":{"id":"17841410092414937"},"timestamp":1766500000000,"message":{"mid":"ig-msg-4","text":"Oi"}}]}]}'
# Esperado: HTTP 200 e o log "fora da janela de 24h — nao enviado".
```

Os timestamps acima são de exemplo — use a hora atual em milissegundos
(`date +%s%3N`) para os dois primeiros testes.

## Etapa 3 — Teste real com o número de teste da Meta (antes do anúncio)

1. No Meta for Developers, no produto WhatsApp, use o **número de teste**
   gratuito e adicione o seu celular como destinatário de teste.
2. Configure o webhook com a URL pública do servidor (ver README).
3. Do seu celular, mande "Oi" para o número de teste e faça as 3
   conversas da Etapa 1 de verdade:
   - uma como lead bom (barbearia, 20 msg/dia),
   - uma como lead sem perfil (tem site, 5 msg/dia),
   - uma pedindo humano no meio.
4. Confira: as respostas chegaram certas? O resumo do qualificado chegou
   no WhatsApp comercial (11) 93930-5252? O dispensado **não** gerou aviso?

## Etapa 3b — Teste real no Instagram (depois do passo 6b do README)

1. Com o Instagram ligado (passo 6b), do **seu** Instagram, mande "Oi"
   na DM do @vegssolution e faça as 3 perguntas: responda o negócio,
   toque em Não/Sim e escolha o volume.
2. Confira: as respostas chegaram certas na DM? O resumo do qualificado
   chegou no WhatsApp comercial (11) 93930-5252 com "Instagram: <id>"?
3. Se a DM não chegar no robô: veja o passo 6b — conta ligada à Página,
   webhook do objeto `instagram` assinado e, se o app está em modo de
   desenvolvimento, o seu Instagram como testador.

## Checklist de aceite (só ligue o anúncio depois de tudo OK)

- [ ] Etapa 1: os 4 cenários batem com a tabela acima.
- [ ] Etapa 2: verificação do webhook devolve o challenge; POST retorna 200.
- [ ] Etapa 2b: DM do Instagram simulada grava o lead com channel
      "instagram"; eco é ignorado; fora da janela de 24h não envia.
- [ ] Etapa 3: as 3 conversas reais funcionaram no celular.
- [ ] Etapa 3b: a conversa real na DM do @vegssolution funcionou e o
      resumo chegou no (11) 93930-5252.
- [ ] O resumo do lead qualificado chegou no (11) 93930-5252.
- [ ] O lead dispensado não gerou aviso.
- [ ] `leads.json` está registrando os leads (não apague o arquivo em produção).

## Limpar os testes

```bash
rm -f test-leads.json /tmp/teste-leads.json
```

Em produção, não apague `leads.json` — é o registro dos leads.
