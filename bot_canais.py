"""Robô dos 10 canais Achados em Oferta (Telegram + páginas do Facebook).

Modos (um por execução):
  --modo ofertas    a cada 30 min: para cada canal, busca um achado novo na API de afiliados da Shopee
                    (palavras-chave do nicho, mais vendidos, nota boa, sem repetir), gera o link de afiliado
                    com Sub ID <nicho>/telegram e publica no canal. Sem credenciais da Shopee, usa filas/<slug>.csv.
  --modo facebook   4x por dia: pega o achado mais recente de cada canal que ainda não foi ao Facebook e
                    AGENDA um post simples (texto + link + hashtags) na página do nicho, no próximo horário
                    (06h, 12h, 18h ou 21h de Brasília). Link com Sub ID <nicho>/facebook.
  --modo bom_dia | boa_noite   mensagem da persona.

Variáveis de ambiente (GitHub Secrets):
  TELEGRAM_BOT_TOKEN   token do @BotFather (bot admin dos 10 canais)
  SHOPEE_APP_ID, SHOPEE_SECRET   credenciais da Open API de afiliados da Shopee
  FB_PAGES             JSON {"futebol": {"id": "...", "token": "..."}, ...} gerado por fb_tokens.py

Teste local:  python bot_canais.py --modo ofertas --dry-run [--so futebol]
              python bot_canais.py --modo facebook --dry-run
"""
from __future__ import annotations

import argparse, csv, html, json, os, random, re, sys
import urllib.parse as up
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from shopee import MAIOR_COMISSAO, MAIS_VENDIDOS, Shopee, para_item

BASE = Path(__file__).resolve().parent
STATE = BASE / "state.json"
HIST = BASE / "historico"
BRT = timezone(timedelta(hours=-3))
LINKS_OK = ("https://s.shopee.com.br/", "https://shope.ee/", "https://meli.la/", "https://mercadolivre.com/sec/")
ABERTURAS = ["ACHADO DO DIA", "OLHA ESSE PREÇO", "CORRE QUE ACABA", "SEPAREI PRA VOCÊS", "OFERTA CONFERIDA", "TÁ BARATINHO"]
SLOTS_FB = [6, 12, 18, 21]          # horários dos posts no Facebook (Brasília)
NOTA_MIN, VENDAS_MIN = 4.5, 30      # filtro de qualidade dos achados da API
SEM_REPETIR = 400                   # quantos itens recentes por canal nunca repetem


# ---------- histórico ----------
def hist_ler(slug: str) -> list[dict]:
    p = HIST / f"{slug}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def hist_salvar(slug: str, h: list[dict]) -> None:
    HIST.mkdir(exist_ok=True)
    (HIST / f"{slug}.json").write_text(json.dumps(h[-SEM_REPETIR:], ensure_ascii=False, indent=0), encoding="utf-8")


# ---------- escolha do achado ----------
def bloqueado(c: dict, nome: str) -> bool:
    n = nome.lower()
    return any(b in n for b in c.get("bloqueio", []))


def achado_shopee(sp: Shopee, c: dict, state: dict, hist: list[dict]) -> dict | None:
    """Tenta até 4 palavras-chave do nicho (em rodízio) e devolve o melhor item ainda não postado."""
    vistos = {h.get("item_id") for h in hist}
    termos = c.get("kws", []) + c.get("itens", [])
    if not termos:
        return None
    k0 = state.get(f"kw_{c['slug']}", 0)
    for t in range(4):
        termo = termos[(k0 + t) % len(termos)]
        ordem = MAIS_VENDIDOS if (k0 + t) % 3 else MAIOR_COMISSAO
        try:
            nos = sp.buscar(termo, ordem=ordem, pagina=random.randint(1, 3), limite=30)
        except Exception as e:
            print(f"[{c['slug']}] Shopee erro em '{termo}': {e}")
            continue
        cands = [para_item(n) for n in nos]
        cands = [i for i in cands if i["item_id"] not in vistos and i["nome"] and i["url_produto"]
                 and i["nota"] >= NOTA_MIN and i["vendas"] >= VENDAS_MIN and not bloqueado(c, i["nome"])]
        if cands:
            # prioriza desconto, depois vendas e comissão
            cands.sort(key=lambda i: (i["desconto"] >= 10, i["vendas"] * (1 + i["comissao"])), reverse=True)
            it = random.choice(cands[:3])
            it["termo"] = termo
            state[f"kw_{c['slug']}"] = k0 + t + 1
            return it
    state[f"kw_{c['slug']}"] = k0 + 4
    return None


