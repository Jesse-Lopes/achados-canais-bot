"""Monta as filas filas/<slug>.csv a partir do Feed de Produto do painel de afiliados da Shopee.

Substitui a Open API enquanto ela não é liberada. O feed (atualizado todo dia pela Shopee) traz
título, preço, nota, desconto e FOTO de cada produto. O link de afiliado é montado no formato
oficial an_redir com o nosso affiliate_id e um sub_id por canal (aparece separado nos relatórios).

Uso: SHOPEE_FEED_URLS="<links do feed, um por linha>" python feed.py [--max-arquivos N]
Os links ficam no Secret SHOPEE_FEED_URLS do GitHub (são da conta; não vão para o repositório).
"""
from __future__ import annotations

import argparse
import csv
import heapq
import io
import json
import os
import re
import sys
import unicodedata
import urllib.parse as up
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
AFILIADO_ID = "18397350825"           # o mesmo das URLs de afiliado (utm_source=an_18397350825)
NOTA_MIN = 4.5
POR_NICHO = 200                        # quantos produtos guardar por nicho
# termos amplos demais (trazem produto fora do nicho)
GENERICOS = {("bola",), ("camera",), ("smart",), ("post",), ("protetor", "solar"), ("organizador", "mesa"),
             ("organizador", "porta"), ("garrafinha",), ("agenda",), ("relogio", "esportivo"), ("fone", "esportivo"),
             ("bolsa", "termica"), ("garrafa", "squeeze"), ("garrafa", "termica"), ("bits",), ("capa", "chuva"),
             ("sabonete", "facial"), ("necessaire", "couro"), ("perfume", "masculino"), ("ferro", "vapor"),
             ("aspirador", "portatil"), ("panela", "pressao"), ("escada", "dobravel"), ("lancheira", "termica"),
             ("mochila", "porta"), ("caneleira",), ("bomba", "encher"), ("camiseta", "infantil"), ("marca", "texto"),
             ("marcador", "pagina"), ("suporte", "celular")}
# termos extras (mais específicos) por nicho
TERMOS_EXTRA = {"auto": [["suporte", "veicular"], ["suporte", "carro"], ["suporte", "moto"], ["celular", "carro"]]}
# palavras que tiram o produto do nicho (além do "bloqueio" do canais.json)
BLOQ_EXTRA = {"barba": ["sobrancelha", "estilete", "depilacao", "feminin"],
              "futebol": ["academia", "muay", "kickboxing", "bicicleta", "maternidade", "tornozeleira"],
              "gospel": ["red bull", "f1 "], "catolico": ["body infantil"],
              "pesca": ["piscina", "infantil"],
              "auto": ["papel higienico", "banheiro", "cozinha", "parede", "mesa"]}
STOP = {"de", "da", "do", "das", "dos", "com", "para", "pra", "e", "em", "kit", "tamanho", "oficial", "unidade"}

csv.field_size_limit(10_000_000)


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def termos(c: dict) -> list[list[str]]:
    """Cada termo vira uma lista de palavras que precisam aparecer TODAS no título."""
    out = []
    for t in (c.get("kws") or []) + (c.get("itens") or []):
        ps = [p for p in re.findall(r"[a-z0-9]+", norm(t)) if len(p) >= 3 and p not in STOP and not p.isdigit()]
        if ps and tuple(ps[:2]) not in GENERICOS:
            out.append(ps[:2])
    return out + TERMOS_EXTRA.get(c.get("slug", ""), [])


def preco_br(v: str) -> str:
    try:
        x = float(v)
    except ValueError:
        return ""
    s = f"{x:,.2f}"  # 1,299.90
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def link_afiliado(product_link: str, slug: str) -> str:
    return ("https://shope.ee/an_redir?origin_link=" + up.quote(product_link, safe="")
            + f"&affiliate_id={AFILIADO_ID}&sub_id={slug}")


