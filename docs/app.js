(() => {
  "use strict";

  /* Modo de demonstração (endereço com ?demo): produtos fictícios em docs/demo, sem nenhum link real. */
  const DEMO = new URLSearchParams(location.search).has("demo");
  const DATA_URL = DEMO ? "demo/produtos.json" : "data/produtos.json";
  const DEMO_LINK_MESSAGE = "Demonstração: os produtos são fictícios, então este botão não abre nenhum link.";
  const PAGE_SIZE = 48;
  const VERSION_URL = "versao.json";
  const UPSTREAM_REPO = "FRafaelLopes/Quartil";
  const UPDATE_CHECK_HOURS = 6;
  const DEFAULT_BANDS = [
    { id: "muito-barato", label: "Muito Barato", emoji: "🔥" },
    { id: "barato", label: "Barato", emoji: "💚" },
    { id: "mediano", label: "Mediano", emoji: "🟡" },
    { id: "caro", label: "Caro", emoji: "🟠" },
    { id: "muito-caro", label: "Muito Caro", emoji: "🔴" },
  ];

  const state = {
    products: [],
    bands: DEFAULT_BANDS,
    categories: [],
    query: "",
    category: "",
    activeBands: new Set(),
    sort: "oportunidade",
    promoter: false,
    filtered: [],
    shown: PAGE_SIZE,
    update: null,
    percentis: [],
    openProduct: null,
    pendingProduct: "",
    favorites: new Set(),
    onlyFavorites: false,
    byId: new Map(),
    terms: [],
  };
  const canShare = typeof navigator.share === "function";

  const $ = (selector) => document.querySelector(selector);
  const el = {
    updated: $("#updated"),
    total: $("#stat-total"),
    categories: $("#stat-categories"),
    hot: $("#stat-hot"),
    discount: $("#stat-discount"),
    search: $("#search"),
    category: $("#category"),
    sort: $("#sort"),
    bands: $("#bands"),
    reset: $("#reset"),
    promoter: $("#promoter"),
    filtersToggle: $("#filters-toggle"),
    filters: $(".filters"),
    filtersSheet: $("#filters-sheet"),
    filtersApply: $("#filters-apply"),
    catnav: $("#catnav"),
    searchForm: $("#searchbar"),
    insight: $("#insight"),
    info: $("#results-info"),
    grid: $("#grid"),
    empty: $("#empty"),
    more: $("#load-more"),
    toast: $("#toast"),
    update: $("#update"),
    updateText: $("#update-text"),
    updateLink: $("#update-link"),
    updateNotes: $("#update-notes"),
    setup: $("#setup"),
    onlyFav: $("#only-fav"),
    favCount: $("#fav-count"),
    pdp: $("#pdp"),
    pdpClose: $("#pdp-close"),
    pdpChart: $("#pdp-chart"),
    pdpChartText: $("#pdp-chart-text"),
    pdpTable: $("#pdp-table"),
    pdpTableWrap: $("#pdp-table-wrap"),
    pdpRulerTrack: $("#pdp-ruler-track"),
    pdpRulerMarker: $("#pdp-ruler-marker"),
    pdpRulerText: $("#pdp-ruler-text"),
    template: $("#card-template"),
  };

  const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  const integer = new Intl.NumberFormat("pt-BR");
  const dateTime = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

  const normalize = (text) =>
    String(text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

  const bandById = (id) => state.bands.find((band) => band.id === id) || null;

  /* Só aceita https em domínios da Shopee para links e https para imagens. */
  const LINK_HOSTS = ["shopee.com.br", "shope.ee"];
  function safeUrl(value, { shopeeOnly = true } = {}) {
    try {
      const url = new URL(String(value || ""), shopeeOnly ? undefined : location.href);
      if (url.protocol !== "https:" && !(!shopeeOnly && url.origin === location.origin)) return "";
      if (shopeeOnly && !LINK_HOSTS.some((h) => url.hostname === h || url.hostname.endsWith(`.${h}`))) return "";
      return url.href;
    } catch {
      return "";
    }
  }

  /* ------------------------------------------------------------------ load */
  async function load() {
    try {
      const response = await fetch(`${DATA_URL}?t=${Date.now()}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      init(await response.json());
    } catch (error) {
      el.updated.textContent = "Não foi possível carregar as ofertas.";
      el.grid.replaceChildren();
      el.info.textContent = `Erro ao ler ${DATA_URL}: ${error.message}`;
    }
  }

  /* Um fork novo herda as ofertas do repositório original, com os links de afiliado de lá.
     Até a primeira busca do próprio fork, a vitrine dele fica vazia e mostra o aviso de configuração. */
  function isForeignData(dataRepo) {
    const repo = siteRepository();
    return Boolean(repo && dataRepo && String(dataRepo).toLowerCase() !== repo.toLowerCase());
  }

  function init(data) {
    if (!DEMO && isForeignData(data.repo)) {
      data = { ...data, produtos: [], categorias: [], total_produtos: 0, gerado_em: null, gerado_em_local: null, fonte: null };
    }
    state.bands = Array.isArray(data.faixas) && data.faixas.length ? data.faixas : DEFAULT_BANDS;
    state.categories = Array.isArray(data.categorias) ? data.categorias : [];
    state.percentis = Array.isArray(data.percentis) ? data.percentis : [];
    state.products = (Array.isArray(data.produtos) ? data.produtos : [])
      .filter((p) => p && p.id && Number(p.preco_atual) > 0)
      .map((p) => ({
        ...p,
        preco_atual: Number(p.preco_atual),
        preco_original: p.preco_original ? Number(p.preco_original) : null,
        percentual_desconto: Number(p.percentual_desconto) || 0,
        vendas: Number(p.vendas) || 0,
        relevancia: Number(p.relevancia) || 1e9,
        percentil_categoria: p.percentil_categoria == null ? 50 : Number(p.percentil_categoria),
        score_oportunidade: Number(p.score_oportunidade) || 0,
        comissao_estimada: p.comissao_estimada == null ? null : Number(p.comissao_estimada),
        variacao_historica_pct: p.variacao_historica_pct == null ? null : Number(p.variacao_historica_pct),
        _search: normalize(`${p.titulo} ${p.loja || ""} ${p.categoria_nome} ${p.palavra_chave || ""}`),
      }));
    rankBySales(state.products);
    /* Os cartões guardam só o id; os cliques acham o produto por aqui. */
    state.byId = new Map(state.products.map((p) => [String(p.id), p]));

    renderSummary(data);
    /* Sem nenhuma oferta coletada: a busca ainda não começou, quase sempre por falta da chave da API. */
    const waitingForKey = state.products.length === 0;
    el.setup.hidden = !waitingForKey;
    document.body.classList.toggle("is-setup", waitingForKey);
    if (waitingForKey) { linkRepoPages(); showRunStatus(); }
    renderCategoryOptions();
    renderCategoryNav();
    renderBandChips();
    readUrlState();
    bindEvents();
    applyFilters();
    checkForUpdate();
    const shared = state.products.find((p) => String(p.id) === state.pendingProduct);
    if (shared) openProduct(shared);
  }

  /* --------------------------------------------------------------- summary */
  function renderSummary(data) {
    const generated = data.gerado_em ? new Date(data.gerado_em) : null;
    el.updated.textContent = DEMO
      ? "Dados de exemplo (demonstração)"
      : generated && !Number.isNaN(generated.getTime())
      ? `Atualizado em ${dateTime.format(generated)}`
      : "Aguardando a primeira coleta";

    const products = state.products;
    el.total.textContent = integer.format(products.length);
    el.categories.textContent = integer.format(new Set(products.map((p) => p.categoria)).size);
    el.hot.textContent = integer.format(products.filter((p) => p.faixa_id === "muito-barato").length);
    const maxDiscount = products.reduce((max, p) => Math.max(max, p.percentual_desconto), 0);
    el.discount.textContent = maxDiscount ? `${maxDiscount}%` : "–";
  }

  function renderCategoryOptions() {
    const counts = new Map();
    for (const product of state.products) {
      const entry = counts.get(product.categoria) || { nome: product.categoria_nome, n: 0 };
      entry.n += 1;
      counts.set(product.categoria, entry);
    }
    const ordered = state.categories.length
      ? state.categories.filter((c) => counts.has(c.slug)).map((c) => [c.slug, counts.get(c.slug)])
      : [...counts.entries()].sort((a, b) => a[1].nome.localeCompare(b[1].nome, "pt-BR"));
    for (const [slug, info] of ordered) {
      const option = document.createElement("option");
      option.value = slug;
      option.textContent = `${info.nome} (${info.n})`;
      el.category.append(option);
    }
  }

  /* Barra de categorias do cabeçalho: espelha o <select id="category">. */
  function renderCategoryNav() {
    el.catnav.replaceChildren();
    for (const option of el.category.options) {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "catnav__item";
      item.dataset.category = option.value;
      item.textContent = option.value ? option.textContent.replace(/\s\(\d+\)$/, "") : "Todas";
      el.catnav.append(item);
    }
    renderFooterCategories();
  }

  /* Rodapé: links das categorias (abrem a vitrine filtrada) e o ano atual. */
  function renderFooterCategories() {
    const year = $("#footer-year");
    if (year) year.textContent = String(new Date().getFullYear());
    const nav = $("#footer-cats");
    if (!nav) return;
    nav.replaceChildren();
    for (const option of el.category.options) {
      if (!option.value) continue;
      const link = document.createElement("a");
      link.href = `?${[DEMO ? "demo" : "", `cat=${encodeURIComponent(option.value)}`].filter(Boolean).join("&")}`;
      link.dataset.category = option.value;
      link.textContent = option.textContent.replace(/\s\(\d+\)$/, "");
      nav.append(link);
    }
  }

  function updateCategoryNav() {
    for (const item of el.catnav.querySelectorAll(".catnav__item")) {
      const active = item.dataset.category === state.category;
      item.setAttribute("aria-current", String(active));
      if (active && item.scrollIntoView && item.offsetParent) {
        item.scrollIntoView({ block: "nearest", inline: "nearest" });
      }
    }
  }

  function renderBandChips() {
    el.bands.replaceChildren();
    for (const band of state.bands) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `chip band--${band.id}`;
      chip.dataset.band = band.id;
      chip.setAttribute("aria-pressed", "false");
      const box = document.createElement("span");
      box.className = "chip__box";
      box.setAttribute("aria-hidden", "true");
      const label = document.createElement("span");
      label.textContent = band.label;
      const count = document.createElement("span");
      count.className = "chip__count";
      chip.append(box, label, count);
      el.bands.append(chip);
    }
  }

  function updateBandCounts() {
    /* Uma passada só pela lista, contando todas as faixas de uma vez. */
    const counts = new Map();
    for (const p of state.products) {
      if (matchesQuery(p) && matchesCategory(p) && matchesFavorite(p)) counts.set(p.faixa_id, (counts.get(p.faixa_id) || 0) + 1);
    }
    for (const chip of el.bands.querySelectorAll(".chip")) {
      const n = counts.get(chip.dataset.band) || 0;
      chip.querySelector(".chip__count").textContent = integer.format(n);
      chip.setAttribute("aria-pressed", String(state.activeBands.has(chip.dataset.band)));
    }
  }

  /* ---------------------------------------------------------------- filters */
  /* As palavras da busca são preparadas uma vez por filtragem (em applyFilters), não uma vez por produto. */
  const matchesQuery = (p) => state.terms.every((term) => p._search.includes(term));
  const matchesCategory = (p) => !state.category || p.categoria === state.category;
  const matchesBand = (p) => state.activeBands.size === 0 || state.activeBands.has(p.faixa_id);
  const matchesFavorite = (p) => !state.onlyFavorites || state.favorites.has(String(p.id));

  const sorters = {
    relevancia: (a, b) => b.vendas - a.vendas || a.relevancia - b.relevancia,
    "preco-asc": (a, b) => a.preco_atual - b.preco_atual || b.vendas - a.vendas,
    desconto: (a, b) => b.percentual_desconto - a.percentual_desconto || a.preco_atual - b.preco_atual,
    percentil: (a, b) => a.percentil_categoria - b.percentil_categoria || b.vendas - a.vendas,
    oportunidade: (a, b) => b.score_oportunidade - a.score_oportunidade || b.vendas - a.vendas,
    queda: (a, b) => (a.variacao_historica_pct ?? 999) - (b.variacao_historica_pct ?? 999) || b.score_oportunidade - a.score_oportunidade,
    comissao: (a, b) => (b.comissao_estimada ?? -1) - (a.comissao_estimada ?? -1) || b.score_oportunidade - a.score_oportunidade,
  };

  function applyFilters({ resetPaging = true } = {}) {
    if (resetPaging) state.shown = PAGE_SIZE;
    state.terms = normalize(state.query).split(/\s+/).filter(Boolean);
    const sorter = sorters[state.sort] || sorters.oportunidade;
    state.filtered = state.products.filter((p) => matchesQuery(p) && matchesCategory(p) && matchesBand(p) && matchesFavorite(p)).sort(sorter);
    updateBandCounts();
    updateCategoryNav();
    updateFiltersToggle();
    renderInsight();
    renderGrid();
    writeUrlState();
  }

  function renderInsight() {
    const stats = state.categories.find((c) => c.slug === state.category);
    if (!stats) {
      el.insight.hidden = true;
      return;
    }
    el.insight.replaceChildren();
    const text = document.createElement("div");
    const methodNote = {
      percentil: "régua por percentis",
      razao_mediana: "poucos itens: comparação com a mediana",
      uniforme: "todos com o mesmo preço",
    }[stats.metodo] || "";
    const parts = [
      ["Categoria", stats.nome],
      ["Itens", integer.format(stats.total_itens)],
      ["Mínimo", brl.format(stats.preco_min)],
      ["Mediana", brl.format(stats.preco_mediana)],
      ["Máximo", brl.format(stats.preco_max)],
    ];
    parts.forEach(([label, value], index) => {
      if (index) text.append(" · ");
      text.append(`${label}: `);
      const strong = document.createElement("strong");
      strong.textContent = value;
      text.append(strong);
    });
    if (methodNote) text.append(` (${methodNote})`);

    const bar = document.createElement("div");
    bar.className = "insight__bar";
    const distribution = stats.distribuicao || {};
    const total = Object.values(distribution).reduce((sum, n) => sum + n, 0) || 1;
    for (const band of state.bands) {
      const n = distribution[band.id] || 0;
      if (!n) continue;
      const segment = document.createElement("span");
      segment.className = `band--${band.id}`;
      segment.style.width = `${(n / total) * 100}%`;
      segment.style.background = "var(--c)";
      segment.title = `${band.label}: ${n}`;
      bar.append(segment);
    }
    el.insight.append(text, bar);
    el.insight.hidden = false;
  }

  /* ------------------------------------------------------------------ cards */
  const productUrl = (product) =>
    DEMO ? "#demo" : safeUrl(product.affiliate_url) || safeUrl(product.url_limpa) || "https://shopee.com.br/";

  const shareText = (product) =>
    product.copy_divulgacao || `${product.titulo}\n${brl.format(product.preco_atual)}\n${productUrl(product)}`;

  function fillPrices(container, product) {
    container.replaceChildren();
    if (product.preco_variavel) {
      const from = document.createElement("span");
      from.className = "card__from";
      from.textContent = "a partir de";
      container.append(from);
    }
    const price = document.createElement("span");
    price.className = "card__price";
    price.textContent = brl.format(product.preco_atual);
    container.append(price);
    if (!product.preco_variavel && product.preco_original && product.preco_original > product.preco_atual) {
      const original = document.createElement("s");
      original.className = "card__original";
      original.textContent = brl.format(product.preco_original);
      container.append(original);
    }
  }

  function fillSocial(container, product) {
    container.replaceChildren();
    if (product.avaliacao) {
      const stars = document.createElement("span");
      stars.className = "card__stars";
      stars.textContent = `★ ${Number(product.avaliacao).toFixed(1).replace(".", ",")}`;
      container.append(stars);
    }
    if (product.vendas_texto) {
      const sold = document.createElement("span");
      sold.textContent = product.vendas_texto;
      container.append(sold);
    }
    return container.childElementCount > 0;
  }

  function highlightText(product) {
    if (product.menor_preco_historico) return `Menor preço em ${product.dias_monitorado} dias`;
    if (product.variacao_historica_pct != null && product.variacao_historica_pct <= -10) {
      return `${Math.abs(Math.round(product.variacao_historica_pct))}% abaixo do habitual`;
    }
    return "";
  }

  /* Oportunidade de venda: quanto o produto sai, pelas vendas e pela posição entre os mais comprados. */
  const SALES_LEVELS = ["Extremamente baixa", "Baixa", "Média", "Alta", "Muito alta", "Extremamente alta"];
  const SALES_STEPS = [50, 500, 2000, 10000, 50000]; /* vendas a partir das quais sobe um nível */
  const TOP_SALES = 10;

  /* Posição de cada produto entre os mais vendidos da vitrine (empates dividem a posição). */
  function rankBySales(products) {
    const sold = products.filter((p) => p.vendas > 0).sort((a, b) => b.vendas - a.vendas);
    sold.forEach((p, i) => {
      p._rankVendas = i > 0 && sold[i - 1].vendas === p.vendas ? sold[i - 1]._rankVendas : i + 1;
    });
  }

  function salesLevel(product) {
    let level = SALES_STEPS.filter((step) => product.vendas >= step).length;
    const rank = product._rankVendas;
    if (rank && rank <= 3) level = 5;
    else if (rank && rank <= TOP_SALES) level = Math.max(level, 4);
    return level;
  }

  function fillSales(container, product) {
    container.hidden = !(product.vendas > 0);
    if (container.hidden) return;
    const level = salesLevel(product);
    container.dataset.level = String(level);
    container.querySelector("#pdp-sales-level").textContent = SALES_LEVELS[level];
    container.querySelectorAll(".sales__meter i").forEach((bar, i) => bar.classList.toggle("is-on", i <= level));
    const rank = product._rankVendas;
    const rankLine = container.querySelector("#pdp-sales-rank");
    rankLine.hidden = !(rank && rank <= TOP_SALES);
    container.querySelector("#pdp-sales-top").textContent = `Top ${rank}`;
  }

  /* Nota de oportunidade e comissão estimada: etiquetas no card, quadros na tela de detalhes. */
  function linkWarning(product) {
    if (DEMO) return "";
    if (product.link_tipo === "sem_comissao") return "Link SEM comissão: configure a tag de afiliado ou a API.";
    if (product.link_tipo === "rastreio") return "Link de rastreio: a comissão depende da Shopee reconhecer a sua tag.";
    return "";
  }

  function fillPromoter(container, product, detailed) {
    container.replaceChildren();
    const score = Math.round(product.score_oportunidade);
    const pct = Number(product.comissao_percentual);
    const money = product.comissao_estimada != null ? `~${brl.format(product.comissao_estimada)}` : "sem dado";
    const metric = (label, value, extra) => {
      const box = document.createElement("span");
      box.className = "metric";
      const name = document.createElement("span");
      name.className = "metric__label";
      name.textContent = label;
      const strong = document.createElement("strong");
      strong.className = "metric__value";
      strong.textContent = value;
      box.append(name, strong);
      if (extra) {
        const small = document.createElement("span");
        small.className = "metric__extra";
        small.textContent = extra;
        box.append(small);
      }
      return box;
    };
    if (detailed) {
      const scoreBox = metric("Nota de oportunidade", `${score}/100`);
      const meter = document.createElement("span");
      meter.className = "metric__meter";
      const fill = document.createElement("span");
      fill.style.width = `${Math.max(0, Math.min(100, score))}%`;
      meter.append(fill);
      scoreBox.append(meter);
      container.append(scoreBox, metric("Comissão estimada", money, pct > 0 ? `${String(pct).replace(".", ",")}% do preço` : ""));
    } else {
      container.append(metric("Nota", `${score}`), metric("Comissão", money));
    }
    /* No card só o aviso grave (sem comissão); na tela de detalhes, todos. */
    const warning = detailed || product.link_tipo === "sem_comissao" ? linkWarning(product) : "";
    if (warning) {
      const note = document.createElement("span");
      note.className = "metric__warning";
      note.textContent = warning;
      container.append(note);
    }
  }

  function setBadge(badge, band) {
    badge.className = "badge";
    if (band) {
      badge.classList.add(`band--${band.id}`);
      badge.textContent = band.label;
      badge.hidden = false;
    } else {
      badge.hidden = true;
    }
  }

  /* Clique simples abre os detalhes; Ctrl/Cmd/botão do meio continua abrindo a Shopee. */
  const isPlainClick = (event) => event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey;

  /* As primeiras fotos aparecem sem rolar: carregam já, e a primeira com prioridade (ela define
     quando a página parece pronta). As demais continuam carregando só ao chegar perto da tela. */
  const EAGER_IMAGES = 4;

  function buildCard(product, index = Infinity) {
    const node = el.template.content.firstElementChild.cloneNode(true);
    const band = bandById(product.faixa_id);
    const url = productUrl(product);

    node.dataset.id = String(product.id);
    if (product.desatualizado) node.classList.add("card--stale");

    const fav = node.querySelector(".fav");
    fav.dataset.id = String(product.id);
    setFavoriteButton(fav, state.favorites.has(String(product.id)));

    if (canShare) node.querySelector(".card__share").hidden = false;

    const media = node.querySelector(".card__media");
    media.href = url;
    const img = media.querySelector("img");
    const imageUrl = safeUrl(product.imagem_url, { shopeeOnly: false });
    if (imageUrl) {
      if (index < EAGER_IMAGES) img.loading = "eager";
      if (index === 0) img.fetchPriority = "high";
      img.src = imageUrl;
      img.alt = product.titulo;
    } else {
      img.remove();
    }
    const discount = media.querySelector(".card__discount");
    if (product.percentual_desconto > 0 && !product.preco_variavel) {
      discount.textContent = `-${product.percentual_desconto}%`;
      discount.hidden = false;
    }
    setBadge(media.querySelector(".badge"), band);
    const top = media.querySelector(".card__top");
    if (product._rankVendas && product._rankVendas <= TOP_SALES) {
      top.textContent = `Top ${product._rankVendas}`;
      top.title = "Entre os itens mais comprados atualmente";
      top.hidden = false;
    }

    const details = node.querySelector(".card__details");
    details.textContent = product.titulo;
    details.title = product.titulo;

    fillPrices(node.querySelector(".card__prices"), product);
    const social = node.querySelector(".card__social");
    if (!fillSocial(social, product)) social.remove();

    const shop = node.querySelector(".card__shop");
    const shopText = [product.loja, product.categoria_nome].filter(Boolean).join(" · ");
    if (shopText) {
      shop.textContent = shopText;
      shop.title = shopText;
    } else {
      shop.remove();
    }

    const highlight = node.querySelector(".card__highlight");
    highlight.textContent = highlightText(product);
    highlight.hidden = !highlight.textContent;

    const promoter = node.querySelector(".card__promoter");
    if (state.promoter) {
      fillPromoter(promoter, product, false);
      promoter.hidden = false;
    }

    const position = node.querySelector(".card__position");
    if (product.percentil_categoria != null && band) {
      const cheaperThan = Math.max(0, Math.round(100 - product.percentil_categoria));
      position.textContent = product.desatualizado
        ? "Dados da coleta anterior"
        : `Mais barato que ~${cheaperThan}% da categoria`;
    } else {
      position.remove();
    }

    node.querySelector(".card__open").href = url;
    return node;
  }

  /* Um único ouvinte para todos os cartões: menos memória e cartões montados mais rápido. */
  function handleGridClick(event) {
    const target = event.target instanceof Element ? event.target : null;
    const card = target && target.closest(".card");
    const product = card && state.byId.get(card.dataset.id);
    if (!product) return;
    if (target.closest(".fav")) toggleFavorite(product);
    else if (target.closest(".card__share")) shareProduct(product);
    else if (target.closest(".card__details")) openProduct(product);
    else if (target.closest(".card__copy-link")) copyText(productUrl(product), "Link copiado!");
    else if (target.closest(".card__copy-text")) copyText(shareText(product), "Texto copiado! É só colar no grupo.");
    else if (target.closest(".card__media") && isPlainClick(event)) {
      event.preventDefault();
      openProduct(product);
    }
  }

  /* ------------------------------------------------------- tela do produto */
  const HISTORY_DIR = DEMO ? "demo/historico" : "data/historico";
  const SLUG_PATTERN = /^[a-z0-9-]{1,60}$/;
  const historyCache = new Map();
  const shortDate = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", timeZone: "UTC" });
  const longDate = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "long", year: "numeric", timeZone: "UTC" });
  const DAY_MS = 86400000;

  function loadCategoryHistory(slug) {
    if (!SLUG_PATTERN.test(slug || "")) return Promise.resolve({});
    if (!historyCache.has(slug)) {
      const request = fetch(`${HISTORY_DIR}/${slug}.json`, { cache: "no-cache" })
        .then((response) => (response.ok ? response.json() : {}))
        .catch(() => ({}));
      historyCache.set(slug, request);
    }
    return historyCache.get(slug);
  }

  /* Pontos [timestamp UTC, preço] válidos e ordenados. */
  function cleanSeries(raw) {
    if (!Array.isArray(raw)) return [];
    const points = [];
    for (const point of raw) {
      if (!Array.isArray(point) || point.length !== 2) continue;
      const time = Date.parse(`${point[0]}T00:00:00Z`);
      const price = Number(point[1]);
      if (Number.isFinite(time) && Number.isFinite(price) && price > 0) points.push([time, price]);
    }
    return points.sort((a, b) => a[0] - b[0]);
  }

  function openProduct(product) {
    const dialog = el.pdp;
    if (!dialog || typeof dialog.showModal !== "function") {
      window.open(productUrl(product), "_blank", "noopener");
      return;
    }
    state.openProduct = product.id;
    const band = bandById(product.faixa_id);
    const url = productUrl(product);
    const $p = (id) => dialog.querySelector(`#${id}`);

    $p("pdp-media").href = url;
    const img = $p("pdp-img");
    const imageUrl = safeUrl(product.imagem_url, { shopeeOnly: false });
    img.hidden = !imageUrl;
    img.src = imageUrl || "";
    img.alt = imageUrl ? product.titulo : "";
    const discount = $p("pdp-discount");
    discount.hidden = !(product.percentual_desconto > 0 && !product.preco_variavel);
    discount.textContent = `-${product.percentual_desconto}%`;

    $p("pdp-crumb").textContent = [product.categoria_nome, product.loja].filter(Boolean).join(" · ");
    $p("pdp-title").textContent = product.titulo;
    const social = $p("pdp-social");
    social.hidden = !fillSocial(social, product);
    fillPrices($p("pdp-prices"), product);
    setBadge($p("pdp-badge"), band);
    const highlight = $p("pdp-highlight");
    highlight.textContent = highlightText(product);
    highlight.hidden = !highlight.textContent;
    fillSales($p("pdp-sales"), product);
    const promoter = $p("pdp-promoter");
    if (state.promoter) fillPromoter(promoter, product, true);
    promoter.hidden = !state.promoter;

    $p("pdp-open").href = url;
    $p("pdp-copy-link").onclick = () => copyText(url, "Link copiado!");
    $p("pdp-copy-text").onclick = () => copyText(shareText(product), "Texto copiado! É só colar no grupo.");
    const favButton = $p("pdp-fav");
    favButton.dataset.id = String(product.id);
    setFavoriteButton(favButton, state.favorites.has(String(product.id)));
    favButton.onclick = () => toggleFavorite(product);
    const shareButton = $p("pdp-share");
    shareButton.hidden = !canShare;
    shareButton.onclick = () => shareProduct(product);
    const alertButton = $p("pdp-alert");
    alertButton.hidden = !state.promoter;
    alertButton.onclick = () => createAlert(product);

    renderRuler(product, band);
    renderChartPlaceholder("Carregando histórico…");
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    writeUrlState();

    loadCategoryHistory(product.categoria).then((history) => {
      if (state.openProduct !== product.id) return;
      renderHistory(product, cleanSeries(history && history[product.id]));
    });
  }

  function renderRuler(product, band) {
    const track = el.pdpRulerTrack;
    const marker = el.pdpRulerMarker;
    const text = el.pdpRulerText;
    const cuts = Array.isArray(state.percentis) && state.percentis.length === 4 ? state.percentis.map(Number) : [15, 35, 65, 85];
    const edges = [0, ...cuts, 100];
    track.replaceChildren();
    state.bands.forEach((item, index) => {
      const segment = document.createElement("span");
      segment.className = `band--${item.id}`;
      segment.style.flexGrow = String(Math.max(1, edges[index + 1] - edges[index]));
      segment.title = item.label;
      track.append(segment);
    });

    const stats = state.categories.find((c) => c.slug === product.categoria);
    if (product.percentil_categoria == null || !band) {
      marker.hidden = true;
      text.textContent = "Ainda não há produtos suficientes nesta categoria para comparar o preço.";
      return;
    }
    const position = Math.min(100, Math.max(0, Number(product.percentil_categoria)));
    marker.hidden = false;
    /* Nas pontas a bolinha encosta na borda, sem ficar cortada pela metade. */
    marker.style.left = `clamp(8px, ${position}%, calc(100% - 8px))`;
    const cheaperThan = Math.max(0, Math.round(100 - position));
    const name = (product.categoria_nome || "").toLowerCase();
    let sentence = `${band.label}: mais barato que ~${cheaperThan}% dos mais vendidos de ${name || "sua categoria"}.`;
    if (stats && Number(stats.preco_mediana) > 0) {
      sentence += ` Preço típico da categoria: ${brl.format(Number(stats.preco_mediana))}.`;
    }
    text.textContent = sentence;
  }

  function renderChartPlaceholder(message) {
    el.pdpChart.replaceChildren();
    el.pdpChart.classList.add("chart--empty");
    el.pdpChartText.textContent = message;
    el.pdpTableWrap.hidden = true;
  }

  function renderHistory(product, series) {
    if (series.length < 2) {
      renderChartPlaceholder(series.length === 1
        ? "O Quartil começou a acompanhar este produto agora. O gráfico aparece a partir do segundo dia."
        : "Ainda não há histórico de preço para este produto.");
      return;
    }
    el.pdpChart.classList.remove("chart--empty");
    drawChart(el.pdpChart, series);

    const prices = series.map((point) => point[1]);
    const low = Math.min(...prices);
    const lowPoint = series.find((point) => point[1] === low);
    const days = Math.round((series[series.length - 1][0] - series[0][0]) / DAY_MS) + 1;
    el.pdpChartText.textContent =
      `Menor preço em ${days} dias: ${brl.format(low)} (${shortDate.format(lowPoint[0])}). ` +
      `Maior: ${brl.format(Math.max(...prices))}. Hoje: ${brl.format(product.preco_atual)}.`;

    const rows = document.createDocumentFragment();
    for (const [time, price] of [...series].reverse()) {
      const row = document.createElement("tr");
      const day = document.createElement("td");
      day.textContent = longDate.format(time);
      const value = document.createElement("td");
      value.textContent = brl.format(price);
      row.append(day, value);
      rows.append(row);
    }
    el.pdpTable.replaceChildren(rows);
    el.pdpTableWrap.hidden = false;
  }

  /* Gráfico de linha simples em SVG, com linha-guia e dica ao passar o mouse ou usar as setas. */
  function drawChart(container, series) {
    const SVG = "http://www.w3.org/2000/svg";
    const make = (tag, attrs) => {
      const node = document.createElementNS(SVG, tag);
      for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
      return node;
    };
    container.replaceChildren();
    const width = Math.max(260, Math.round(container.clientWidth || 560));
    const height = 190;
    const pad = { top: 14, right: 16, bottom: 26, left: 66 };
    const innerW = width - pad.left - pad.right;
    const innerH = height - pad.top - pad.bottom;

    const prices = series.map((point) => point[1]);
    let low = Math.min(...prices);
    let high = Math.max(...prices);
    const spread = high - low || high * 0.1 || 1;
    low = Math.max(0, low - spread * 0.25);
    high += spread * 0.25;
    const t0 = series[0][0];
    const t1 = series[series.length - 1][0];
    const x = (time) => pad.left + (t1 === t0 ? innerW / 2 : ((time - t0) / (t1 - t0)) * innerW);
    const y = (price) => pad.top + (1 - (price - low) / (high - low)) * innerH;

    const svg = make("svg", { viewBox: `0 0 ${width} ${height}`, width, height, class: "chart__svg", role: "img", tabindex: 0 });
    svg.setAttribute("aria-label", `Gráfico do preço de ${shortDate.format(t0)} a ${shortDate.format(t1)}. Use as setas para ver cada dia.`);

    for (let i = 0; i <= 2; i += 1) {
      const value = low + ((high - low) * i) / 2;
      const gy = y(value);
      svg.append(make("line", { x1: pad.left, x2: width - pad.right, y1: gy, y2: gy, class: "chart__grid" }));
      const label = make("text", { x: pad.left - 8, y: gy + 4, class: "chart__axis", "text-anchor": "end" });
      label.textContent = brl.format(value);
      svg.append(label);
    }
    [[t0, "start"], [t1, "end"]].forEach(([time, anchor]) => {
      const label = make("text", { x: x(time), y: height - 6, class: "chart__axis", "text-anchor": anchor });
      label.textContent = shortDate.format(time);
      svg.append(label);
    });

    const path = series.map(([time, price], i) => `${i ? "L" : "M"}${x(time).toFixed(1)},${y(price).toFixed(1)}`).join(" ");
    const baseY = pad.top + innerH;
    svg.append(make("path", { d: `${path} L${x(t1).toFixed(1)},${baseY} L${x(t0).toFixed(1)},${baseY} Z`, class: "chart__area" }));
    svg.append(make("path", { d: path, class: "chart__line" }));
    const last = series[series.length - 1];
    svg.append(make("circle", { cx: x(last[0]), cy: y(last[1]), r: 4.5, class: "chart__dot" }));

    const guide = make("line", { y1: pad.top, y2: baseY, class: "chart__guide", visibility: "hidden" });
    const focus = make("circle", { r: 5, class: "chart__dot chart__dot--focus", visibility: "hidden" });
    svg.append(guide, focus);

    const tip = document.createElement("div");
    tip.className = "chart__tip";
    tip.hidden = true;
    const tipValue = document.createElement("strong");
    const tipDate = document.createElement("span");
    tip.append(tipValue, tipDate);
    container.append(svg, tip);

    let current = -1;
    const show = (index) => {
      current = Math.max(0, Math.min(series.length - 1, index));
      const [time, price] = series[current];
      const px = x(time);
      const py = y(price);
      guide.setAttribute("x1", px);
      guide.setAttribute("x2", px);
      guide.setAttribute("visibility", "visible");
      focus.setAttribute("cx", px);
      focus.setAttribute("cy", py);
      focus.setAttribute("visibility", "visible");
      tipValue.textContent = brl.format(price);
      tipDate.textContent = longDate.format(time);
      tip.hidden = false;
      const scale = container.clientWidth / width || 1;
      /* A etiqueta fica inteira dentro do gráfico, mesmo no primeiro e no último ponto. */
      const half = tip.offsetWidth / 2 + 4;
      const left = Math.min(Math.max(px * scale, half), container.clientWidth - half);
      tip.style.left = `${left}px`;
      tip.style.top = `${py * scale}px`;
    };
    const hide = () => {
      guide.setAttribute("visibility", "hidden");
      focus.setAttribute("visibility", "hidden");
      tip.hidden = true;
    };
    const nearest = (clientX) => {
      const box = svg.getBoundingClientRect();
      const px = ((clientX - box.left) / box.width) * width;
      let best = 0;
      series.forEach(([time], i) => {
        if (Math.abs(x(time) - px) < Math.abs(x(series[best][0]) - px)) best = i;
      });
      return best;
    };
    svg.addEventListener("pointermove", (event) => show(nearest(event.clientX)));
    svg.addEventListener("pointerdown", (event) => show(nearest(event.clientX)));
    svg.addEventListener("pointerleave", hide);
    svg.addEventListener("blur", hide);
    svg.addEventListener("focus", () => show(series.length - 1));
    svg.addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        show((current < 0 ? series.length - 1 : current) + (event.key === "ArrowLeft" ? -1 : 1));
      }
    });
  }

  function closeProduct() {
    if (el.pdp && el.pdp.open) el.pdp.close();
  }

  /* from > 0: "Ver mais produtos" só acrescenta os cartões novos, sem refazer os que já estão na tela. */
  function renderGrid({ from = 0 } = {}) {
    const visible = state.filtered.slice(0, state.shown);
    const fragment = document.createDocumentFragment();
    for (let index = from; index < visible.length; index++) fragment.append(buildCard(visible[index], index));
    if (from) el.grid.append(fragment);
    else el.grid.replaceChildren(fragment);
    el.grid.setAttribute("aria-busy", "false");

    const total = state.filtered.length;
    el.empty.hidden = total > 0 || state.products.length === 0;
    const [emptyTitle, emptyText] = el.empty.querySelectorAll("p");
    if (state.onlyFavorites && !state.products.some((p) => state.favorites.has(String(p.id)))) {
      emptyTitle.textContent = "Você ainda não salvou favoritos.";
      emptyText.textContent = "Toque no coração de um produto para guardar aqui.";
    } else if (state.query) {
      emptyTitle.textContent = `Nenhuma oferta para "${state.query}".`;
      emptyText.textContent = "Confira a grafia ou busque por uma palavra mais geral, como a marca ou o tipo de produto.";
    } else {
      emptyTitle.textContent = "Nenhuma oferta com esses filtros.";
      emptyText.textContent = "Tente outra categoria ou libere mais faixas de preço.";
    }
    el.more.hidden = state.shown >= total;
    el.filtersApply.textContent = total ? `Ver ${integer.format(total)} oferta${total === 1 ? "" : "s"}` : "Nenhuma oferta";
    if (state.products.length === 0) {
      el.info.textContent = "Ainda não há ofertas coletadas. A vitrine é preenchida na primeira execução do pipeline.";
    } else {
      el.info.textContent = `${integer.format(total)} oferta${total === 1 ? "" : "s"} encontrada${total === 1 ? "" : "s"}` +
        (total > visible.length ? `, mostrando ${integer.format(visible.length)}` : "");
    }
  }

  /* --------------------------------------------------------------- clipboard */
  async function copyText(text, message) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const area = document.createElement("textarea");
        area.value = text;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.opacity = "0";
        document.body.append(area);
        area.select();
        const ok = document.execCommand("copy");
        area.remove();
        if (!ok) throw new Error("execCommand falhou");
      }
      showToast(message);
    } catch (error) {
      window.prompt("Copie manualmente:", text);
    }
  }

  let toastTimer = 0;
  function showToast(message) {
    /* Uma tela aberta (produto, filtros) fica por cima da página: o aviso precisa ir para dentro dela. */
    (document.querySelector("dialog[open]") || document.body).append(el.toast);
    el.toast.textContent = message;
    el.toast.classList.add("is-visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.remove("is-visible"), 2200);
  }

  /* --------------------------------------------------------------- URL state */
  function readUrlState() {
    const params = new URLSearchParams(location.search);
    state.query = params.get("q") || "";
    state.pendingProduct = (params.get("produto") || "").slice(0, 40);
    state.favorites = loadFavorites();
    state.onlyFavorites = params.get("fav") === "1";
    el.onlyFav.checked = state.onlyFavorites;
    updateFavoriteCount();
    const category = params.get("cat") || "";
    state.category = [...el.category.options].some((o) => o.value === category) ? category : "";
    const validBands = new Set(state.bands.map((b) => b.id));
    state.activeBands = new Set((params.get("faixa") || "").split(",").filter((id) => validBands.has(id)));
    /* Nota e comissão aparecem por padrão; só some se a pessoa desligar. */
    state.promoter = readPreference("quartil:promoter") !== "0";
    el.promoter.checked = state.promoter;
    syncPromoterOptions();
    const sort = params.get("ordem") || "oportunidade";
    state.sort = sorters[sort] && (sort !== "comissao" || state.promoter) ? sort : "oportunidade";

    el.search.value = state.query;
    el.category.value = state.category;
    el.sort.value = state.sort;
  }

  function writeUrlState() {
    const params = new URLSearchParams();
    if (state.query) params.set("q", state.query);
    if (state.category) params.set("cat", state.category);
    if (state.activeBands.size) params.set("faixa", [...state.activeBands].join(","));
    if (state.sort !== "oportunidade") params.set("ordem", state.sort);
    if (state.openProduct) params.set("produto", state.openProduct);
    if (state.onlyFavorites) params.set("fav", "1");
    const query = [DEMO ? "demo" : "", params.toString()].filter(Boolean).join("&");
    history.replaceState(null, "", query ? `?${query}` : location.pathname);
  }

  /* ------------------------------------------------------------------ events */
  function bindEvents() {
    let debounce = 0;
    el.search.addEventListener("input", () => {
      clearTimeout(debounce);
      debounce = setTimeout(() => {
        state.query = el.search.value.trim();
        applyFilters();
      }, 160);
    });
    el.searchForm.addEventListener("submit", (event) => {
      event.preventDefault();
      clearTimeout(debounce);
      state.query = el.search.value.trim();
      applyFilters();
    });
    el.catnav.addEventListener("click", (event) => {
      const item = event.target.closest(".catnav__item");
      if (!item) return;
      state.category = item.dataset.category;
      el.category.value = state.category;
      applyFilters();
    });
    $("#footer-cats")?.addEventListener("click", (event) => {
      const link = event.target.closest("a[data-category]");
      if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return;
      event.preventDefault();
      state.category = link.dataset.category;
      el.category.value = state.category;
      applyFilters();
      window.scrollTo({ top: 0 });
    });
    el.category.addEventListener("change", () => {
      state.category = el.category.value;
      applyFilters();
    });
    el.sort.addEventListener("change", () => {
      state.sort = el.sort.value;
      applyFilters();
    });
    el.bands.addEventListener("click", (event) => {
      const chip = event.target.closest(".chip");
      if (!chip) return;
      const id = chip.dataset.band;
      if (state.activeBands.has(id)) state.activeBands.delete(id);
      else state.activeBands.add(id);
      applyFilters();
    });
    el.onlyFav.addEventListener("change", () => {
      state.onlyFavorites = el.onlyFav.checked;
      applyFilters();
    });
    el.reset.addEventListener("click", () => {
      state.onlyFavorites = false;
      el.onlyFav.checked = false;
      state.query = "";
      state.category = "";
      state.activeBands.clear();
      state.sort = "oportunidade";
      el.search.value = "";
      el.category.value = "";
      el.sort.value = "oportunidade";
      applyFilters();
    });
    el.promoter.addEventListener("change", () => {
      state.promoter = el.promoter.checked;
      writePreference("quartil:promoter", state.promoter ? "1" : "0");
      syncPromoterOptions();
      checkForUpdate();
      if (!state.promoter && state.sort === "comissao") {
        state.sort = "oportunidade";
        el.sort.value = state.sort;
      }
      applyFilters({ resetPaging: false });
    });
    setupFiltersSheet();
    if (el.pdp) {
      el.pdpClose.addEventListener("click", closeProduct);
      el.pdp.addEventListener("click", (event) => {
        if (event.target === el.pdp) closeProduct(); /* clique fora da janela */
      });
      el.pdp.addEventListener("close", () => {
        state.openProduct = null;
        writeUrlState();
      });
    }
    el.more.addEventListener("click", () => {
      const from = state.shown;
      state.shown += PAGE_SIZE;
      renderGrid({ from });
    });
    el.grid.addEventListener("click", handleGridClick);
  }

  /* localStorage pode estar bloqueado (aba anônima, política do navegador): nunca deixe isso quebrar a página. */
  function readPreference(key) {
    try { return window.localStorage.getItem(key); } catch { return null; }
  }
  function writePreference(key, value) {
    try { window.localStorage.setItem(key, value); } catch { /* sem persistência, segue funcionando */ }
  }

  /* No celular os filtros abrem numa gaveta: a mesma lateral do computador vai para dentro dela
     e volta ao lugar ao fechar (ou se a tela ficar larga). */
  function setupFiltersSheet() {
    const sheet = el.filtersSheet;
    const shop = el.filters.parentElement;
    const close = () => { if (sheet.open) sheet.close(); };
    el.filtersToggle.addEventListener("click", () => {
      $("#filters-slot").append(el.filters);
      sheet.showModal();
      el.filtersToggle.setAttribute("aria-expanded", "true");
    });
    sheet.addEventListener("close", () => {
      shop.prepend(el.filters);
      el.filtersToggle.setAttribute("aria-expanded", "false");
    });
    sheet.addEventListener("click", (event) => {
      if (event.target === sheet) close(); /* toque fora da gaveta */
    });
    $("#filters-close").addEventListener("click", close);
    el.filtersApply.addEventListener("click", close);
    window.matchMedia("(min-width: 861px)").addEventListener("change", close);
  }

  /* No celular os filtros ficam recolhidos; o botão mostra quantos estão ativos. */
  function updateFiltersToggle() {
    const active = state.activeBands.size + (state.onlyFavorites ? 1 : 0);
    el.filtersToggle.textContent = active ? `Filtros (${active})` : "Filtros";
  }

  function syncPromoterOptions() {
    for (const option of el.sort.querySelectorAll("[data-promoter]")) option.hidden = !state.promoter;
  }

  /* ------------------------------------------------------- aviso de versão */
  /* Só aparece no modo divulgador e só quando existe uma versão mais nova. */
  const REPO_PATTERN = /^[A-Za-z0-9-]+\/[A-Za-z0-9._-]+$/;
  const TAG_PATTERN = /^v?\d+(\.\d+){0,2}$/;

  function parseVersion(value) {
    return String(value || "").replace(/^v/i, "").split(".").map((n) => parseInt(n, 10) || 0);
  }

  function isNewer(candidate, current) {
    const a = parseVersion(candidate);
    const b = parseVersion(current);
    for (let i = 0; i < 3; i += 1) {
      if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) > (b[i] || 0);
    }
    return false;
  }

  /* Repositório deste site, deduzido do endereço do GitHub Pages (dono.github.io/repo). */
  function siteRepository() {
    const host = location.hostname.toLowerCase();
    if (!host.endsWith(".github.io")) return "";
    const owner = host.slice(0, -".github.io".length);
    const first = location.pathname.split("/").filter(Boolean)[0];
    const repo = first && !first.includes(".") ? `${owner}/${first}` : `${owner}/${host}`;
    return REPO_PATTERN.test(repo) ? repo : "";
  }

  /* No site da própria cópia, o aviso de chave leva direto às páginas certas do repositório. */
  function linkRepoPages() {
    const repo = siteRepository();
    if (!repo) return;
    for (const hint of document.querySelectorAll(".setup__repo-link[data-repo-path]")) {
      hint.querySelector("a").href = `https://github.com/${repo}/${hint.dataset.repoPath}`;
      hint.hidden = false;
    }
  }

  /* Situação da última busca (gravada pelo workflow em data/status.json): diz o que falta. */
  const RUN_STATUS = {
    nunca: ["A busca ainda não rodou neste repositório.", "Faça os passos 2 e 3."],
    sem_chave: ["A busca não encontrou as chaves.", "Confira os nomes dos Secrets (passo 2)."],
    chave_invalida: ["A Shopee recusou a chave.", "Copie o AppID e o Secret de novo, sem espaços, e atualize os Secrets."],
    sem_acesso: ["Sua conta ainda não tem acesso à Open API.", "Aguarde a aprovação: a busca tenta de novo sozinha."],
    limite: ["A Shopee limitou as consultas por um tempo.", "A próxima busca tenta de novo sozinha."],
    sem_produtos: ["A busca não trouxe produtos.", "Se continuar, veja o registro na aba Actions."],
    erro: ["A última busca falhou.", "Veja o registro na aba Actions."],
  };

  async function showRunStatus() {
    if (DEMO) return;
    let status = null;
    try {
      const response = await fetch(`data/status.json?t=${Date.now()}`, { cache: "no-store" });
      if (response.ok) status = await response.json();
    } catch { /* sem registro: trata como "nunca rodou" */ }
    const repo = siteRepository();
    /* Um fork novo herda o status.json do original: só vale o registro deste repositório. */
    const own = status && typeof status.estado === "string" &&
      (!repo || String(status.repo || "").toLowerCase() === repo.toLowerCase());
    const key = own ? status.estado : repo ? "nunca" : "";
    const message = RUN_STATUS[key];
    const box = $("#setup-status");
    if (!message) { box.hidden = true; return; }
    const since = own && status.desde ? new Date(status.desde) : null;
    $("#setup-status-title").textContent = message[0];
    $("#setup-status-text").textContent = message[1];
    const time = $("#setup-status-time");
    const valid = since && !Number.isNaN(since.getTime());
    time.textContent = valid ? dateTime.format(since) : "";
    if (valid) time.dateTime = since.toISOString(); else time.removeAttribute("datetime");
    box.hidden = false;
  }

  async function latestRelease() {
    try {
      const cached = JSON.parse(readPreference("quartil:latest") || "null");
      if (cached && TAG_PATTERN.test(cached.tag) && Date.now() - cached.at < UPDATE_CHECK_HOURS * 3600e3) return cached.tag;
    } catch { /* cache inválido: consulta de novo */ }
    /* Lista as versões (inclui pré-lançamentos) e fica com a de número mais alto. */
    const response = await fetch(`https://api.github.com/repos/${UPSTREAM_REPO}/releases?per_page=10`, {
      headers: { Accept: "application/vnd.github+json" },
    });
    if (!response.ok) return "";
    const releases = await response.json();
    const tag = (Array.isArray(releases) ? releases : [])
      .filter((release) => release && !release.draft && TAG_PATTERN.test(String(release.tag_name || "")))
      .map((release) => String(release.tag_name))
      .reduce((best, candidate) => (!best || isNewer(candidate, best) ? candidate : best), "");
    if (!tag) return "";
    writePreference("quartil:latest", JSON.stringify({ tag, at: Date.now() }));
    return tag;
  }

  async function checkForUpdate() {
    if (!el.update) return;
    if (!state.promoter) {
      el.update.hidden = true;
      return;
    }
    if (state.update === null) {
      state.update = false;
      try {
        const response = await fetch(`${VERSION_URL}?t=${Date.now()}`, { cache: "no-store" });
        const current = response.ok ? String((await response.json()).versao || "") : "";
        const latest = current ? await latestRelease() : "";
        if (latest && isNewer(latest, current)) state.update = { current, latest };
      } catch {
        state.update = false; /* sem internet ou API indisponível: simplesmente não mostra o aviso */
      }
    }
    if (!state.update) return;

    const { current, latest } = state.update;
    const repo = siteRepository();
    const isCopy = repo && repo.toLowerCase() !== UPSTREAM_REPO.toLowerCase();
    el.updateText.textContent = `Você está na v${current.replace(/^v/i, "")} e a ${latest.startsWith("v") ? latest : `v${latest}`} já saiu.` +
      (isCopy ? " Clique em Atualizar e depois em \"Run workflow\"." : "");
    el.updateNotes.href = `https://github.com/${UPSTREAM_REPO}/releases/tag/${encodeURIComponent(latest)}`;
    el.updateLink.href = isCopy
      ? `https://github.com/${repo}/actions/workflows/atualizar_quartil.yml`
      : `https://github.com/${UPSTREAM_REPO}/releases`;
    el.update.hidden = !state.promoter;
  }

  /* ------------------------------------------------- favoritos e compartilhar */
  const FAVORITES_KEY = DEMO ? "quartil:favoritos-demo" : "quartil:favoritos";
  const MAX_FAVORITES = 500;

  function loadFavorites() {
    try {
      const list = JSON.parse(readPreference(FAVORITES_KEY) || "[]");
      return new Set((Array.isArray(list) ? list : []).map(String).filter((id) => /^\d{1,20}$/.test(id)).slice(-MAX_FAVORITES));
    } catch {
      return new Set();
    }
  }

  function setFavoriteButton(button, active) {
    button.setAttribute("aria-pressed", String(active));
    const label = active ? "Remover dos favoritos" : "Salvar nos favoritos";
    button.setAttribute("aria-label", label);
    button.title = label;
    const text = button.querySelector("span");
    if (text) text.textContent = active ? "Salvo" : "Salvar";
  }

  function updateFavoriteCount() {
    const n = state.products.filter((p) => state.favorites.has(String(p.id))).length;
    el.favCount.textContent = n ? `(${integer.format(n)})` : "";
  }

  function toggleFavorite(product) {
    const id = String(product.id);
    const active = !state.favorites.has(id);
    if (active) state.favorites.add(id);
    else state.favorites.delete(id);
    writePreference(FAVORITES_KEY, JSON.stringify([...state.favorites].slice(-MAX_FAVORITES)));
    for (const button of document.querySelectorAll(`.fav[data-id="${id}"], #pdp-fav[data-id="${id}"]`)) {
      setFavoriteButton(button, active);
    }
    updateFavoriteCount();
    showToast(active ? "Salvo nos favoritos." : "Removido dos favoritos.");
    if (state.onlyFavorites && !active) applyFilters({ resetPaging: false });
  }

  async function shareProduct(product) {
    try {
      await navigator.share({ title: product.titulo, text: shareText(product) });
    } catch (error) {
      if (error && error.name === "AbortError") return; /* a pessoa fechou a janela de compartilhar */
      copyText(shareText(product), "Texto copiado! É só colar no grupo.");
    }
  }

  /* Alerta de preço: copia a linha pronta e abre o alertas.txt do repositório para colar. */
  function createAlert(product) {
    const title = String(product.titulo || "").replace(/[#\r\n]+/g, " ").slice(0, 60).trim();
    const line = `${product.id}    # ${title}`;
    const repo = siteRepository();
    copyText(line, repo ? "Linha copiada! Cole no alertas.txt e clique em Commit changes." : "Linha copiada! Cole no arquivo alertas.txt do seu repositório.");
    if (repo) {
      window.open(`https://github.com/${repo}/edit/main/alertas.txt`, "_blank", "noopener");
    }
  }

  /* ------------------------------------------------------ app instalável */
  /* Chrome/Edge (computador e Android): o botão aparece só quando dá para instalar. */
  function setupInstall() {
    const button = document.getElementById("install");
    if (!button) return;
    let deferred = null;
    window.addEventListener("beforeinstallprompt", (event) => {
      event.preventDefault();
      deferred = event;
      button.hidden = false;
    });
    button.addEventListener("click", async () => {
      if (!deferred) return;
      deferred.prompt();
      const choice = await deferred.userChoice.catch(() => null);
      deferred = null;
      button.hidden = true;
      if (choice && choice.outcome === "accepted") showToast("Quartil instalado! Procure o ícone na área de trabalho ou no menu.");
    });
    window.addEventListener("appinstalled", () => {
      button.hidden = true;
    });
    if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) {
      navigator.serviceWorker.register("sw.js").catch(() => { /* sem service worker o site funciona igual */ });
    }
  }

  /* ------------------------------------------------------- demonstração */
  /* Zoom da foto na tela do produto: com o mouse em cima, a foto amplia e segue o ponteiro,
     como nas lojas online. Só com mouse ou caneta; no toque, nada muda. */
  function setupPdpZoom() {
    const media = $("#pdp-media");
    const img = $("#pdp-img");
    if (!media || !img || !window.matchMedia("(any-hover: hover)").matches) return;
    const move = (event) => {
      if (event.pointerType === "touch") return;
      const rect = media.getBoundingClientRect();
      const x = Math.min(100, Math.max(0, ((event.clientX - rect.left) / rect.width) * 100));
      const y = Math.min(100, Math.max(0, ((event.clientY - rect.top) / rect.height) * 100));
      img.style.transformOrigin = `${x}% ${y}%`;
      media.classList.add("is-zoom");
    };
    const leave = () => media.classList.remove("is-zoom");
    media.addEventListener("pointerenter", move);
    media.addEventListener("pointermove", move);
    media.addEventListener("pointerleave", leave);
    $("#pdp").addEventListener("close", leave);
  }

  function setupDemo() {
    if (!DEMO) return;
    document.body.classList.add("is-demo");
    document.title = `Demonstração · ${document.title}`;
    const robots = document.createElement("meta");
    robots.name = "robots";
    robots.content = "noindex";
    document.head.append(robots);
    const banner = document.getElementById("demo-banner");
    if (banner) banner.hidden = false;
    const exit = document.getElementById("demo-exit");
    if (exit) exit.href = location.pathname;
    /* Nenhum botão de link funciona na demonstração: comprar, copiar, compartilhar e alerta só avisam. */
    const LINK_BUTTONS = ".card__open, .card__copy-link, .card__copy-text, .card__share, " +
      "#pdp-open, #pdp-media, #pdp-copy-link, #pdp-copy-text, #pdp-share, #pdp-alert";
    document.addEventListener("click", (event) => {
      const target = event.target instanceof Element ? event.target.closest(LINK_BUTTONS) : null;
      if (!target) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      showToast(DEMO_LINK_MESSAGE);
    }, true);
  }

  setupDemo();
  setupInstall();
  setupPdpZoom();
  load();
})();
