/* Quartil: brilho discreto que acompanha o mouse dentro dos botões e dos cartões de produto.
   Só ajusta a posição do brilho (variáveis --mx e --my); a aparência fica no style.css.
   Em telas só de toque não faz nada. */
(() => {
  if (!window.matchMedia || !window.matchMedia("(any-hover: hover)").matches) return;
  const SELECTOR = ".btn, .install, .searchbar__button, .pdp__close, .fav";
  const CARD = ".card";

  function place(element, event) {
    const rect = element.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    // O elemento pode estar ampliado pelo hover: converte para as medidas sem ampliação.
    const x = (event.clientX - rect.left) * (element.offsetWidth / rect.width);
    const y = (event.clientY - rect.top) * (element.offsetHeight / rect.height);
    element.style.setProperty("--mx", `${x.toFixed(1)}px`);
    element.style.setProperty("--my", `${y.toFixed(1)}px`);
  }

  document.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse" || !(event.target instanceof Element)) return;
    const button = event.target.closest(SELECTOR);
    if (button) place(button, event);
    const card = event.target.closest(CARD);
    if (card) place(card, event);
  }, { passive: true });
})();
