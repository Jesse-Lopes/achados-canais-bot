# Robô dos 10 canais + páginas do Facebook

## O que ele faz sozinho
| Quando (Brasília) | O quê |
|---|---|
| **A cada 30 min, 24h** | Em cada um dos 10 canais do Telegram, publica 1 achado novo buscado na **API de afiliados da Shopee**: foto, nome, "De / POR", link com Sub ID `<nicho>` + `telegram`, botão "🛒 Ver oferta" e fala da persona. Das 22h às 8h a mensagem vai em silêncio (sem notificação), para ninguém sair do canal. |
| 05h, 11h, 17h, 20h | **Agenda no Facebook**, na página de cada nicho, o achado mais recente daquele canal para **06h, 12h, 18h e 21h**: post simples com nome, preço, link (Sub ID `<nicho>` + `facebook`), link do grupo VIP do WhatsApp e hashtags do nicho. São 4 posts por dia por página. |
| 08h05 / 22h05 | Bom dia e boa noite da persona. |

**Como escolhe o achado:** faz rodízio entre as palavras-chave do nicho (`kws` e `itens` em `_engine/nichos.py`). Alterna entre "mais vendidos" e "maior comissão", pega só nota ≥ 4,5 e ≥ 30 vendas e prioriza desconto de 10% ou mais. Nunca repete os últimos 400 itens do canal (`historico/<nicho>.json`). Bloqueia réplicas e, no futebol, nomes de clubes e jogadores.
Sem as credenciais da Shopee, ele usa as filas `filas/<nicho>.csv` como reserva.

## Configurar (uma vez)
1. **Bot do Telegram:** no @BotFather, `/newbot` e guarde o token. Adicione o bot como **administrador** nos 10 canais, com "Publicar mensagens". Barbeiro e Papelaria são privados; o robô já usa o ID numérico deles.
2. **Shopee:** em affiliate.shopee.com.br > **Open API**, solicite o acesso e copie o **AppID** e a **Secret**.
3. **Facebook:** siga as instruções no topo de `fb_tokens.py` e rode `python fb_tokens.py`. Ele gera `fb_pages.json` com id e token de cada página. Rode de novo sempre que criar mais páginas de nicho.
4. **GitHub:** crie o repositório **público** `achados-canais-bot` e envie esta pasta inteira, incluindo `.github/`. Em repositório público os minutos do Actions são ilimitados, e as chaves ficam em Secrets, não no código.
5. Em Settings > Secrets and variables > Actions, crie:
   - `TELEGRAM_BOT_TOKEN`
   - `SHOPEE_APP_ID`
   - `SHOPEE_SECRET`
   - `FB_PAGES` (conteúdo de `fb_pages.json`)
6. Em Actions > "Postar nos 10 canais e páginas" > **Run workflow**: teste com `ofertas` e depois com `facebook`.

## Teste local (sem postar nada)
```
pip install requests
$env:SHOPEE_APP_ID="..."; $env:SHOPEE_SECRET="..."      # PowerShell
python bot_canais.py --modo ofertas --dry-run --so futebol
python bot_canais.py --modo facebook --dry-run
```

## Ajustes rápidos
- Horários do Facebook: `SLOTS_FB` em `bot_canais.py` e o cron `0 8,14,20,23` em `.github/workflows/postar.yml` (1 h antes de cada horário).
- Filtro de qualidade: `NOTA_MIN` e `VENDAS_MIN` em `bot_canais.py`.
- Palavras-chave e hashtags: `_engine/nichos.py`, depois `python gera_robo.py` (dentro de `_engine`).
- Para pausar a madrugada em vez de postar em silêncio: troque o cron `0,30 * * * *` por `0,30 9-23,0-1 * * *`.
- O GitHub pode atrasar o cron de 5 a 15 minutos em horários de pico. É normal.
