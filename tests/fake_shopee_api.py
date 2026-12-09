"""Servidor local que imita a Shopee Affiliate Open API (GraphQL).

Usado pelos testes de ponta a ponta: confere a assinatura SHA256 como a API real,
pagina resultados, responde uma vez com limite de pedidos (10030) e gera links curtos.
"""
import hashlib
import json
import random
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_ID, SECRET = "123456", "segredo-simulado"
STATS = {"offers": 0, "shortlinks": 0, "rate_limited": 0, "bad_signature": 0}
_rate_once = {"done": False}
_lock = threading.Lock()


def node(keyword, sort_type, page, i):
    seed = int(hashlib.md5(f"{keyword}|{i}".encode()).hexdigest()[:8], 16)
    rnd = random.Random(seed)
    item_id = 10_000_000 + seed % 89_999_999
    shop_id = 1000 + seed % 9000
    base = rnd.uniform(15, 350)
    price_min = round(base, 2)
    price_max = round(base * (1.6 if seed % 7 == 0 else 1.0), 2)
    return {
        "itemId": item_id,
        "productName": f"{keyword.title()} Modelo {i + 1} Original",
        "price": str(price_min), "priceMin": str(price_min), "priceMax": str(price_max),
        "priceDiscountRate": rnd.choice([0, 0, 10, 25, 40]),
        "sales": max(1, int(60000 / (i + 1)) - rnd.randint(0, 200)),
        "ratingStar": f"{rnd.uniform(4.1, 5.0):.1f}",
        "imageUrl": f"https://cf.shopee.com.br/file/br-11134207-simulado{item_id}",
        "shopName": rnd.choice(["Loja Oficial", "Mega Store BR", "Casa & Cia", "TecBR"]),
        "shopId": shop_id,
        "productLink": f"https://shopee.com.br/product/{shop_id}/{item_id}",
        "offerLink": f"https://s.shopee.com.br/off{item_id}",
        "commissionRate": f"{rnd.choice([0.03, 0.05, 0.07, 0.1, 0.12]):.2f}",
        "productCatIds": [100001],
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        auth = self.headers.get("Authorization", "")
        m = re.fullmatch(r"SHA256 Credential=(\w+), Timestamp=(\d+), Signature=([0-9a-f]{64})", auth)
        expected = m and hashlib.sha256(f"{m.group(1)}{m.group(2)}{raw.decode()}{SECRET}".encode()).hexdigest()
        if not m or m.group(1) != APP_ID or m.group(3) != expected:
            with _lock:
                STATS["bad_signature"] += 1
            return self.reply({"errors": [{"message": "Invalid Signature", "extensions": {"code": 10020}}]})
        query = json.loads(raw)["query"]
        if "generateShortLink" in query:
            origin = re.search(r'originUrl: "([^"]+)"', query).group(1)
            with _lock:
                STATS["shortlinks"] += 1
            code = hashlib.md5(origin.encode()).hexdigest()[:10]
            return self.reply({"data": {"generateShortLink": {"shortLink": f"https://s.shopee.com.br/{code}"}}})
        with _lock:
            if not _rate_once["done"] and STATS["offers"] == 5:
                _rate_once["done"] = True
                STATS["rate_limited"] += 1
                return self.reply({"errors": [{"message": "rate limit", "extensions": {"code": 10030}}]})
            STATS["offers"] += 1
        keyword = (re.search(r'keyword: "([^"]*)"', query) or [None, "geral"])[1]
        sort_type = int(re.search(r"sortType: (\d+)", query).group(1))
        page = int(re.search(r"page: (\d+)", query).group(1))
        limit = int(re.search(r"limit: (\d+)", query).group(1))
        start = (page - 1) * limit
        nodes = [node(keyword, sort_type, page, i) for i in range(start, start + limit)]
        return self.reply({"data": {"productOfferV2": {"nodes": nodes, "pageInfo": {"page": page, "limit": limit, "hasNextPage": page < 4}}}})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler)
    srv.serve_forever()
