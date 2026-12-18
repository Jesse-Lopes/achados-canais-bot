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

IG_PERFIL = "jl_achadosemoferta"  # perfil do Instagram que recebe os posts de todas as páginas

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
    tok = os.environ.get("FB_USER_TOKEN") or ""
    if not tok and sys.platform == "win32":  # sem variável: lê o token da área de transferência (copiado pelo dono)
        import subprocess
        tok = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                             capture_output=True, text=True).stdout.strip()
    if not tok.startswith("EAA"):
        print("Token não encontrado: copie o token longo (começa com EAA) ou defina FB_USER_TOKEN."); return 1
    url, pages = "https://graph.facebook.com/v21.0/me/accounts", {}
    params = {"access_token": tok, "fields": "id,name,access_token,instagram_business_account{id,username}", "limit": 100}
    while url:
        r = requests.get(url, params=params, timeout=30)
        if not r.ok:
            erro = (r.json().get("error") or {}).get("message", "") if r.headers.get("content-type", "").startswith("application/json") else ""
            print(f"Facebook recusou o token ({r.status_code}): {erro}"); return 1
        d = r.json()
        for p in d.get("data", []):
            iga = p.get("instagram_business_account") or {}
            if iga.get("username", "").lower() == IG_PERFIL:
                pages["_instagram"] = {"id": iga["id"], "token": p["access_token"]}
                print(f"instagram    @{iga['username']} (ligado à página {p['name']})")
            slug = next((s for n, s in NOMES.items() if norm(p["name"]).startswith(n)), None)
            if slug:
                pages[slug] = {"id": p["id"], "token": p["access_token"]}
                print(f"{slug:12} {p['name']}")
        url, params = d.get("paging", {}).get("next"), None
    if "_instagram" not in pages:  # página ligada ao Instagram pode pertencer a um portfólio empresarial
        r = requests.get("https://graph.facebook.com/v21.0/me/businesses", timeout=30, params={
            "access_token": tok,
            "fields": "name,owned_pages{name,access_token,instagram_business_account{id,username}}"})
        if r.ok:
            for b in r.json().get("data", []):
                for p in (b.get("owned_pages") or {}).get("data", []):
                    iga = p.get("instagram_business_account") or {}
                    if iga.get("username", "").lower() == IG_PERFIL:
                        # sem token da página (página de portfólio): o token de usuário longo também publica no IG
                        pages["_instagram"] = {"id": iga["id"], "token": p.get("access_token") or tok}
                        tipo = "token da página" if p.get("access_token") else "token de usuário"
                        print(f"instagram    @{iga['username']} (página {p['name']}, portfólio {b['name']}, {tipo})")
    if "_instagram" not in pages:
        print(f"ATENÇÃO: @{IG_PERFIL} não apareceu. Ele precisa ser conta profissional ligada a uma das páginas "
              "autorizadas, e o token precisa das permissões instagram_basic e instagram_content_publish.")
    falta = sorted(set(NOMES.values()) - set(pages) - {"_instagram"})
    if falta:
        print("Sem página ainda:", ", ".join(falta), "(rode de novo depois de criá-las)")
    (BASE / "fb_pages.json").write_text(json.dumps(pages), encoding="utf-8")
    print(f"\nfb_pages.json gravado com {len([k for k in pages if not k.startswith('_')])} páginas. Cole o conteúdo no secret FB_PAGES do GitHub.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
