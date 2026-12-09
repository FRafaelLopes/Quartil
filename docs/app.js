(() => {
  "use strict";

  const DATA_URL = "data/produtos.json";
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
  };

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
      const url = new URL(String(value || ""));
      if (url.protocol !== "https:") return "";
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
      el.info.textContent = `Erro ao ler ${DATA_URL}: ${error.message}`;
    }
  }

  function init(data) {
    state.bands = Array.isArray(data.faixas) && data.faixas.length ? data.faixas : DEFAULT_BANDS;
    state.categories = Array.isArray(data.categorias) ? data.categorias : [];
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

    renderSummary(data);
    renderCategoryOptions();
    renderCategoryNav();
    renderBandChips();
    readUrlState();
    bindEvents();
    applyFilters();
    checkForUpdate();
  }

  /* --------------------------------------------------------------- summary */
  function renderSummary(data) {
    const generated = data.gerado_em ? new Date(data.gerado_em) : null;
    el.updated.textContent = generated && !Number.isNaN(generated.getTime())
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
    const base = state.products.filter((p) => matchesQuery(p) && matchesCategory(p));
    for (const chip of el.bands.querySelectorAll(".chip")) {
      const n = base.filter((p) => p.faixa_id === chip.dataset.band).length;
      chip.querySelector(".chip__count").textContent = integer.format(n);
      chip.setAttribute("aria-pressed", String(state.activeBands.has(chip.dataset.band)));
    }
  }

  /* ---------------------------------------------------------------- filters */
  const matchesQuery = (p) => {
    if (!state.query) return true;
    return normalize(state.query).split(/\s+/).every((term) => p._search.includes(term));
  };
  const matchesCategory = (p) => !state.category || p.categoria === state.category;
  const matchesBand = (p) => state.activeBands.size === 0 || state.activeBands.has(p.faixa_id);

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
    const sorter = sorters[state.sort] || sorters.oportunidade;
    state.filtered = state.products.filter((p) => matchesQuery(p) && matchesCategory(p) && matchesBand(p)).sort(sorter);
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
  function buildCard(product) {
    const node = el.template.content.firstElementChild.cloneNode(true);
    const band = bandById(product.faixa_id);
    const url = safeUrl(product.affiliate_url) || safeUrl(product.url_limpa) || "https://shopee.com.br/";

    if (product.desatualizado) node.classList.add("card--stale");

    const media = node.querySelector(".card__media");
    media.href = url;
    const img = media.querySelector("img");
    const imageUrl = safeUrl(product.imagem_url, { shopeeOnly: false });
    if (imageUrl) {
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

    const badge = node.querySelector(".badge");
    if (band) {
      badge.classList.add(`band--${band.id}`);
      badge.textContent = band.label;
    } else {
      badge.remove();
    }
    const title = node.querySelector(".card__title");
    title.textContent = product.titulo;
    title.title = product.titulo;

    node.querySelector(".card__price").textContent = brl.format(product.preco_atual);
    const original = node.querySelector(".card__original");
    if (product.preco_variavel) {
      const from = document.createElement("span");
      from.className = "card__from";
      from.textContent = "a partir de";
      node.querySelector(".card__prices").prepend(from);
      original.remove();
    } else if (product.preco_original && product.preco_original > product.preco_atual) {
      original.textContent = brl.format(product.preco_original);
    } else {
      original.remove();
    }

    const social = node.querySelector(".card__social");
    if (product.avaliacao) {
      const stars = document.createElement("span");
      stars.className = "card__stars";
      stars.textContent = `★ ${Number(product.avaliacao).toFixed(1).replace(".", ",")}`;
      social.append(stars);
    }
    if (product.vendas_texto) {
      const sold = document.createElement("span");
      sold.textContent = product.vendas_texto;
      social.append(sold);
    }
    if (!social.childElementCount) social.remove();

    const shop = node.querySelector(".card__shop");
    const shopText = [product.loja, product.categoria_nome].filter(Boolean).join(" · ");
    if (shopText) {
      shop.textContent = shopText;
      shop.title = shopText;
    } else {
      shop.remove();
    }

    const highlight = node.querySelector(".card__highlight");
    if (product.menor_preco_historico) {
      highlight.textContent = `Menor preço em ${product.dias_monitorado} dias`;
      highlight.hidden = false;
    } else if (product.variacao_historica_pct != null && product.variacao_historica_pct <= -10) {
      highlight.textContent = `${Math.abs(Math.round(product.variacao_historica_pct))}% abaixo do habitual`;
      highlight.hidden = false;
    }

    const promoter = node.querySelector(".card__promoter");
    if (state.promoter) {
      const parts = [`Nota ${product.score_oportunidade.toFixed(0)}/100`];
      if (product.comissao_estimada != null) parts.push(`comissão ~${brl.format(product.comissao_estimada)}`);
      else parts.push("comissão: sem dado");
      if (product.link_tipo === "sem_comissao") parts.push("link SEM comissão: configure a tag/API");
      else if (product.link_tipo === "rastreio") parts.push("link de rastreio (melhor esforço)");
      promoter.textContent = parts.join(" · ");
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
    node.querySelector(".card__copy-link").addEventListener("click", () => copyText(url, "Link copiado!"));
    node.querySelector(".card__copy-text").addEventListener("click", () =>
      copyText(product.copy_divulgacao || `${product.titulo}\n${brl.format(product.preco_atual)}\n${url}`, "Texto copiado! É só colar no grupo."));
    return node;
  }

  function renderGrid() {
    const visible = state.filtered.slice(0, state.shown);
    const fragment = document.createDocumentFragment();
    for (const product of visible) fragment.append(buildCard(product));
    el.grid.replaceChildren(fragment);

    const total = state.filtered.length;
    el.empty.hidden = total > 0 || state.products.length === 0;
    el.more.hidden = state.shown >= total;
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
    el.toast.textContent = message;
    el.toast.classList.add("is-visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.remove("is-visible"), 2200);
  }

  /* --------------------------------------------------------------- URL state */
  function readUrlState() {
    const params = new URLSearchParams(location.search);
    state.query = params.get("q") || "";
    const category = params.get("cat") || "";
    state.category = [...el.category.options].some((o) => o.value === category) ? category : "";
    const validBands = new Set(state.bands.map((b) => b.id));
    state.activeBands = new Set((params.get("faixa") || "").split(",").filter((id) => validBands.has(id)));
    state.promoter = readPreference("quartil:promoter") === "1";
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
    const query = params.toString();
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
    el.reset.addEventListener("click", () => {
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
    el.filtersToggle.addEventListener("click", () => {
      const open = el.filters.classList.toggle("is-open");
      el.filtersToggle.setAttribute("aria-expanded", String(open));
    });
    el.more.addEventListener("click", () => {
      state.shown += PAGE_SIZE;
      applyFilters({ resetPaging: false });
    });
  }

  /* localStorage pode estar bloqueado (aba anônima, política do navegador): nunca deixe isso quebrar a página. */
  function readPreference(key) {
    try { return window.localStorage.getItem(key); } catch { return null; }
  }
  function writePreference(key, value) {
    try { window.localStorage.setItem(key, value); } catch { /* sem persistência, segue funcionando */ }
  }

  /* No celular os filtros ficam recolhidos; o botão mostra quantos estão ativos. */
  function updateFiltersToggle() {
    const active = state.activeBands.size;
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

  load();
})();