def achado_fila(c: dict, state: dict) -> dict | None:
    p = BASE / "filas" / f"{c['slug']}.csv"
    if not p.exists():
        return None
    with p.open(encoding="utf-8-sig", newline="") as f:
        fila = [r for r in csv.DictReader(f) if (r.get("link") or "").strip().startswith(LINKS_OK)
                and not bloqueado(c, r.get("nome", ""))]
    if not fila:
        return None
    pos = state.get(c["slug"], 0) % len(fila)
    state[c["slug"]] = pos + 1
    it = dict(fila[pos])
    it["item_id"] = "csv:" + it["link"].strip()
    it["url_produto"] = ""
    return it


# ---------- textos ----------
PRECO_OK = re.compile(r"^\d{1,3}(\.\d{3})*,\d{2}$")  # só preço exato, ex.: 1.299,90 (nada de "1,3mil")


def linhas_preco(it: dict, esc=html.escape, html_ok=True) -> list[str]:
    out = []
    de, por = (it.get("preco_de") or "").strip(), (it.get("preco") or "").strip()
    if not PRECO_OK.match(por):
        de, por = "", ""
        out.append("💰 Confira o preço atualizado no link")
    elif not PRECO_OK.match(de):
        de = ""
    if de and por:
        out.append(f"De: <s>R$ {esc(de)}</s>" if html_ok else f"De R$ {de}")
    if por:
        out.append(f"<b>POR: R$ {esc(por)}</b> ✅" if html_ok else f"Por R$ {por} ✅")
    if (it.get("cupom") or "").strip():
        out.append(f"🎟️ Use o cupom <b>{esc(it['cupom'].strip())}</b>" if html_ok else f"🎟️ Cupom: {it['cupom'].strip()}")
    return out


LINKS_CURTOS = ("https://s.shopee.com.br/", "https://meli.la/")
NOME_MAX = 80


def nome_curto(nome: str) -> str:
    """Título da Shopee vem cheio de palavras-chave; corta em palavra inteira."""
    nome = " ".join(nome.split())
    if len(nome) <= NOME_MAX:
        return nome
    return nome[:NOME_MAX + 1].rsplit(" ", 1)[0].rstrip(" ,-|/+(") + "..."


def cupom_canal(c: dict, it: dict) -> tuple[str, str]:
    """(link de afiliado da página de cupons, destaque vigente). Destaque vencido some sozinho."""
    p = BASE / "cupons.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:  # cupom nunca derruba a oferta
        print(f"cupons.json ignorado: {e}"); return "", ""
    agora = datetime.now(BRT).strftime("%Y-%m-%dT%H:%M")
    por = (it.get("preco") or "").strip()
    valor = float(por.replace(".", "").replace(",", ".")) if PRECO_OK.match(por) else 0
    vale = [x for x in d.get("destaques", []) if x.get("de", "") <= agora <= x.get("ate", "") and valor >= x.get("minimo", 0)]
    vale.sort(key=lambda x: x.get("minimo", 0), reverse=True)
    return d.get("links", {}).get(c["slug"], ""), vale[0]["texto"] if vale else ""


def legenda_tg(c: dict, it: dict, link: str) -> str:
    linhas = [f"<b>{random.choice(ABERTURAS)}</b> {c['emoji']}", "", html.escape(nome_curto(it["nome"])), ""]
    linhas += linhas_preco(it)
    lk = html.escape(link)
    compra = f"🛒 Compre aqui: {lk}" if link.startswith(LINKS_CURTOS) else f'🛒 <a href="{lk}"><b>Compre aqui na Shopee</b></a>'
    cupom, destaque = cupom_canal(c, it)
    linhas.append("")
    if cupom:
        linhas.append(f"🎟️ Cupom {html.escape(destaque)}: {cupom}" if destaque else f"🎟️ Cupons do dia: {cupom}")
    linhas += [compra, "",
               f"<i>{html.escape(random.choice(c['falas']))}</i>", "<i>Preço e estoque podem mudar a qualquer momento.</i>"]
    return "\n".join(linhas)


