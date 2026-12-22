# Qualificador VEGS — robô próprio de WhatsApp

Robô qualificador da VEGS Solution, **só para uso interno**, no funil do
Instagram. Ele recebe quem clica no anúncio, faz 3 perguntas e só passa
adiante quem tem perfil. Não usa GPT Maker. O que a VEGS vende aos
clientes continua sendo o GPT Maker — este robô não é produto, não tem
multi-cliente nem painel de revenda.

Base: o plano da IA própria de 16/12/2026
(`../proactivity/ia-propria-plano-demo-permanente.md`).

## Como funciona

```
Instagram (Reel "site lento")
      │ clique no anúncio
      ▼
Robô qualificador (WhatsApp oficial da Meta)  ← este kit
  1. Qual é o seu negócio?
  2. Você já tem site? (Sim / Não)
  3. Quantas mensagens por dia no WhatsApp? (0-10 / 10-30 / +30)
      │ só quem tem perfil
      ▼
Resumo no WhatsApp comercial (11) 93930-5252 → Victor / Sofia atendem
```

Regra de qualificação (detalhes em `roteiro-qualificador.md`):
- **10-30 ou mais de 30 mensagens/dia** → qualificado (atendimento + site).
- **0-10 mensagens e sem site** → qualificado (site).
- **0-10 mensagens e já tem site** → dispensado com educação, sem aviso.
- **Não diz o negócio** → dispensado com educação, sem aviso.

## Arquivos do kit

| Arquivo | O que é |
|---|---|
| `app.py` | O servidor do robô (Python, sem dependências externas). Webhook da Meta, fluxo das 3 perguntas, gravação do lead e repasse. |
| `simular.py` | Testa o fluxo sem Meta e sem WhatsApp (`python3 simular.py`). |
| `roteiro-qualificador.md` | O fluxo exato, as mensagens e a tabela de decisão. |
| `teste.md` | Como testar com 2-3 conversas simuladas antes de ligar no anúncio. |
| `.env.example` | Modelo de configuração — copiar para `.env` e preencher. |
| `requirements.txt` | Vazio de propósito: só biblioteca padrão do Python. |
| `.gitignore` | Impede subir `.env` e `leads.json`. |

O fluxo é **determinístico**: as 3 perguntas são fixas. A IA por uso
(opcional, via `LLM_API_KEY`) só ajuda a entender resposta livre quando
as palavras-chave não resolvem — ela nunca inventa perguntas.

## Passo a passo para colocar no ar

### 1. Criar o app na Meta — [VICTOR]

