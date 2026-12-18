"""Gera a arte 1080x1350 (JPEG) de um achado para o Instagram.

Usa a cor do nicho e a foto da persona (assets/avatares/<NN>-<slug>.jpg). Se o produto tiver foto
(imagem da API da Shopee), ela ocupa o centro da arte.
"""
from __future__ import annotations

import io
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

BASE = Path(__file__).resolve().parent
W, H = 1080, 1350
FONTES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
          "C:/Windows/Fonts/segoeuib.ttf"]


def fonte(tam: int) -> ImageFont.FreeTypeFont:
    for f in FONTES:
        if Path(f).exists():
            return ImageFont.truetype(f, tam)
    return ImageFont.load_default()


def hex2rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def foto_url(url: str) -> Image.Image | None:
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception:
        return None


def caixa_texto(d: ImageDraw.ImageDraw, texto: str, x: int, y: int, larg: int, tam: int, cor, max_linhas: int) -> int:
    f = fonte(tam)
    todas, atual = [], ""
    for palavra in texto.split():
        teste = (atual + " " + palavra).strip()
        if d.textlength(teste, font=f) <= larg:
            atual = teste
        else:
            if atual:
                todas.append(atual)
            atual = palavra
    if atual:
        todas.append(atual)
    linhas = todas[:max_linhas]
    if len(todas) > max_linhas:
        linhas[-1] = linhas[-1].rstrip(" ,.-") + "..."
    for l in linhas:
        d.text((x, y), l, font=f, fill=cor)
        y += int(tam * 1.22)
    return y


def gerar(c: dict, it: dict, destino: Path) -> Path:
    cor1, cor2, destaque = (hex2rgb(x) for x in c.get("cores", ["#E8590C", "#7A2E05", "#FFD400"]))
    img = Image.new("RGB", (W, H), cor2)
    d = ImageDraw.Draw(img)
    # faixa superior
    d.rectangle([0, 0, W, 190], fill=cor1)
    av = BASE / "assets" / "avatares" / f"{c.get('n', '')}-{c['slug']}.jpg"
    if av.exists():
        a = ImageOps.fit(Image.open(av).convert("RGB"), (140, 140))
        m = Image.new("L", (140, 140), 0); ImageDraw.Draw(m).ellipse([0, 0, 139, 139], fill=255)
        img.paste(a, (40, 25), m)
    d.text((205, 40), "ACHADOS EM OFERTA", font=fonte(34), fill=destaque)
    d.text((205, 88), c.get("titulo", c["slug"]).upper()[:30], font=fonte(52), fill=(255, 255, 255))

    # foto do produto (ou bloco com o nome em destaque)
    y = 230
    foto = foto_url(it["imagem"]) if (it.get("imagem") or "").startswith("http") else None
    if foto:
        f = ImageOps.contain(foto, (W - 160, 620))
        painel = Image.new("RGB", (W - 120, 660), (255, 255, 255))
        painel.paste(f, ((painel.width - f.width) // 2, (painel.height - f.height) // 2))
        img.paste(painel, (60, y))
        y += 700
        y = caixa_texto(d, it["nome"], 60, y, W - 120, 44, (255, 255, 255), 2) + 10
    else:
        d.rounded_rectangle([60, y, W - 60, y + 560], radius=36, fill=cor1)
        d.text((100, y + 40), "ACHADO DO DIA", font=fonte(40), fill=destaque)
        caixa_texto(d, it["nome"], 100, y + 120, W - 200, 62, (255, 255, 255), 6)
        y += 600

    # preço
    por = (it.get("preco") or "").strip()
    de = (it.get("preco_de") or "").strip()
    if por and any(ch.isdigit() for ch in por) and "mil" not in por:
        if de:
            d.text((60, y), f"De R$ {de}", font=fonte(40), fill=(220, 220, 220))
            y += 56
        d.text((60, y), f"POR R$ {por}", font=fonte(86), fill=destaque)
        y += 110
    else:
        d.text((60, y), "PREÇO ESPECIAL NO LINK", font=fonte(64), fill=destaque)
        y += 90

    # rodapé
    d.rectangle([0, H - 150, W, H], fill=destaque)
    d.text((60, H - 125), "LINK NA BIO  >  CANAL GRÁTIS NO TELEGRAM", font=fonte(40), fill=cor2)
    d.text((60, H - 70), "Preço e estoque podem mudar.", font=fonte(30), fill=cor2)

    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "JPEG", quality=88)
    return destino