def texto_fb(c: dict, it: dict, link: str) -> str:
    linhas = [f"{c['emoji']} {it['nome']}", ""] + linhas_preco(it, esc=str, html_ok=False)
    linhas += ["", f"🛒 Compre aqui: {link}"]
    if c.get("tg_link"):
        linhas.append(f"📲 Mais achados todo dia no canal grátis do Telegram: {c['tg_link']}")
    linhas += ["", "Preço e estoque podem mudar. Link de afiliado: você paga o mesmo preço.", "", c.get("hashtags", "")]
    return "\n".join(linhas).strip()


# ---------- APIs ----------
def tg(token: str, metodo: str, **dados):
    r = requests.post(f"https://api.telegram.org/bot{token}/{metodo}", json=dados, timeout=30)
    if not r.ok:
        raise RuntimeError(f"{metodo}: {r.status_code} {r.text[:300]}")
    return r.json()


def fb_post(page: dict, msg: str, link: str, quando: datetime | None) -> str:
    dados = {"message": msg, "link": link, "access_token": page["token"]}
    if quando:
        dados.update(published="false", scheduled_publish_time=str(int(quando.timestamp())))
    r = requests.post(f"https://graph.facebook.com/v21.0/{page['id']}/feed", data=dados, timeout=30)
    if not r.ok:
        raise RuntimeError(f"facebook: {r.status_code} {r.text[:300]}")
    return r.json().get("id", "")


