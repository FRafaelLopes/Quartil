"""Gera páginas estáticas por categoria (SEO), sitemap.xml e robots.txt em docs/.

A vitrine principal é montada por JavaScript, e buscadores indexam mal conteúdo
dinâmico. Estas páginas trazem as melhores ofertas de cada categoria em HTML
puro, com título e descrição próprios, e linkam de volta para a vitrine filtrada.

Saída:
    docs/categoria/index.html            lista de categorias
    docs/categoria/<slug>/index.html     top ofertas da categoria
    docs/sitemap.xml + docs/robots.txt   (somente se SITE_URL estiver definido)

Com SITE_URL definido, também troca a imagem de compartilhamento (og:image) da vitrine,
de Termos e de Privacidade pelo endereço completo: WhatsApp, Facebook e outros leem o link
sem rodar JavaScript e só mostram a imagem quando ela tem o endereço inteiro.
"""
from __future__ import annotations

import html
import json
import logging
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from affiliate import format_brl
from config import PRICE_BANDS, PROJECT_NAME, PROJECT_TAGLINE, Settings
from models import Product

log = logging.getLogger("quartil.site")

TOP_PER_CATEGORY = 40
TOP_SALES = 10  # selo "Top N" para os mais comprados de toda a vitrine (igual ao app.js)
BAND_BY_ID = {band.id: band for band in PRICE_BANDS}
esc = html.escape
UPSTREAM_REPO = "FRafaelLopes/Quartil"  # projeto original: créditos no rodapé, mesmo em forks
UPSTREAM_OWNER = UPSTREAM_REPO.split("/")[0]
SHARE_IMAGE = "assets/og-image.png"  # 1200x630, a logo do Quartil
# Páginas fixas (não geradas aqui) que têm og:image; o endereço da imagem é completado a cada busca.
STATIC_PAGES = ("index.html", "termos/index.html", "privacidade/index.html")
OG_IMAGE_RE = re.compile(r'(<meta property="og:image" content=")[^"]*(">)')

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https: data:; media-src 'self'; font-src 'self'; connect-src 'self' https://api.github.com; manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{description}">
  {canonical}
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{description}">
  <meta property="og:type" content="website">
  <meta property="og:image" content="{share_image}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="theme-color" content="#0d0c0c">
  <link rel="icon" type="image/svg+xml" href="{root}assets/favicon.svg?v=2">
  <link rel="preload" href="{root}assets/fonts/schibsted-grotesk-400.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="{root}assets/fonts/schibsted-grotesk-600.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="{root}style.css">
  <script src="{root}brilho.js" defer></script>
  <script src="{root}origem.js" defer></script>
  {jsonld}
