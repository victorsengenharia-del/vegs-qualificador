# Roteiro do qualificador — VEGS Solution (robô próprio)

Robô de WhatsApp da VEGS para uso interno. Ele atende quem vem do anúncio
do Instagram (Reel "site demora 13 segundos") e só passa adiante quem tem
perfil. Não usa GPT Maker. Fluxo fixo, em `app.py`.

## Origem do lead

Anúncio no Instagram → CTA para o WhatsApp do robô (número próprio, ver
README — **não** é o número comercial (11) 93930-5252, que continua com a
Sofia até o Victor decidir migrar).

## Fluxo — 3 perguntas, uma de cada vez

```
Lead manda "Oi"        → Saudação + Pergunta 1
Pergunta 1: negócio    → Pergunta 2 (botões Sim / Não)
Pergunta 2: tem site?  → Pergunta 3 (botões 0-10 / 10-30 / Mais de 30)
Pergunta 3: volume     → DECISÃO (tabela abaixo)
```

O robô nunca faz 2 perguntas juntas e nunca pula pergunta. Se o lead parar
no meio, o robô retoma da pergunta onde parou quando ele voltar a escrever.

## Mensagens exatas

**Saudação**
> Opa! Aqui é o assistente da VEGS Solution. Vi que você veio pelo nosso vídeo sobre site lento. Vou te fazer 3 perguntas rapidinhas pra entender seu negócio, beleza?

**Pergunta 1 — negócio**
> Primeiro: qual é o seu negócio? Pode escrever como quiser — por exemplo: salão, loja de roupas, restaurante, oficina...

**Pergunta 2 — site (com botões Sim / Não)**
> Você já tem site?

**Pergunta 3 — volume (com botões 0 a 10 / 10 a 30 / Mais de 30)**
> Última: quantas mensagens você recebe por dia no WhatsApp do negócio?

**Lead qualificado**
> Fechado! Pelo que você me contou, a gente consegue te ajudar. Já passei seus dados pra equipe da VEGS e alguém vai te chamar aqui no WhatsApp ainda hoje. Valeu!

**Dispensado — volume baixo (tem site, 0 a 10 mensagens)**
> Entendi. Com esse volume de mensagens, o atendimento com IA ainda não faria diferença pra você agora. Mas quando o movimento crescer, chama a gente aqui. Valeu!

**Dispensado — sem perfil (não diz o negócio após 2 tentativas)**
> Sem problema! Quando quiser um site novo ou atendimento com IA pro seu negócio, é só chamar aqui. Valeu!

**Pediu humano**
> Claro, vou chamar uma pessoa da VEGS pra falar com você. Só um instante.

**Perguntou o preço (em qualquer pergunta)**
> Nosso preço é fechado: R$ 1.500 de instalação + R$ 800 por mês. O site novo é gratuito — você só paga o domínio e a hospedagem (uns R$ 200 a R$ 300).
> (e volta para a pergunta onde estava)

**Perguntou o que a VEGS faz**
> A VEGS cria um site novo e rápido pro seu negócio e atende seus clientes no WhatsApp com IA, 24h por dia.
> (e volta para a pergunta 1)

**Reiniciar** ("reiniciar", "recomeçar")
> Beleza, vamos recomeçar. (+ saudação e pergunta 1)

## Tabela de decisão (regra fixa)

| Negócio | Tem site? | Mensagens/dia | Resultado |
|---|---|---|---|
| Informado | tanto faz | 10 a 30 | **QUALIFICADO — atendimento + site** |
| Informado | tanto faz | Mais de 30 | **QUALIFICADO — atendimento + site** |
| Informado | Não | 0 a 10 | **QUALIFICADO — site** |
| Informado | Sim | 0 a 10 | Dispensado (volume baixo) |
| Não informou (2 tentativas) | — | — | Dispensado (sem perfil) |

## O que o Victor recebe (resumo no WhatsApp comercial)

Só lead qualificado (ou que pediu humano) gera aviso. O robô manda para o
(11) 93930-5252:

> Lead qualificado — VEGS
> Telefone: +5511999998888
> Negócio: Barbearia do Zé
> Tem site: Sim
> Mensagens/dia: 10-30
> Perfil: atendimento+site
> Origem: Instagram (Reel site lento)

Lead dispensado **não** gera aviso — ele só fica gravado em `leads.json`.

## Também no Instagram (DM do @vegssolution)

O mesmo fluxo, com duas diferenças:

- Os botões chegam como **respostas rápidas** (Sim / Não, 0 a 10 / 10 a
  30 / Mais de 30) e o toque volta como `quick_reply` no webhook.
- O resumo do qualificado troca a linha do contato e a origem:

> Lead qualificado — VEGS
> Instagram: 17840000000000001
> Negócio: Salão de beleza
> Tem site: Não
> Mensagens/dia: 10-30
> Perfil: atendimento+site
> Origem: Instagram DM (@vegssolution)

O número depois de "Instagram:" é o IGSID — o robô não tem o telefone
de quem chamou na DM, então o Victor responde na conversa do
@vegssolution. E a mensagem de encerramento muda para "alguém vai te
chamar aqui no Instagram ainda hoje".

Vale a **janela de 24h** do Instagram: o robô só responde quem mandou
mensagem nas últimas 24h; fora dela, ele não envia nada e registra no
log. O resumo para o Victor continua indo pelo WhatsApp.

## Regras duras (nunca quebrar)

1. **Preço é só o da tabela:** R$ 1.500 de instalação + R$ 800/mês. O site
   novo é gratuito; domínio + hospedagem ficam por conta do cliente
   (~R$ 200 a R$ 300). Nunca inventar outro valor, desconto ou condição.
2. **Nunca prometer o que a VEGS não faz** (ex.: não prometer prazo de
   entrega, não prometer resultado de vendas, não prometer que o robô faz
   ligação).
3. **Fora do roteiro → humano.** Se o lead pedir atendente, reclamar, ou
   escrever algo que o robô não entende 2 vezes seguidas, o robô passa
   para uma pessoa e avisa o Victor.
4. **Sem insistência.** Dispensado é dispensado: o robô não manda
   "e aí, mudou de ideia?" depois.

## O que fica gravado

Cada lead vai para `leads.json`: telefone, data/hora, as 3 respostas,
status (qualificado / dispensado / humano), perfil e o histórico da
conversa. Se `CRM_WEBHOOK_URL` estiver configurado no `.env`, o lead
também é enviado ao CRM via POST em JSON.