# ---------- modos ----------
def modo_ofertas(canais, state, a) -> None:
    """A cada execução (de hora em hora): 1 achado em cada canal do Telegram e o MESMO achado na página do Facebook."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    pages = {} if a.sem_facebook else json.loads(os.environ.get("FB_PAGES") or "{}")
    sp = Shopee()
    print("Fonte:", "API Shopee" if sp.ok else "filas CSV (sem SHOPEE_APP_ID/SHOPEE_SECRET)")
    hora = datetime.now(BRT).hour
    silencioso = hora >= 22 or hora < 8
    for c in canais:
        if a.so and c["slug"] != a.so:
            continue
        hist = hist_ler(c["slug"])
        it = achado_shopee(sp, c, state, hist) if sp.ok else None
        if not it:
            it = achado_fila(c, state)
        if not it:
            print(f"[{c['slug']}] nenhum achado disponível"); continue
        link = (it.get("link") or "").strip()
        if it.get("url_produto") and sp.ok:
            try:
                link = sp.link_curto(it["url_produto"], [c["slug"], "telegram"])
            except Exception as e:
                print(f"[{c['slug']}] erro no link curto: {e}"); continue
        cap = legenda_tg(c, it, link)
        print(f"[{c['slug']}] {it['nome'][:70]} | R$ {it.get('preco')} | {link}")
        if a.dry_run:
            print(cap + "\n")
            continue
        cupom, _ = cupom_canal(c, it)
        teclado = [[{"text": "🛒 Ver oferta", "url": link}]]
        if cupom:
            teclado[0].append({"text": "🎟️ Pegar cupom", "url": cupom})
        if c.get("tg_link"):  # convite espontâneo: o próprio membro indica o canal
            teclado.append([{"text": "📲 Indicar o canal a um amigo", "url": "https://t.me/share/url?" + up.urlencode(
                {"url": c["tg_link"], "text": f"Olha esse canal grátis de ofertas de {c['titulo']}"}, quote_via=up.quote)}])
        botao = {"inline_keyboard": teclado}
        try:
            if (it.get("imagem") or "").startswith("http"):
                tg(token, "sendPhoto", chat_id=c["chat_id"], photo=it["imagem"], caption=cap, parse_mode="HTML",
                   reply_markup=botao, disable_notification=silencioso)
            else:
                tg(token, "sendMessage", chat_id=c["chat_id"], text=cap, parse_mode="HTML", reply_markup=botao,
                   link_preview_options={"url": link, "prefer_large_media": True, "show_above_text": True},
                   disable_notification=silencioso)
        except Exception as e:  # um canal com erro não derruba os outros
            print(f"[{c['slug']}] ERRO Telegram {e}"); continue
        h = {"ts": datetime.now(BRT).isoformat(timespec="minutes"), "item_id": it["item_id"],
             "nome": it["nome"], "preco": it.get("preco", ""), "preco_de": it.get("preco_de", ""),
             "cupom": it.get("cupom", ""), "imagem": it.get("imagem", ""), "link_tg": link,
             "url_produto": it.get("url_produto", ""), "fb": False}
        page = pages.get(c["slug"])
        if page:  # mesmo achado na página do Facebook, publicado na hora
            link_fb = link
            if it.get("url_produto") and sp.ok:
                try:
                    link_fb = sp.link_curto(it["url_produto"], [c["slug"], "facebook"])
                except Exception as e:
                    print(f"[{c['slug']}] erro no link curto do Facebook, usando o do Telegram: {e}")
            try:
                pid = fb_post(page, texto_fb(c, h, link_fb), link_fb, None)
                h["fb"] = h["ts"]
                print(f"[{c['slug']}] Facebook ok ({pid})")
            except Exception as e:
                print(f"[{c['slug']}] ERRO Facebook {e}")
        hist.append(h)
        hist_salvar(c["slug"], hist)


def proximo_slot(agora: datetime) -> datetime:
    for h in SLOTS_FB:
        s = agora.replace(hour=h, minute=0, second=0, microsecond=0)
        if s > agora + timedelta(minutes=11):
            return s
    return (agora + timedelta(days=1)).replace(hour=SLOTS_FB[0], minute=0, second=0, microsecond=0)


def modo_facebook(canais, state, a) -> None:
    pages = json.loads(os.environ.get("FB_PAGES") or "{}")
    sp = Shopee()
    agora = datetime.now(BRT)
    slot = proximo_slot(agora)
    print("Agendando para", slot.strftime("%d/%m %H:%M"))
    for c in canais:
        if a.so and c["slug"] != a.so:
            continue
        page = pages.get(c["slug"])
        if not page and not a.dry_run:
            print(f"[{c['slug']}] sem página do Facebook configurada (FB_PAGES)"); continue
        hist = hist_ler(c["slug"])
        limite = (agora - timedelta(hours=24)).isoformat(timespec="minutes")
        livres = [h for h in hist if not h.get("fb") and h["ts"] >= limite]
        if not livres:
            print(f"[{c['slug']}] nenhum achado recente para o Facebook"); continue
        h = livres[-1]
        link = h["link_tg"]
        if h.get("url_produto") and sp.ok:
            try:
                link = sp.link_curto(h["url_produto"], [c["slug"], "facebook"])
            except Exception as e:
                print(f"[{c['slug']}] erro no link curto, usando o do Telegram: {e}")
        msg = texto_fb(c, h, link)
        print(f"[{c['slug']}] {h['nome'][:70]} -> {link}")
        if a.dry_run:
            print("   " + msg.replace("\n", " | ")[:300]); continue
        try:
            pid = fb_post(page, msg, link, slot)
            h["fb"] = slot.isoformat(timespec="minutes")
            print(f"[{c['slug']}] agendado ({pid})")
        except Exception as e:
            print(f"[{c['slug']}] ERRO {e}"); continue
        hist_salvar(c["slug"], hist)


def modo_fb_corrigir(canais, a) -> None:
    """Troca, nos posts JÁ agendados nas páginas, a linha do WhatsApp pela do canal do Telegram."""
    pages = json.loads(os.environ.get("FB_PAGES") or "{}")
    for c in canais:
        page = pages.get(c["slug"])
        if not page:
            continue
        r = requests.get(f"https://graph.facebook.com/v21.0/{page['id']}/scheduled_posts",
                         params={"fields": "id,message", "access_token": page["token"]}, timeout=30)
        if not r.ok:
            print(f"[{c['slug']}] erro ao listar agendados: {r.status_code} {r.text[:200]}"); continue
        for post in r.json().get("data", []):
            msg = post.get("message") or ""
            if "WhatsApp" not in msg:
                continue
            linhas = [l for l in msg.split("\n") if "WhatsApp" not in l]
            i = next((k for k, l in enumerate(linhas) if l.startswith("🛒")), len(linhas) - 1)
            linhas.insert(i + 1, f"📲 Mais achados todo dia no canal grátis do Telegram: {c['tg_link']}")
            novo = "\n".join(linhas)
            print(f"[{c['slug']}] corrigindo post agendado {post['id']}")
            if a.dry_run:
                continue
            u = requests.post(f"https://graph.facebook.com/v21.0/{post['id']}",
                              data={"message": novo, "access_token": page["token"]}, timeout=30)
            print(f"[{c['slug']}] {'ok' if u.ok else 'ERRO ' + u.text[:200]}")


# ---------- Instagram (um perfil só recebe os posts de todas as páginas) ----------
PEND_IG = BASE / "pendentes_ig.json"
IG_DIR = BASE / "ig"


def slot_atual(agora: datetime) -> datetime | None:
    for h in SLOTS_FB:
        s = agora.replace(hour=h, minute=0, second=0, microsecond=0)
        if abs((agora - s).total_seconds()) <= 50 * 60:
            return s
    return None


def legenda_ig(c: dict, h: dict) -> str:
    # sem preço no Instagram: o valor muda e vira objeção; a ideia é gerar curiosidade para o clique
    canal = c["tg_link"].replace("https://", "")
    linhas = [f"{c['emoji']} {h['nome']}", "",
              "👀 Quer saber quanto está hoje? O link de compra está no nosso canal grátis do Telegram.",
              f"👉 Link na bio ou {canal}", "",
               c.get("hashtags", "") + " #achadosemoferta #ofertas #shopee"]
    return "\n".join(linhas).strip()


def modo_instagram_preparar(canais, a) -> None:
    from imagem import gerar
    if not a.dry_run and "_instagram" not in json.loads(os.environ.get("FB_PAGES") or "{}"):
        print("Instagram ainda não conectado (FB_PAGES sem _instagram): nada a preparar.")
        return
    agora = datetime.now(BRT)
    slot = slot_atual(agora) or agora.replace(minute=0, second=0, microsecond=0)
    chave = slot.isoformat(timespec="minutes")
    # limpa artes com mais de 3 dias
    if IG_DIR.exists():
        limite = (agora - timedelta(days=3)).strftime("%Y-%m-%d")
        for p in IG_DIR.glob("*/"):
            if p.name < limite:
                for f in p.glob("*"):
                    f.unlink()
                p.rmdir()
    pend = []
    for c in canais:
        if a.so and c["slug"] != a.so:
            continue
        hist = hist_ler(c["slug"])
        com_foto = [h for h in hist if not h.get("ig") and (h.get("imagem") or "").startswith("http")]
        cand = [h for h in com_foto if h.get("fb") == chave] or \
               [h for h in com_foto if h["ts"] >= (agora - timedelta(hours=24)).isoformat(timespec="minutes")]
        if not cand:
            print(f"[{c['slug']}] nenhum achado com foto do produto para o Instagram"); continue
        h = cand[-1]
        arq = IG_DIR / slot.strftime("%Y-%m-%d") / f"{c['slug']}-{slot.strftime('%H')}.jpg"
        if not gerar(c, h, arq):
            print(f"[{c['slug']}] não consegui baixar a foto do produto; pulando"); continue
        pend.append({"slug": c["slug"], "img": arq.relative_to(BASE).as_posix(), "legenda": legenda_ig(c, h)})
        h["ig"] = chave
        hist_salvar(c["slug"], hist)
        print(f"[{c['slug']}] arte pronta: {arq.name}")
    fila = json.loads(FILA_IG.read_text(encoding="utf-8")) if FILA_IG.exists() else []
    FILA_IG.write_text(json.dumps(fila + pend, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Instagram: {len(pend)} artes novas; fila com {len(fila) + len(pend)}.")


FILA_IG = BASE / "fila_ig.json"
IG_DIA = BASE / "ig_diario.json"
IG_INICIO = (8, 30)   # primeiro post do dia
IG_MAX_DIA = 10       # 1 a cada 30 min até bater 10 por dia


def ig_publicar_um(ig: dict, p: dict, repo: str) -> bool:
    import time
    api = "https://graph.facebook.com/v21.0"
    url = f"https://raw.githubusercontent.com/{repo}/main/{p['img']}"
    r = requests.post(f"{api}/{ig['id']}/media", data={"image_url": url, "caption": p["legenda"],
                                                      "access_token": ig["token"]}, timeout=60)
    if not r.ok:
        print(f"[{p['slug']}] ERRO ao criar mídia: {r.text[:300]}"); return False
    cid = r.json()["id"]
    for _ in range(12):  # espera o Instagram processar a imagem
        st = requests.get(f"{api}/{cid}", params={"fields": "status_code", "access_token": ig["token"]}, timeout=30)
        if st.ok and st.json().get("status_code") == "FINISHED":
            break
        time.sleep(5)
    r = requests.post(f"{api}/{ig['id']}/media_publish", data={"creation_id": cid, "access_token": ig["token"]}, timeout=60)
    print(f"[{p['slug']}] {'publicado' if r.ok else 'ERRO ' + r.text[:300]}")
    return r.ok


def modo_instagram_publicar(a) -> None:
    """Publica 1 post da fila por janela de 30 min, a partir das 8:30, até IG_MAX_DIA por dia."""
    pages = json.loads(os.environ.get("FB_PAGES") or "{}")
    ig = pages.get("_instagram")
    if not ig:
        print("Sem conta do Instagram em FB_PAGES (rode fb_tokens.py de novo)."); return
    agora = datetime.now(BRT)
    if (agora.hour, agora.minute) < IG_INICIO:
        print("Instagram: antes das 8:30, nada a publicar."); return
    hoje = agora.strftime("%Y-%m-%d")
    janela = agora.replace(minute=0 if agora.minute < 30 else 30, second=0, microsecond=0).isoformat(timespec="minutes")
    dia = json.loads(IG_DIA.read_text(encoding="utf-8")) if IG_DIA.exists() else {}
    if dia.get("data") != hoje:
        dia = {"data": hoje, "n": 0, "janela": ""}
    if dia["n"] >= IG_MAX_DIA:
        print(f"Instagram: já foram {dia['n']} posts hoje."); return
    if dia["janela"] == janela:
        print("Instagram: já postei nesta janela de 30 min."); return
    fila = json.loads(FILA_IG.read_text(encoding="utf-8")) if FILA_IG.exists() else []
    if not fila:
        print("Instagram: fila vazia."); return
    p = fila[0]
    if a.dry_run:
        print(f"[{p['slug']}] (dry-run) publicaria {p['img']}"); return
    repo = os.environ.get("GITHUB_REPOSITORY", "Jesse-Lopes/achados-canais-bot")
    if ig_publicar_um(ig, p, repo):
        fila.pop(0)
        dia["n"] += 1
        dia["janela"] = janela
        FILA_IG.write_text(json.dumps(fila, ensure_ascii=False, indent=1), encoding="utf-8")
        IG_DIA.write_text(json.dumps(dia, ensure_ascii=False), encoding="utf-8")
        print(f"Instagram: {dia['n']}/{IG_MAX_DIA} hoje; {len(fila)} na fila.")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["ofertas", "facebook", "fb_corrigir", "instagram_preparar", "instagram_publicar", "bom_dia", "boa_noite"], default="ofertas")
    ap.add_argument("--so", help="slug de um canal só")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sem-facebook", action="store_true", help="ofertas só no Telegram (execuções dos :30)")
    a = ap.parse_args()

    canais = json.loads((BASE / "canais.json").read_text(encoding="utf-8"))
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if not a.dry_run and a.modo not in ("facebook", "fb_corrigir", "instagram_preparar", "instagram_publicar") and not os.environ.get("TELEGRAM_BOT_TOKEN"):
        print("Falta TELEGRAM_BOT_TOKEN nos Secrets do repositório: nada foi postado."); return 0

    if a.modo == "ofertas":
        modo_ofertas(canais, state, a)
    elif a.modo == "facebook":
        modo_facebook(canais, state, a)
    elif a.modo == "fb_corrigir":
        modo_fb_corrigir(canais, a)
    elif a.modo == "instagram_preparar":
        modo_instagram_preparar(canais, a)
    elif a.modo == "instagram_publicar":
        modo_instagram_publicar(a)
    else:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        for c in canais:
            if a.so and c["slug"] != a.so:
                continue
            txt = c["saudacao"] + " As ofertas de hoje já vão começar." if a.modo == "bom_dia" else c["boa_noite"]
            print(f"[{c['slug']}] {txt}")
            if not a.dry_run:
                try:
                    tg(token, "sendMessage", chat_id=c["chat_id"], text=txt)
                except Exception as e:
                    print(f"[{c['slug']}] ERRO {e}")
    if not a.dry_run:
        STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