</head>
<body data-repo="{repo}">
  <header class="topbar">
    <div class="wrap topbar__inner">
      <a class="brand" href="{root}">
        <img class="brand__mark" src="{root}assets/logo-mark.svg" alt="" width="40" height="40">
        <span class="brand__text"><strong class="wordmark">QUARTIL</strong><small>Ofertas medidas</small></span>
      </a>
      <p class="topbar__updated">{updated}</p>
    </div>
  </header>
  <main class="wrap">
    <nav class="crumbs"><a href="{root}">Vitrine</a> › <a href="{root}categoria/">Categorias</a>{crumb}</nav>
    <h1 class="page-title">{heading}</h1>
    <p class="page-lead">{lead}</p>
    {body}
  </main>
{footer}
</body>
</html>
"""

GITHUB_ICON = (
    '<svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true" focusable="false"><path fill="currentColor" '
    'd="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 '
    '1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 '
    '0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 '
    '1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 '
    '1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z"/></svg>'
)


def footer_html(root: str, categories: list[tuple[str, str]], year: int) -> str:
    """Rodapé das páginas estáticas, igual ao da vitrine: categorias, avisos e barra com links legais."""
    links = "".join(f'<a href="{root}categoria/{esc(slug, quote=True)}/">{esc(name)}</a>' for slug, name in categories)
    return f"""  <footer class="footer">
    <div class="wrap footer__top">
      <a class="footer__logo" href="{root}"><img src="{root}assets/logo-mark.svg" alt="" width="44" height="44"><span class="wordmark">QUARTIL</span></a>
      <nav class="footer__cats" aria-label="Categorias no rodapé">{links}</nav>
      <p class="footer__about">Cada produto é comparado só com os mais vendidos da mesma categoria. Abaixo do percentil 15 é <em>Muito Barato</em>, acima do 85 é <em>Muito Caro</em>. <a href="{root}categoria/">Ver ofertas por categoria</a>.</p>
      <p>Alguns links são de afiliado: quem mantém este site pode receber comissão pelas compras, sem custo extra para você. Preços e estoque mudam rápido; confira na Shopee antes de comprar.</p>
      <p class="footer__legal">O Quartil é um projeto independente, sem vínculo oficial com a Shopee. Shopee é marca registrada de seus respectivos donos.</p>
    </div>
    <div class="footer__bar">
      <div class="wrap footer__bar-inner">
        <p class="footer__copy">© {year} Quartil</p>
        <nav class="footer__links" aria-label="Informações legais"><a href="{root}termos/">Termos de uso</a><a href="{root}privacidade/">Política de privacidade</a></nav>
        <p class="footer__credits">
          <a href="https://github.com/{UPSTREAM_REPO}" rel="noopener">{GITHUB_ICON}Código no GitHub</a>
          <a href="https://github.com/{UPSTREAM_OWNER}" rel="noopener">Criado por @{UPSTREAM_OWNER}</a>
        </p>
      </div>
    </div>
  </footer>"""


def _format_updated(iso: str | None) -> str:
    """Mesmo texto do topo da vitrine: data da coleta, ou o aviso de que ela ainda não aconteceu."""
    if iso:
        try:
            return f"Atualizado em {datetime.fromisoformat(iso).strftime('%d/%m/%Y %H:%M')}"
        except ValueError:
            pass
    return "Aguardando a primeira coleta"


def sales_ranks(products: Iterable[Product]) -> dict[str, int]:
    """Posição de cada produto entre os mais vendidos da vitrine inteira; empates dividem a posição.

    Mesma regra do rankBySales do app.js, para o selo "Top N" ser igual na vitrine e aqui."""
    sold = sorted((p for p in products if p.id and p.preco_atual > 0 and p.vendas > 0),
                  key=lambda p: p.vendas, reverse=True)
    ranks: dict[str, int] = {}
    previous: Product | None = None
    for index, product in enumerate(sold, start=1):
        rank = ranks[str(previous.id)] if previous and previous.vendas == product.vendas else index
        ranks[str(product.id)] = rank
        previous = product
    return ranks


def _card(product: Product, rank: int | None = None) -> str:
    band = BAND_BY_ID.get(product.faixa_id, PRICE_BANDS[2])
    url = esc(product.affiliate_url or product.url_limpa, quote=True)
    original = ""
    if product.preco_variavel:
        original = '<span class="card__from">a partir de</span>'
    elif product.preco_original and product.preco_original > product.preco_atual:
        original = f'<s class="card__original">{esc(format_brl(product.preco_original))}</s>'
    discount = ""
    if product.percentual_desconto and not product.preco_variavel:
        discount = f'<span class="card__discount">-{product.percentual_desconto}%</span>'
    top = ""
    if rank and rank <= TOP_SALES:
        top = (f'<span class="sales__top card__top" title="Entre os itens mais comprados atualmente">'
               f'Top {rank}</span>')
    image = ""
    if product.imagem_url:
        image = (f'<img src="{esc(product.imagem_url, quote=True)}" alt="{esc(product.titulo, quote=True)}" '
                 f'loading="lazy" decoding="async" referrerpolicy="no-referrer">')
    social = ""
    if product.avaliacao:
        social += f'<span class="card__stars">★ {product.avaliacao:.1f}</span>'.replace(".", ",")
    if product.vendas_texto:
        social += f"<span>{esc(product.vendas_texto)}</span>"
    shop = " · ".join(filter(None, [product.loja, product.categoria_nome]))
    highlight = ""
    if product.menor_preco_historico:
        highlight = f'<p class="card__highlight">Menor preço em {product.dias_monitorado} dias</p>'
    elif product.variacao_historica_pct is not None and product.variacao_historica_pct <= -10:
        highlight = f'<p class="card__highlight">{abs(product.variacao_historica_pct):.0f}% abaixo do habitual</p>'
    return f"""
    <article class="card">
      <a class="card__media" href="{url}" target="_blank" rel="noopener sponsored">{image}{discount}<span class="badge band--{band.id}">{esc(band.label)}</span>{top}</a>
      <div class="card__body">
        <h2 class="card__title">{esc(product.titulo)}</h2>
        <div class="card__prices">{original if product.preco_variavel else ""}<span class="card__price">{esc(format_brl(product.preco_atual))}</span>{"" if product.preco_variavel else original}</div>
        {highlight}
        {f'<p class="card__social">{social}</p>' if social else ""}
        {f'<p class="card__shop">{esc(shop)}</p>' if shop else ""}
        <div class="card__actions"><a class="btn btn--primary card__open" href="{url}" target="_blank" rel="noopener sponsored">Ver na Shopee</a></div>
      </div>
    </article>"""


def _jsonld(products: list[Product], name: str) -> str:
    items = [{
        "@type": "ListItem",
        "position": index,
        "item": {
            "@type": "Product",
            "name": p.titulo,
            "image": p.imagem_url or None,
            "offers": {"@type": "Offer", "price": f"{p.preco_atual:.2f}", "priceCurrency": "BRL", "url": p.url_limpa},
        },
    } for index, p in enumerate(products[:20], start=1)]
    data = {"@context": "https://schema.org", "@type": "ItemList", "name": name, "itemListElement": items}
    text = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{text}</script>'


def share_image_url(site: str, root: str) -> str:
    """Endereço da imagem de compartilhamento: completo quando se conhece o site, senão relativo."""
    return f"{site}/{SHARE_IMAGE}" if site else f"{root}{SHARE_IMAGE}"


def absolutize_static_share_images(docs: Path, site: str) -> None:
    """Completa o og:image das páginas fixas com o endereço do site (muda só essa linha)."""
    if not site:
        return
    for relative in STATIC_PAGES:
        page = docs / relative
        if not page.exists():
            continue
        text = page.read_text(encoding="utf-8")
        updated = OG_IMAGE_RE.sub(lambda m: f"{m.group(1)}{esc(share_image_url(site, ''), quote=True)}{m.group(2)}", text, count=1)
        if updated != text:
            page.write_text(updated, encoding="utf-8")


def build_site(products: Iterable[Product], stats: list[dict[str, Any]], payload: dict[str, Any], settings: Settings) -> None:
    docs = settings.output_path.parent.parent if settings.output_path.parent.name == "data" else settings.output_path.parent
    base = docs / "categoria"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)

    updated = _format_updated(payload.get("gerado_em_local") or payload.get("gerado_em"))
    site = settings.site_url
    repo = esc(str(payload.get("repo") or ""), quote=True)
    products = list(products)
    ranks = sales_ranks(products)
    by_category: dict[str, list[Product]] = {}
    for product in products:
        by_category.setdefault(product.categoria, []).append(product)

    index_rows = []
    urls = [f"{site}/", f"{site}/categoria/"] if site else []
    pages = []
    for stat in stats:
        items = sorted(by_category.get(stat["slug"], []), key=lambda p: p.score_oportunidade, reverse=True)[:TOP_PER_CATEGORY]
        if items:
            pages.append((stat, items))
    footer_categories = [(stat["slug"], stat["nome"]) for stat, _ in pages]
    year = datetime.now().year
    for stat, items in pages:
        slug = stat["slug"]
        name = stat["nome"]
        cheap = sum(1 for p in items if p.faixa_id in ("muito-barato", "barato"))
        title = f"Ofertas de {name} na Shopee: mais vendidos com preço medido | {PROJECT_NAME}"
        description = (f"{stat['total_itens']} mais vendidos de {name} na Shopee comparados entre si. "
                       f"Preço mediano {format_brl(stat['preco_mediana'])}; {cheap} ofertas abaixo do padrão da categoria.")
        lead = (f"Os {len(items)} melhores achados entre {stat['total_itens']} mais vendidos de {esc(name)}. "
                f"Mediana da categoria: <strong>{esc(format_brl(stat['preco_mediana']))}</strong> "
                f"(de {esc(format_brl(stat['preco_min']))} a {esc(format_brl(stat['preco_max']))}). "
                f'<a href="../../?cat={esc(slug, quote=True)}">Filtrar na vitrine completa →</a>')
        page = PAGE_TEMPLATE.format(
            title=esc(title), description=esc(description, quote=True),
            canonical=f'<link rel="canonical" href="{esc(site)}/categoria/{slug}/">' if site else "",
            share_image=esc(share_image_url(site, "../../"), quote=True),
            jsonld=_jsonld(items, name), root="../../", repo=repo, project=PROJECT_NAME, tagline=esc(PROJECT_TAGLINE),
            updated=updated, crumb=f" › {esc(name)}", heading=f"Ofertas de {esc(name)}", lead=lead,
            body='<section class="grid">' + "".join(_card(p, ranks.get(str(p.id))) for p in items) + "</section>",
            footer=footer_html("../../", footer_categories, year),
        )
        target = base / slug
        target.mkdir(parents=True, exist_ok=True)
        (target / "index.html").write_text(page, encoding="utf-8")
        index_rows.append(
            f'<li><a href="{slug}/"><strong>{esc(name)}</strong></a> · {stat["total_itens"]} produtos · '
            f'<span class="nowrap">mediana {esc(format_brl(stat["preco_mediana"]))}</span></li>'
        )
        if site:
            urls.append(f"{site}/categoria/{slug}/")

    index_page = PAGE_TEMPLATE.format(
        title=esc(f"Categorias | {PROJECT_NAME}"),
        description=esc("Mais vendidos da Shopee por categoria, com preço comparado dentro de cada categoria.", quote=True),
        canonical=f'<link rel="canonical" href="{esc(site)}/categoria/">' if site else "",
        share_image=esc(share_image_url(site, "../"), quote=True),
        jsonld="", root="../", repo=repo, project=PROJECT_NAME, tagline=esc(PROJECT_TAGLINE), updated=updated,
        crumb="", heading="Categorias", lead="Escolha uma categoria para ver os melhores achados entre os mais vendidos.",
        body='<ul class="category-list">' + ("".join(index_rows) or
              "<li>As categorias aparecem aqui depois da primeira coleta de ofertas.</li>") + "</ul>",
        footer=footer_html("../", footer_categories, year),
    )
    (base / "index.html").write_text(index_page, encoding="utf-8")

    absolutize_static_share_images(docs, site)

    robots = docs / "robots.txt"
    sitemap = docs / "sitemap.xml"
    if site:
        lastmod = (payload.get("gerado_em") or "")[:10]
        entries = "".join(f"  <url><loc>{esc(u)}</loc><lastmod>{lastmod}</lastmod></url>\n" for u in urls)
        sitemap.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + entries + "</urlset>\n",
            encoding="utf-8",
        )
        robots.write_text(f"User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n", encoding="utf-8")
    log.info("[Site] %d páginas de categoria geradas%s.", len(index_rows), " + sitemap" if site else "")
