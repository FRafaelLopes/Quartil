/* Quartil · origem das ofertas nas páginas de categoria (HTML estático).
   Um fork novo herda estas páginas do repositório original, com os links de afiliado de lá.
   Se o site não for do repositório que gerou as páginas, troca as ofertas por um recado.
   A vitrine principal faz a mesma verificação em app.js (isForeignData). */
(function () {
  "use strict";
  const REPO_PATTERN = /^[A-Za-z0-9-]+\/[A-Za-z0-9._-]+$/;

  /* Mesmo cálculo de siteRepository() em app.js: dono.github.io/repositorio -> dono/repositorio. */
  function siteRepository() {
    const host = location.hostname.toLowerCase();
    if (!host.endsWith(".github.io")) return "";
    const owner = host.slice(0, -".github.io".length);
    const first = location.pathname.split("/").filter(Boolean)[0];
    const repo = first && !first.includes(".") ? `${owner}/${first}` : `${owner}/${host}`;
    return REPO_PATTERN.test(repo) ? repo : "";
  }

  const dataRepo = document.body.dataset.repo || "";
  const repo = siteRepository();
  if (!repo || !dataRepo || dataRepo.toLowerCase() === repo.toLowerCase()) return;

  const main = document.querySelector("main");
  const home = document.querySelector(".brand");
  const title = document.createElement("h1");
  title.className = "page-title";
  title.textContent = "Esta vitrine ainda não tem ofertas";
  const text = document.createElement("p");
  text.className = "page-lead";
  text.append("As ofertas aparecem aqui depois da primeira busca deste repositório. ");
  const link = document.createElement("a");
  link.href = home ? home.getAttribute("href") : "/";
  link.textContent = "Ver na vitrine como configurar →";
  text.append(link);
  main.replaceChildren(title, text);
  const updated = document.querySelector(".topbar__updated");
  if (updated) updated.remove();
  document.querySelectorAll('script[type="application/ld+json"]').forEach((node) => node.remove());
})();
