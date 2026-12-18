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
CLARO = (255, 226, 208)  # texto secundário sobre o laranja
FUNDO_1, FUNDO_2 = (28, 28, 30), (10, 10, 12)
PERFIL = "@jl_achadosemoferta"
CHAMADAS = [  # (linha pequena, linha grande)
    ("QUER SABER O PREÇO?", "LINK NA BIO"),
    ("O PREÇO VAI", "TE SURPREENDER"),
    ("VEJA ANTES QUE", "O PREÇO MUDE"),
    ("QUEM ESTÁ NO CANAL", "VÊ PRIMEIRO"),
]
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

    # fundo escuro liso com um brilho laranja suave atrás do produto
    img = Image.new("RGB", (W, H), LARANJA)
    cx, cy = W // 2, 610
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([cx - 420, cy - 420, cx + 420, cy + 420], fill=(255, 140, 70, 120))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    img.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(img)

    # cabeçalho discreto: logo + marca à esquerda, nicho à direita
    logo_p = BASE / "assets" / "logo.png"
    if logo_p.exists():
        lg = ImageOps.fit(Image.open(logo_p).convert("RGB"), (64, 64))
        m = Image.new("L", (64, 64), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, 63, 63], radius=16, fill=255)
        ImageDraw.Draw(img).rounded_rectangle([66, 60, 137, 131], radius=19, fill=BRANCO)
        img.paste(lg, (70, 64), m)
    d.text((152, 80), "ACHADOS EM OFERTA", font=fonte(28), fill=BRANCO)
    nicho = c.get("titulo", c["slug"]).upper()
    fn = fonte(24, False)
    d.text((W - 70 - d.textlength(nicho, font=fn), 84), nicho, font=fn, fill=CLARO)

    # produto: cartão branco grande e centralizado
    card = 760
    cxp, cyp = (W - card) // 2, cy - card // 2
    painel = Image.new("RGB", (card, card), BRANCO)
    f = ImageOps.contain(foto, (card - 60, card - 60))
    painel.paste(f, ((card - f.width) // 2, (card - f.height) // 2))
    m = Image.new("L", (card, card), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, card - 1, card - 1], radius=40, fill=255)
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle([cxp, cyp + 24, cxp + card, cyp + card + 24], radius=40, fill=(120, 30, 0, 110))
    sombra = sombra.filter(ImageFilter.GaussianBlur(24))
    img.paste(sombra, (0, 0), sombra)
    img.paste(painel, (cxp, cyp), m)
    d = ImageDraw.Draw(img)

    # nome do produto, centralizado, no máximo 2 linhas
    ft = fonte(40)
    y = cyp + card + 56
    for l in quebrar(d, it["nome"], ft, W - 180, 2):
        d.text(((W - d.textlength(l, font=ft)) / 2, y), l, font=ft, fill=BRANCO)
        y += 52

    # chamada de curiosidade (sem preço: o valor muda e não queremos objeção na arte)
    l1, l2 = CHAMADAS[sum(map(ord, it.get("nome", ""))) % len(CHAMADAS)]
    fc = fonte(30)
    t = f"{l1} {l2}"
    lw = d.textlength(t, font=fc) + 80
    py = H - 150
    d.rounded_rectangle([(W - lw) / 2, py, (W + lw) / 2, py + 72], radius=36, fill=BRANCO)
    d.text(((W - d.textlength(t, font=fc)) / 2, py + 19), t, font=fc, fill=LARANJA)
    t2 = "Link na bio  •  canal grátis no Telegram"
    f2 = fonte(24, False)
    d.text(((W - d.textlength(t2, font=f2)) / 2, H - 58), t2, font=f2, fill=CLARO)

    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "JPEG", quality=90)
    return destino
