import hashlib
import json

import config
import scraper
import shopee_api

CATEGORY = config.CATEGORIES_BY_SLUG["eletronicos"]

NODE = {
    "itemId": 123, "productName": " Fone  BT ", "priceMin": "49.9", "priceDiscountRate": 50, "sales": 12345,
    "ratingStar": "4.8", "imageUrl": "https://x/i.jpg", "shopName": "Loja", "shopId": 9,
    "productLink": "https://shopee.com.br/x-i.9.123?a=1", "offerLink": "https://s.shopee.com.br/abc",
    "commissionRate": "0.07",
}


class FakeResponse:
    def __init__(self, status, data):
        self.status_code, self._data, self.text = status, data, json.dumps(data)

    def json(self):
        return self._data


class ScriptedSession:
    headers: dict = {}

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, data, headers, timeout):
        self.calls.append((data, headers))
        return self.responses.pop(0)


def _client(responses):
    client = shopee_api.ShopeeAffiliateAPI("APPID", "SECRET", "http://api", min_interval=0)
    client.session = ScriptedSession(responses)
    client._backoff = staticmethod(lambda attempt: 0)
    return client


def test_node_to_product():
    product = shopee_api.node_to_product(NODE, CATEGORY, "fone")
    assert product.titulo == "Fone BT"
    assert product.preco_original == 99.8 and product.percentual_desconto == 50
    assert product.comissao_percentual == 7.0
    assert product.url_limpa == "https://shopee.com.br/product/9/123"
    assert product.vendas_texto == "12,3 mil vendidos"


def test_signature_header_matches_spec():
    ok = FakeResponse(200, {"data": {"productOfferV2": {"nodes": [NODE], "pageInfo": {"hasNextPage": False}}}})
    client = _client([ok])
    client.product_offers(keyword="fone", limit=10)
    body, headers = client.session.calls[0]
    auth = headers["Authorization"]
    timestamp = auth.split("Timestamp=")[1].split(",")[0]
    expected = hashlib.sha256(f"APPID{timestamp}{body.decode()}SECRET".encode()).hexdigest()
    assert auth == f"SHA256 Credential=APPID, Timestamp={timestamp}, Signature={expected}"


def test_rate_limit_retry_and_schema_fallback():
    responses = [
        FakeResponse(200, {"errors": [{"message": "rate", "extensions": {"code": 10030}}]}),
        FakeResponse(200, {"errors": [{"message": 'Cannot query field "price" on type "ProductOfferV2"'}]}),
        FakeResponse(200, {"data": {"productOfferV2": {"nodes": [NODE], "pageInfo": {"hasNextPage": True}}}}),
    ]
    client = _client(responses)
    nodes, has_next = client.product_offers(keyword="fone")
    assert len(nodes) == 1 and has_next
    last_query = json.loads(client.session.calls[-1][0])["query"]
    assert " price " not in last_query.split("nodes {")[1]


def test_auth_error_is_detected():
    client = _client([FakeResponse(200, {"errors": [{"message": "Invalid Signature", "extensions": {"code": 10020}}]})])
    try:
        client.product_offers(keyword="x")
    except shopee_api.ShopeeAPIError as exc:
        assert exc.is_auth_error
    else:
        raise AssertionError("esperava ShopeeAPIError")


def test_generate_short_link_sanitizes_sub_ids():
    client = _client([FakeResponse(200, {"data": {"generateShortLink": {"shortLink": "https://s.shopee.com.br/x"}}})])
    link = client.generate_short_link("https://shopee.com.br/product/1/2", sub_ids=["quar-til!", "casa-cozinha"])
    assert link == "https://s.shopee.com.br/x"
    query = json.loads(client.session.calls[0][0])["query"]
    assert '"quartil"' in query and '"casacozinha"' in query


def test_scraper_extracts_both_json_formats():
    payload = {"data": {"items": [
        {"itemid": 1, "shopid": 2, "item_basic": {
            "itemid": 1, "shopid": 2, "name": "Cabo USB", "price": 1990000, "price_before_discount": 3990000,
            "historical_sold": 2500, "image": "abc", "item_rating": {"rating_star": 4.7}}},
        {"itemid": 3, "shopid": 4, "item_card_displayed_asset": {"name": "Mouse", "image": "def"},
         "item_card_display_price": {"price": 4590000, "discount": "-20%"},
         "item_card_display_sold_count": {"historical_sold_count": 800}},
        {"itemid": 5, "shopid": 6, "name": "Sem preço"},
    ]}}
    products = [scraper.raw_item_to_product(raw, CATEGORY, "kw") for raw in scraper.iter_raw_items(payload)]
    first, second, third = products
    assert first.preco_atual == 19.9 and first.percentual_desconto == 50 and first.avaliacao == 4.7
    assert first.imagem_url == "https://down-br.img.susercontent.com/file/abc"
    assert second.preco_atual == 45.9 and second.percentual_desconto == 20 and second.preco_original == 57.37
    assert third is None


def test_category_quota_is_shared_between_keywords(settings):
    """Cada palavra-chave contribui; a primeira não ocupa a categoria sozinha."""

    class EndlessClient:
        def __init__(self):
            self.next_id = 1000

        def product_offers(self, keyword=None, cat_id=None, sort_type=2, page=1, limit=20):
            nodes = []
            for _ in range(limit):
                self.next_id += 1
                nodes.append({**NODE, "itemId": self.next_id, "productName": f"{keyword} {self.next_id}"})
            return nodes, True

    cfg = config.load_settings(items_per_keyword=30, max_items_per_category=120, api_commission_queries=2)
    products = shopee_api.collect_category(EndlessClient(), CATEGORY, cfg)
    per_keyword = {}
    for product in products:
        per_keyword[product.palavra_chave] = per_keyword.get(product.palavra_chave, 0) + 1
    assert len(products) <= 120
    assert all(per_keyword.get(kw, 0) > 0 for kw in CATEGORY.keywords)
    assert max(per_keyword[kw] for kw in CATEGORY.keywords) <= 30
