/* Quartil: brilho discreto que acompanha o mouse dentro dos botões.
   Só ajusta a posição do brilho (variáveis --mx e --my); a aparência fica no style.css.
   Em telas só de toque não faz nada. */
(() => {
  if (!window.matchMedia || !window.matchMedia("(any-hover: hover)").matches) return;
  const SELECTOR = ".btn, .install, .searchbar__button, .pdp__close, .fav";

  document.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse" || !(event.target instanceof Element)) return;
    const button = event.target.closest(SELECTOR);
    if (!button) return;
    const rect = button.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    // O botão pode estar ampliado pelo hover: converte para as medidas sem ampliação.
    const x = (event.clientX - rect.left) * (button.offsetWidth / rect.width);
    const y = (event.clientY - rect.top) * (button.offsetHeight / rect.height);
    button.style.setProperty("--mx", `${x.toFixed(1)}px`);
    button.style.setProperty("--my", `${y.toFixed(1)}px`);
  }, { passive: true });
})();
