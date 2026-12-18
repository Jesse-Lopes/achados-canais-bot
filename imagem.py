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


# ---------- textura do fundo: ícones de compras em linha fina + pontilhado nos cantos ----------
def _icone(tipo: str, t: int, cor, lw: int) -> Image.Image:
    im = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = lw * 2
    if tipo == "sacola":
        d.rounded_rectangle([m, t * .35, t - m, t - m], radius=t * .08, outline=cor, width=lw)
        d.arc([t * .3, t * .1, t * .7, t * .55], 180, 360, fill=cor, width=lw)
    elif tipo == "etiqueta":
        d.polygon([(t * .35, m), (t - m, m), (t - m, t * .65), (t * .35, t - m), (m, t * .5)], outline=cor, width=lw)
        r = t * .08
        d.ellipse([t * .68 - r, t * .25 - r, t * .68 + r, t * .25 + r], outline=cor, width=lw)
    elif tipo == "presente":
        d.rectangle([m, t * .4, t - m, t - m], outline=cor, width=lw)
        d.rectangle([m / 2, t * .28, t - m / 2, t * .4], outline=cor, width=lw)
        d.line([t / 2, t * .28, t / 2, t - m], fill=cor, width=lw)
        d.arc([t * .25, t * .08, t * .5, t * .3], 90, 360, fill=cor, width=lw)
        d.arc([t * .5, t * .08, t * .75, t * .3], 180, 450, fill=cor, width=lw)
    elif tipo == "brilho":
        c, a, b = t / 2, t / 2 - m, t * .1
        d.polygon([(c, c - a), (c + b, c - b), (c + a, c), (c + b, c + b), (c, c + a), (c - b, c + b), (c - a, c), (c - b, c - b)],
                  outline=cor, width=lw)
    elif tipo == "coracao":
        r = t * .22
        d.arc([m, t * .15, m + 2 * r, t * .15 + 2 * r], 135, 360, fill=cor, width=lw)
        d.arc([t - m - 2 * r, t * .15, t - m, t * .15 + 2 * r], 180, 405, fill=cor, width=lw)
        d.line([(m + r * .3, t * .15 + r * 1.7), (t / 2, t - m * 2), (t - m - r * .3, t * .15 + r * 1.7)], fill=cor, width=lw, joint="curve")
    return im


def textura(img: Image.Image) -> None:
    import random
    rnd = random.Random(7)  # mesma textura em todos os posts (identidade fixa)
    camada = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    # pontilhado (halftone) diminuindo a partir dos cantos superior-esquerdo e inferior-direito
    for (ox, oy) in ((0, 0), (W, H)):
        for x in range(0, 420, 26):
            for y in range(0, 420, 26):
                dist = (x * x + y * y) ** .5
                r = max(0, 6 - dist / 70)
                if r > .6:
                    px, py = abs(ox - x), abs(oy - y)
                    d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 45))
    # ícones espalhados numa grade com variação, deixando livres as áreas de texto
    livres = [(50, 40, 540, 150), (860, 60, 1040, 130), (90, 1020, 990, 1160), (230, 1180, 850, 1350),
              (140, 210, 940, 1020)]  # textos e cartão do produto
    ocupados: list[tuple] = []
    tipos = ["sacola", "etiqueta", "presente", "brilho", "coracao"]
    passo = 130
    for gy in range(0, H // passo + 1):
        for gx in range(0, W // passo + 1):
            t = rnd.randint(56, 80)
            ic = _icone(rnd.choice(tipos), t, (255, 255, 255, rnd.randint(26, 38)), 4)
            ic = ic.rotate(rnd.randint(-25, 25), resample=Image.BICUBIC, expand=True)
            x = gx * passo + (passo // 2 if gy % 2 else 0) + rnd.randint(-15, 15)
            y = gy * passo + 20 + rnd.randint(-15, 15)
            x, y = max(0, min(W - ic.width, x)), max(0, min(H - ic.height, y))
            caixa = (x - 22, y - 22, x + ic.width + 22, y + ic.height + 22)  # folga entre ícones
            if any(caixa[0] < a2 and caixa[2] > a1 and caixa[1] < b2 and caixa[3] > b1
                   for a1, b1, a2, b2 in livres + ocupados):
                continue
            mx, my = x + ic.width / 2, y + ic.height / 2
            if min((mx ** 2 + my ** 2) ** .5, ((W - mx) ** 2 + (H - my) ** 2) ** .5) < 400:
                continue  # não sobrepõe o pontilhado dos cantos
            ocupados.append(caixa)
            camada.alpha_composite(ic, (x, y))
    img.paste(camada, (0, 0), camada)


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
    textura(img)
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