1. Entre em [developers.facebook.com](https://developers.facebook.com) com
   a conta do Facebook da VEGS e crie um app do tipo **Negócios**.
2. Adicione o produto **WhatsApp** ao app.
3. Em **WhatsApp > Configuração da API**, copie o **ID do número de
   telefone** (`PHONE_NUMBER_ID`).

### 2. Número do robô — [VICTOR]

O robô precisa de **um número só dele**. Comece com o **número de teste
gratuito** que a Meta dá no próprio painel (não precisa comprar nada).
O número comercial (11) 93930-5252 **continua com a Sofia** (GPT Maker)
até o Victor decidir migrar — não mexa nele agora.

> Quando for usar um número próprio de verdade, o cadastro do número é
> feito no mesmo painel (WhatsApp Manager). Um número não pode estar em
> dois lugares ao mesmo tempo.

### 3. Token permanente — [VICTOR]

O token temporário do painel expira em 24h. Crie um **token permanente**:
Meta for Developers → app → **Configurações > Usuários de sistema** →
crie um usuário de sistema, dê a permissão `whatsapp_business_messaging`
e gere o token. É esse valor que vai em `WHATSAPP_TOKEN` no `.env`.

### 4. Configurar o `.env`

```bash
cp .env.example .env
# edite o .env com: VERIFY_TOKEN (invente uma frase secreta),
# WHATSAPP_TOKEN, PHONE_NUMBER_ID e APP_SECRET (opcional, recomendado)
```

Nunca mande o token por chat e nunca suba o `.env` no Git.

### 5. Subir o servidor — [VICTOR]

O servidor precisa estar no ar 24h com uma URL pública HTTPS. Opções
gratuitas para começar:

- **Render** (plano free): crie um Web Service a partir desta pasta,
  comando de início `python3 app.py`, variável `PORT` automática.
- **Railway** (free trial): mesmo esquema.
- Qualquer VPS que o Victor já tenha também serve.

Teste local antes:

```bash
python3 app.py
# abre http://127.0.0.1:5000/ → "Qualificador VEGS no ar."
```

### 6. Cadastrar o webhook na Meta — [VICTOR]

No painel do WhatsApp, em **Configuração do webhook**:

- URL de callback: `https://SEU-SERVIDOR/webhook`
- Token de verificação: o mesmo `VERIFY_TOKEN` do `.env`
- Assine o campo **`messages`** (e só ele).

A Meta vai chamar a URL com o `hub.challenge` — o servidor responde
sozinho. Se der erro, veja "Problemas comuns" abaixo.

### 7. Template do resumo (recomendado) — [VICTOR]

O resumo do lead vai para o WhatsApp comercial (11) 93930-5252. Fora da
janela de 24h, texto simples é bloqueado pela Meta. Por isso, crie um
template de **utilidade** no WhatsApp Manager, ex. nome `resumo_lead`,
idioma `pt_BR`, corpo:

```
Lead qualificado — VEGS
Telefone: +{{1}}
Negócio: {{2}}
Tem site: {{3}}
Mensagens/dia: {{4}}
Perfil: {{5}}
```

Depois coloque `NOTIFY_TEMPLATE=resumo_lead` no `.env`. Sem template,
o robô tenta texto simples (funciona durante os testes, quando há
conversa recente).

### 8. Apontar o anúncio para o robô — [VICTOR]

No próximo impulso, o CTA do anúncio deve levar para **o número do
robô** (link `wa.me/<numero-do-robo>` ou anúncio de clique para
WhatsApp com esse número). O impulso atual do Reel 02 continua indo
para o número comercial — não mexa nele no meio do teste.

### 9. Testar — ver `teste.md`

Rode `python3 simular.py` e faça as 3 conversas reais no celular antes
de ligar o anúncio no robô.

## O que só o Victor pode fazer

- [ ] Conta e app na Meta (passo 1)
- [ ] Número do robô — começar com o de teste (passo 2)
- [ ] Token permanente (passo 3)
- [ ] Preencher o `.env` (passo 4)
- [ ] Hospedagem do servidor (passo 5)
- [ ] Cadastrar o webhook (passo 6)
- [ ] Criar e aprovar o template `resumo_lead` (passo 7)
- [ ] Apontar o próximo impulso para o número do robô (passo 8)

**Já pronto neste kit:** o servidor, o fluxo das 3 perguntas, as
mensagens, a gravação dos leads e o repasse — tudo testado (ver
`teste.md`).

## Custos (o que já foi verificado no plano de 16/12)

| Item | Custo |
|---|---|
| WhatsApp oficial — mensagem de utilidade | **R$ 0,035** por mensagem |
| WhatsApp oficial — 1.000 mensagens/mês | **grátis** por número |
| IA por uso (só quando a regra não resolve) | centavos por conversa; sem chave, custo zero |
| Hospedagem (Render/Railway, plano free) | **R$ 0** para começar |
| GPT Maker | **não usa** — é o custo que este robô evita |

Teto da prova (do plano): **US$ 60/mês**. Para medir o custo real por
lead qualificado, conte quantos leads o `leads.json` registra no mês e
divida pelo gasto — não chute preço antes de medir.

## Problemas comuns

- **Webhook não verifica:** o `VERIFY_TOKEN` do `.env` tem que ser
  idêntico ao digitado no painel da Meta. E a URL tem que ser HTTPS.
- **Mensagem não chega no lead:** confira `PHONE_NUMBER_ID` e
  `WHATSAPP_TOKEN` (o temporário expira em 24h — use o permanente).
- **Resumo não chega no Victor:** fora da janela de 24h, só template
  funciona — crie o `resumo_lead` (passo 7).
- **Robô respondeu errado:** veja o histórico do lead em `leads.json`
  e confira o roteiro. O fluxo é fixo — erro de resposta é erro de
  regra, não da IA.
- **"Assinatura inválida" no log:** o `APP_SECRET` do `.env` está
  diferente do app. Corrija ou apague o campo para desativar a
  verificação.

## Próximos passos (opcional, depois que estiver no ar)

1. **Ligar ao CRM:** preencha `CRM_WEBHOOK_URL` no `.env` com a URL de
   entrada do CRM — cada lead passa a ser enviado em JSON.
2. **Migrar o número comercial:** só quando o Victor decidir — aí o
   robô assume o (11) 93930-5252 e a Sofia sai de cena.
3. **Medir:** depois de 1 semana, contar em `leads.json` quantos
   qualificados por real gasto no impulso e decidir o valor diário.
