"""Gera o valor do secret FB_PAGES (id + token de cada página de nicho).

1. Em developers.facebook.com crie um app (tipo "Empresa") e, no Graph API Explorer, gere um token de USUÁRIO
   com as permissões pages_show_list, pages_read_engagement e pages_manage_posts, marcando as páginas Achados.
2. Troque por um token de longa duração (Ferramentas > Depurador de token de acesso > "Estender token").
3. Rode, no seu computador:
       set FB_USER_TOKEN=<token longo>          (PowerShell: $env:FB_USER_TOKEN="<token longo>")
       python fb_tokens.py
   Ele grava fb_pages.json (fica só no seu computador, está no .gitignore).
4. Copie o conteúdo de fb_pages.json para o secret FB_PAGES do repositório no GitHub.
Tokens de página gerados a partir de um token de usuário de longa duração não expiram.
"""
import json, os, sys, unicodedata
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent

# Começo do nome de cada página no Facebook -> slug do canal
NOMES = {
    "achados da resenha": "futebol", "achados gospel": "gospel", "achados catolicos": "catolico",
    "achados de cozinha": "portateis", "achados da casa": "eletros", "achados automotivos": "auto",
    "achados de pesca": "pesca", "achados de ferramentas": "ferramentas", "achados de papelaria": "papelaria",
    "achados do barbeiro": "barba",
}


def norm(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(ch) != "Mn")


def main() -> int:
    tok = os.environ.get("FB_USER_TOKEN")
    if not tok:
        print("Defina FB_USER_TOKEN (veja as instruções no topo do arquivo)."); return 1
    url, pages = "https://graph.facebook.com/v21.0/me/accounts", {}
    params = {"access_token": tok, "fields": "id,name,access_token", "limit": 100}
    while url:
        r = requests.get(url, params=params, timeout=30); r.raise_for_status(); d = r.json()
        for p in d.get("data", []):
            slug = next((s for n, s in NOMES.items() if norm(p["name"]).startswith(n)), None)
            if slug:
                pages[slug] = {"id": p["id"], "token": p["access_token"]}
                print(f"{slug:12} {p['name']}")
        url, params = d.get("paging", {}).get("next"), None
    falta = sorted(set(NOMES.values()) - set(pages))
    if falta:
        print("Sem página ainda:", ", ".join(falta), "(rode de novo depois de criá-las)")
    (BASE / "fb_pages.json").write_text(json.dumps(pages), encoding="utf-8")
    print(f"\nfb_pages.json gravado com {len(pages)} páginas. Cole o conteúdo no secret FB_PAGES do GitHub.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
