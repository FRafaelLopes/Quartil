"""Gera os dados do modo de demonstração da vitrine (abrir o site com ?demo).

Produtos, lojas, preços e comissões são FICTÍCIOS. O próprio motor do Quartil calcula
faixas, notas e histórico, para a demonstração mostrar a vitrine como ela funciona de verdade.
Nenhum link da Shopee é gravado: na demonstração, os botões só avisam que o link é fictício.

Uso: python tools/gerar_demo.py
Grava docs/demo/produtos.json, docs/demo/historico/*.json e docs/demo/img/*.svg.
Não altera a vitrine real (docs/data), as páginas de categoria nem o sitemap.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "docs" / "demo"

# (categoria, emoji, nome, preço base, comissão %)
CATALOG = [
    ("eletronicos", "🎧", "Fone de Ouvido Bluetooth com Case Carregador", 59.9, 8),
    ("eletronicos", "⌚", "Relógio Inteligente Esportivo Tela 1,9\"", 189.9, 6),
    ("eletronicos", "🔊", "Caixa de Som Bluetooth à Prova d'Água 20W", 129.9, 7),
    ("eletronicos", "🔌", "Carregador Turbo USB-C 65W com Cabo", 49.9, 9),
    ("eletronicos", "🎮", "Controle Sem Fio para PC e Celular", 99.9, 6),
    ("eletronicos", "📷", "Câmera Wi-Fi 360° Visão Noturna", 139.9, 7),
    ("eletronicos", "🎙️", "Microfone de Lapela Sem Fio Duplo", 79.9, 8),
    ("eletronicos", "💡", "Lâmpada LED Inteligente RGB Wi-Fi", 34.9, 10),
    ("informatica", "🖱️", "Mouse Sem Fio Silencioso Recarregável", 39.9, 9),
    ("informatica", "⌨️", "Teclado Mecânico Compacto RGB", 169.9, 6),
    ("informatica", "💾", "SSD 480GB SATA III", 199.9, 4),
    ("informatica", "🖥️", "Suporte Articulado para Monitor", 119.9, 7),
    ("informatica", "🔋", "Hub USB-C 7 em 1 com HDMI 4K", 89.9, 8),
    ("informatica", "💻", "Suporte de Notebook em Alumínio Ajustável", 59.9, 9),
    ("casa-cozinha", "🍳", "Jogo de Panelas Antiaderente 5 Peças", 189.9, 7),
    ("casa-cozinha", "🥤", "Garrafa Térmica Inox 1L", 49.9, 10),
    ("casa-cozinha", "🫙", "Kit 10 Potes Herméticos de Vidro", 79.9, 9),
    ("casa-cozinha", "🔪", "Jogo de Facas Inox com Suporte 6 Peças", 69.9, 8),
    ("casa-cozinha", "☕", "Cafeteira Elétrica Programável 1,2L", 149.9, 6),
    ("casa-cozinha", "🧺", "Organizador de Geladeira Transparente Kit 6", 44.9, 11),
    ("beleza", "🧴", "Sérum Facial Vitamina C 30ml", 39.9, 12),
    ("beleza", "💄", "Kit Batom Matte Longa Duração 6 Cores", 29.9, 13),
    ("beleza", "💇", "Escova Secadora 3 em 1", 159.9, 7),
    ("beleza", "🌸", "Perfume Floral Feminino 100ml", 89.9, 10),
    ("beleza", "🪞", "Espelho de Mesa com Luz LED", 54.9, 9),
    ("beleza", "🖌️", "Kit 12 Pincéis de Maquiagem com Estojo", 34.9, 12),
    ("pet", "🐶", "Cama Pet Nuvem Tamanho M", 69.9, 10),
    ("pet", "🐱", "Arranhador Torre para Gatos 3 Andares", 119.9, 8),
    ("pet", "🦴", "Kit Brinquedos Mordedores para Cães", 29.9, 12),
    ("pet", "🥣", "Comedouro Lento para Cães", 24.9, 12),
    ("pet", "🧶", "Fonte Bebedouro Automática para Gatos 2L", 89.9, 9),
    ("ferramentas", "🔧", "Jogo de Chaves Catraca 46 Peças", 89.9, 7),
    ("ferramentas", "🪛", "Parafusadeira a Bateria 12V com Maleta", 189.9, 6),
    ("ferramentas", "📏", "Trena Laser Digital 40m", 99.9, 8),
    ("ferramentas", "🔦", "Lanterna Tática LED Recarregável", 39.9, 11),
    ("ferramentas", "🧰", "Kit Ferramentas Doméstico 129 Peças", 149.9, 7),
]
PALETTE = {
    "eletronicos": ("#ede9fe", "#c4b5fd"), "informatica": ("#e0f2fe", "#93c5fd"),
    "casa-cozinha": ("#fef3c7", "#fcd34d"), "beleza": ("#fce7f3", "#f9a8d4"),
    "pet": ("#dcfce7", "#86efac"), "ferramentas": ("#e5e7eb", "#9ca3af"),
}
STORES = ["Loja Exemplo", "Mega Exemplo", "Casa Modelo", "Tec Fictícia", "Achados Demo"]
DEMO_COPY = "Produto de exemplo do modo de demonstração do Quartil. O link de afiliado aparece aqui na vitrine real."
# Campos com links ou textos de divulgação: não vão para a demonstração.
LINK_FIELDS = ("affiliate_url", "url_limpa", "url", "link", "offer_link", "product_link", "shortlink")


def thumbnail_svg(emoji: str, category: str) -> str:
    light, dark = PALETTE[category]
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" width="400" height="400">'
        f'<defs><radialGradient id="g" cx="30%" cy="25%" r="90%"><stop offset="0" stop-color="{light}"/>'
        f'<stop offset="1" stop-color="{dark}"/></radialGradient></defs>'
        '<rect width="400" height="400" fill="url(#g)"/>'
        '<text x="200" y="210" text-anchor="middle" dominant-baseline="middle" font-size="180" '
        'font-family="Segoe UI Emoji, Apple Color Emoji, Noto Color Emoji, sans-serif">'
        f"{emoji}</text></svg>"
    )


def build_products(day_offset: int = 0):
    import config
    from models import Product, format_sold_text

    products = []
    for i, (slug, _emoji, name, base, commission) in enumerate(CATALOG, start=1):
        for variant in range(2):
            pid = str(900000 + i * 10 + variant)
            item_rng = random.Random(int(pid))  # preço de referência estável por produto
            price = round(base * item_rng.uniform(0.55, 1.6), 2)
            if day_offset:
                # Só ~1 em 4 produtos está de fato mais barato hoje do que nos dias anteriores.
                day_rng = random.Random(int(pid) * 100 + day_offset)
                factor = day_rng.uniform(1.12, 1.3) if (i + variant) % 4 == 0 else day_rng.uniform(0.9, 1.1)
                price = round(price * factor, 2)
            discount = item_rng.choice([0, 0, 15, 20, 30, 40, 50])
            sold = int(item_rng.lognormvariate(7.5, 1.4))
            products.append(Product(
                id=pid,
                titulo=name if variant == 0 else f"{name} – Linha Premium",
                categoria=slug,
                categoria_nome=config.CATEGORIES_BY_SLUG[slug].nome,
                preco_atual=price,
                preco_original=round(price / (1 - discount / 100), 2) if discount else None,
                percentual_desconto=discount,
                vendas=sold,
                vendas_texto=format_sold_text(sold),
                avaliacao=round(item_rng.uniform(4.3, 5.0), 1),
                imagem_url=f"demo/img/{i}.svg",
                loja=item_rng.choice(STORES),
                url_limpa=f"https://shopee.com.br/product/1/{pid}",  # só para o motor; removido no fim
                comissao_percentual=float(commission),
                preco_maximo=round(price * 1.8, 2) if (i + variant) % 9 == 0 else None,
            ))
    return products


def main() -> int:
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        output = work / "docs" / "data" / "produtos.json"
        output.parent.mkdir(parents=True)
        os.environ.update({
            "OUTPUT_PATH": str(output),
            "HISTORY_PATH": str(work / "historico.json"),
            "SHORTLINK_CACHE_PATH": str(work / "cache.json"),
            "TELEGRAM_STATE_PATH": str(work / "telegram.json"),
            "SHOPEE_APP_ID": "demo", "SHOPEE_APP_SECRET": "demo", "SHOPEE_AFFILIATE_TAG": "",
            "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "", "SITE_URL": "",
        })
        import history
        import main as pipeline

        for days_ago in range(8, 0, -1):
            hist = history.PriceHistory(Path(os.environ["HISTORY_PATH"]), today=date.today() - timedelta(days=days_ago))
            hist.record(build_products(day_offset=days_ago))
            hist.save()
        today = build_products()
        pipeline.collect = lambda settings, categories: (today, "api", None)
        if pipeline.main(["--no-telegram"]) != 0:
            print("Falha ao gerar a demonstração.", file=sys.stderr)
            return 1

        data = json.loads(output.read_text(encoding="utf-8"))
        data["demo"] = True
        data["fonte"] = "demonstração"
        for product in data["produtos"]:
            for field in LINK_FIELDS:
                product.pop(field, None)
            product["copy_divulgacao"] = DEMO_COPY
            product.pop("link_tipo", None)

        if DEST.exists():
            shutil.rmtree(DEST)
        (DEST / "img").mkdir(parents=True)
        (DEST / "produtos.json").write_text(pipeline.compact_json(data), encoding="utf-8")
        shutil.copytree(output.parent / "historico", DEST / "historico")

    for i, (slug, emoji, *_rest) in enumerate(CATALOG, start=1):
        (DEST / "img" / f"{i}.svg").write_text(thumbnail_svg(emoji, slug), encoding="utf-8")
    print(f"Demonstração gerada em {DEST.relative_to(ROOT)} ({len(CATALOG) * 2} produtos de exemplo).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