def linhas_feed(url: str):
    r = requests.get(url, stream=True, timeout=120)
    r.raise_for_status()
    r.raw.decode_content = True
    texto = io.TextIOWrapper(r.raw, encoding="utf-8-sig", errors="replace", newline="")
    leitor = csv.DictReader(texto)
    try:
        while True:
            try:
                yield next(leitor)
            except (StopIteration, ValueError):  # fim do arquivo (o stream fecha sozinho no final)
                return
    finally:
        r.close()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-arquivos", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    urls = [u.strip() for u in re.split(r"[\s,]+", os.environ.get("SHOPEE_FEED_URLS", "")) if u.strip().startswith("http")]
    if not urls:
        print("Sem SHOPEE_FEED_URLS: filas mantidas como estão."); return 0
    if a.max_arquivos:
        urls = urls[:a.max_arquivos]

    canais = json.loads((BASE / "canais.json").read_text(encoding="utf-8"))
    regras = []
    for c in canais:
        bloq = [norm(b) for b in c.get("bloqueio", []) + BLOQ_EXTRA.get(c["slug"], [])]
        regras.append((c["slug"], termos(c), bloq))
    melhores: dict[str, list] = {s: [] for s, _, _ in regras}
    vistos: set[str] = set()

    total = 0
    for i, url in enumerate(urls, 1):
        n = 0
        try:
            for row in linhas_feed(url):
                n += 1
                img = (row.get("image_link") or "").strip()
                link = (row.get("product_link") or "").strip()
                if not img.startswith("http") or not link.startswith("https://shopee.com.br/") or link in vistos:
                    continue
                try:
                    nota = float(row.get("item_rating") or 0)
                    venda = float(row.get("sale_price") or 0)
                    cheio = float(row.get("price") or 0)
                    likes = int(float(row.get("like") or 0))
                    desc = int(float(row.get("discount_percentage") or 0))
                except ValueError:
                    continue
                if nota < NOTA_MIN or venda <= 0:
                    continue
                titulo = norm(row.get("title") or "")
                palavras = set(re.findall(r"[a-z0-9]+", titulo))
                for slug, ts, bloq in regras:
                    if not any(all(p in palavras for p in t) for t in ts):
                        continue
                    if any(b in titulo for b in bloq):
                        continue
                    score = likes + desc * 20 + nota * 10
                    item = {"nome": (row.get("title") or "").strip()[:120],
                            "preco_de": preco_br(str(cheio)) if cheio > venda else "",
                            "preco": preco_br(str(venda)), "cupom": "",
                            "link": link_afiliado(link, slug), "imagem": img, "comissao": ""}
                    h = melhores[slug]
                    if len(h) < POR_NICHO:
                        heapq.heappush(h, (score, link, item))
                    elif score > h[0][0]:
                        heapq.heapreplace(h, (score, link, item))
                    vistos.add(link)
                    break  # cada produto entra em um nicho só
        except Exception as e:
            print(f"arquivo {i}: ERRO {e}")
        total += n
        print(f"arquivo {i}/{len(urls)}: {n} produtos lidos")

    print(f"Total lido: {total}")
    for slug, h in melhores.items():
        itens = [it for _, _, it in sorted(h, reverse=True)]
        print(f"[{slug}] {len(itens)} produtos com foto" + (f" | ex.: {itens[0]['nome'][:60]}" if itens else ""))
        if os.environ.get("FEED_DEBUG"):
            for it in itens[:: max(1, len(itens) // 12)][:12]:
                print("     -", it["nome"][:70])
        if a.dry_run or len(itens) < 10:  # pouco resultado: mantém a fila antiga
            continue
        p = BASE / "filas" / f"{slug}.csv"
        with p.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["nome", "preco_de", "preco", "cupom", "link", "imagem", "comissao"])
            w.writeheader()
            w.writerows(itens)
    return 0


if __name__ == "__main__":
    sys.exit(main())
