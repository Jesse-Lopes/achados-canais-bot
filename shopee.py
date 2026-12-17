"""Cliente mínimo da Shopee Affiliate Open API (Brasil).

Credenciais (painel de afiliados > Open API): SHOPEE_APP_ID e SHOPEE_SECRET, em variáveis de ambiente.
Endpoint: https://open-api.affiliate.shopee.com.br/graphql
Assinatura: SHA256(AppId + Timestamp + Payload + Secret), enviada no header Authorization.
"""
from __future__ import annotations

import hashlib, json, os, time

import requests

URL = "https://open-api.affiliate.shopee.com.br/graphql"

# sortType do productOfferV2: 1 relevância, 2 mais vendidos, 3 maior preço, 4 menor preço, 5 maior comissão
MAIS_VENDIDOS, MAIOR_COMISSAO = 2, 5


class Shopee:
    def __init__(self, app_id: str | None = None, secret: str | None = None):
        self.app_id = app_id or os.environ.get("SHOPEE_APP_ID", "")
        self.secret = secret or os.environ.get("SHOPEE_SECRET", "")

    @property
    def ok(self) -> bool:
        return bool(self.app_id and self.secret)

    def _gql(self, query: str, variables: dict | None = None) -> dict:
        payload = json.dumps({"query": query, "variables": variables or {}}, separators=(",", ":"))
        ts = str(int(time.time()))
        sig = hashlib.sha256((self.app_id + ts + payload + self.secret).encode()).hexdigest()
        r = requests.post(URL, data=payload, timeout=30, headers={
            "Content-Type": "application/json",
            "Authorization": f"SHA256 Credential={self.app_id}, Timestamp={ts}, Signature={sig}",
        })
        r.raise_for_status()
        d = r.json()
        if d.get("errors"):
            raise RuntimeError(f"Shopee API: {d['errors']}")
        return d["data"]

    def buscar(self, palavra: str, ordem: int = MAIS_VENDIDOS, pagina: int = 1, limite: int = 20) -> list[dict]:
        q = """query($kw:String,$sort:Int,$page:Int,$limit:Int){
          productOfferV2(keyword:$kw, sortType:$sort, page:$page, limit:$limit){
            nodes{ itemId productName price priceMin priceMax priceDiscountRate commissionRate
                   imageUrl productLink offerLink sales ratingStar shopName }
          }}"""
        d = self._gql(q, {"kw": palavra, "sort": ordem, "page": pagina, "limit": limite})
        return (d.get("productOfferV2") or {}).get("nodes") or []

    def link_curto(self, url: str, sub_ids: list[str]) -> str:
        """Link de afiliado s.shopee.com.br com Sub IDs (até 5, só letras e números)."""
        q = """mutation($url:String!,$subs:[String]){
          generateShortLink(input:{originUrl:$url, subIds:$subs}){ shortLink }}"""
        subs = ["".join(ch for ch in s if ch.isalnum())[:50] for s in sub_ids][:5]
        d = self._gql(q, {"url": url, "subs": subs})
        return d["generateShortLink"]["shortLink"]


def preco_br(v) -> str:
    try:
        return f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return ""


def para_item(n: dict) -> dict:
    """Converte um nó da API no formato de item usado pelo robô (mesmas colunas das filas CSV)."""
    preco = float(n.get("priceMin") or n.get("price") or 0)
    desc = int(n.get("priceDiscountRate") or 0)
    de = preco / (1 - desc / 100) if 0 < desc < 95 else 0
    return {
        "item_id": str(n.get("itemId")),
        "nome": (n.get("productName") or "").strip(),
        "preco": preco_br(preco),
        "preco_de": preco_br(de) if de else "",
        "desconto": desc,
        "cupom": "",
        "imagem": n.get("imageUrl") or "",
        "url_produto": n.get("productLink") or n.get("offerLink") or "",
        "vendas": int(n.get("sales") or 0),
        "nota": float(n.get("ratingStar") or 0),
        "comissao": float(n.get("commissionRate") or 0),
    }
