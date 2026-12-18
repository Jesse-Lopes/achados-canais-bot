"""Arte 1080x1350 (JPEG) de um achado para o Instagram, na identidade visual do Achados em Oferta.

Estilo das referências: fundo escuro, arco laranja atrás do produto, foto do produto em destaque,
título forte em branco/laranja, selo "Por apenas R$" e rodapé com chamada para o link da bio.
A foto do produto é obrigatória (vem da API de afiliados da Shopee em it["imagem"]).
"""
from __future__ import annotations

import io
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

BASE = Path(__file__).resolve().parent
W, H = 1080, 1350
LARANJA = (255, 82, 10)
BRANCO = (255, 255, 255)
CINZA = (170, 170, 170)
FUNDO_1, FUNDO_2 = (28, 28, 30), (10, 10, 12)
PERFIL = "@jl_achadosemoferta"
FONTES_BOLD = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]
FONTES_REG = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"]


def fonte(tam: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for f in (FONTES_BOLD if bold else FONTES_REG):
        if Path(f).exists():
            return ImageFont.truetype(f, tam)
    return ImageFont.load_default()


def baixar(url: str) -> Image.Image | None:
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception:
        return None


def quebrar(d: ImageDraw.ImageDraw, texto: str, f, larg: int, max_linhas: int) -> list[str]:
    linhas, atual = [], ""
    for p in texto.split():
        t = (atual + " " + p).strip()
        if d.textlength(t, font=f) <= larg:
            atual = t
        else:
            if atual:
                linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    if len(linhas) > max_linhas:
        linhas = linhas[:max_linhas]
        while d.textlength(linhas[-1] + "...", font=f) > larg and " " in linhas[-1]:
            linhas[-1] = linhas[-1].rsplit(" ", 1)[0]
        linhas[-1] = linhas[-1].rstrip(" ,.-+") + "..."
    return linhas


def preco_valido(p: str) -> bool:
    import re
    return bool(re.match(r"^\d{1,3}(\.\d{3})*,\d{2}$", (p or "").strip()))


def gerar(c: dict, it: dict, destino: Path) -> Path | None:
    """Gera a arte. Devolve None se o produto não tiver foto (o Instagram só posta achados com foto)."""
    foto = baixar(it["imagem"]) if (it.get("imagem") or "").startswith("http") else None
    if foto is None:
        return None

    # fundo com degradê
    img = Image.new("RGB", (W, H), FUNDO_2)
    grad = Image.linear_gradient("L").resize((W, H))
    img = Image.composite(Image.new("RGB", (W, H), FUNDO_2), Image.new("RGB", (W, H), FUNDO_1), grad)

    # brilho e arco laranja atrás do produto
    cx, cy, r = 600, 760, 380
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([cx - r, cy - r, cx + r, cy + r], fill=LARANJA + (110,))
    img.paste(glow.filter(ImageFilter.GaussianBlur(90)), (0, 0), glow.filter(ImageFilter.GaussianBlur(90)))
    d = ImageDraw.Draw(img)
    d.arc([cx - r - 40, cy - r - 40, cx + r + 40, cy + r + 40], start=200, end=470, fill=LARANJA, width=38)

    # cabeçalho: logo + marca + nicho
    logo_p = BASE / "assets" / "logo.png"
    if logo_p.exists():
        lg = ImageOps.fit(Image.open(logo_p).convert("RGB"), (96, 96))
        m = Image.new("L", (96, 96), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, 95, 95], radius=22, fill=255)
        img.paste(lg, (50, 40), m)
    d.text((166, 46), "ACHADOS EM OFERTA", font=fonte(36), fill=BRANCO)
    d.text((166, 92), PERFIL, font=fonte(26, False), fill=CINZA)
    nicho = c.get("titulo", c["slug"]).upper()
    fn = fonte(26)
    lw = d.textlength(nicho, font=fn) + 44
    d.rounded_rectangle([W - 50 - lw, 58, W - 50, 112], radius=27, fill=LARANJA)
    d.text((W - 50 - lw + 22, 70), nicho, font=fn, fill=BRANCO)

    # título
    d.text((50, 180), "ACHADO DO DIA", font=fonte(30), fill=LARANJA)
    ft = fonte(54)
    y = 222
    for l in quebrar(d, it["nome"], ft, W - 100, 2):
        d.text((50, y), l, font=ft, fill=BRANCO)
        y += 66

    # foto do produto num cartão branco arredondado
    card = 600
    cxp, cyp = cx - card // 2, max(y + 30, cy - card // 2)
    painel = Image.new("RGB", (card, card), BRANCO)
    f = ImageOps.contain(foto, (card - 40, card - 40))
    painel.paste(f, ((card - f.width) // 2, (card - f.height) // 2))
    m = Image.new("L", (card, card), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, card - 1, card - 1], radius=48, fill=255)
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle([cxp + 12, cyp + 22, cxp + card + 12, cyp + card + 22], radius=48,
                                             fill=(0, 0, 0, 160))
    sombra = sombra.filter(ImageFilter.GaussianBlur(18))
    img.paste(sombra, (0, 0), sombra)
    img.paste(painel, (cxp, cyp), m)
    d = ImageDraw.Draw(img)

    # selo de desconto
    desc = int(it.get("desconto") or 0)
    if desc >= 5:
        bx, by, br = cxp + card - 30, cyp + 30, 78
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=LARANJA, outline=BRANCO, width=6)
        t = f"-{desc}%"
        fd = fonte(44)
        d.text((bx - d.textlength(t, font=fd) / 2, by - 28), t, font=fd, fill=BRANCO)

    # selo de preço
    px, py = 50, cyp + card - 150
    por, de = (it.get("preco") or "").strip(), (it.get("preco_de") or "").strip()
    if preco_valido(por):
        inteiro, cent = por.split(",")
        fi, fc, fr = fonte(96), fonte(46), fonte(40)
        largura = 40 + d.textlength("R$", font=fr) + 12 + d.textlength(inteiro, font=fi) + d.textlength("," + cent, font=fc) + 40
        largura = max(largura, 330)
        d.rounded_rectangle([px, py, px + largura, py + 190], radius=30, fill=LARANJA)
        d.text((px + 30, py + 18), "Por apenas:", font=fonte(30, False), fill=BRANCO)
        x = px + 30
        d.text((x, py + 92), "R$", font=fr, fill=BRANCO)
        x += d.textlength("R$", font=fr) + 12
        d.text((x, py + 58), inteiro, font=fi, fill=BRANCO)
        x += d.textlength(inteiro, font=fi)
        d.text((x, py + 66), "," + cent, font=fc, fill=BRANCO)
        if preco_valido(de):
            fde = fonte(30, False)
            t = f"De R$ {de}"
            d.text((px + 4, py - 46), t, font=fde, fill=CINZA)
            tw = d.textlength(t, font=fde)
            d.line([px + 4, py - 30, px + 4 + tw, py - 30], fill=CINZA, width=3)
    else:
        d.rounded_rectangle([px, py + 60, px + 420, py + 170], radius=30, fill=LARANJA)
        d.text((px + 30, py + 90), "CONFIRA O PREÇO", font=fonte(40), fill=BRANCO)

    # rodapé
    d.rectangle([0, H - 130, W, H], fill=(18, 18, 20))
    d.rectangle([0, H - 130, W, H - 124], fill=LARANJA)
    t1 = "LINK NA BIO  •  CANAL GRÁTIS NO TELEGRAM"
    f1 = fonte(36)
    d.text(((W - d.textlength(t1, font=f1)) / 2, H - 104), t1, font=f1, fill=BRANCO)
    t2 = "Preço e estoque podem mudar a qualquer momento."
    f2 = fonte(24, False)
    d.text(((W - d.textlength(t2, font=f2)) / 2, H - 52), t2, font=f2, fill=CINZA)

    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "JPEG", quality=90)
    return destino
