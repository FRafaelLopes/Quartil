/* Quartil: brilho discreto que acompanha o mouse dentro dos botões (e acende a borda).
   Só ajusta a posição do brilho (variáveis --mx e --my); a aparência fica no style.css.
   Atualiza no máximo uma vez por quadro de tela. Em telas só de toque não faz nada. */
(() => {
  if (!window.matchMedia || !window.matchMedia("(any-hover: hover)").matches) return;
  const SELECTOR = ".btn, .install, .searchbar__button, .pdp__close, .fav";
  let pending = null;
  let frame = 0;

  function place() {
    frame = 0;
    const { element, x, y } = pending;
    const rect = element.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    // O botão pode estar ampliado pelo hover: converte para as medidas sem ampliação.
    element.style.setProperty("--mx", `${((x - rect.left) * (element.offsetWidth / rect.width)).toFixed(1)}px`);
    element.style.setProperty("--my", `${((y - rect.top) * (element.offsetHeight / rect.height)).toFixed(1)}px`);
  }

  document.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse" || !(event.target instanceof Element)) return;
    const element = event.target.closest(SELECTOR);
    if (!element) return;
    pending = { element, x: event.clientX, y: event.clientY };
    if (!frame) frame = requestAnimationFrame(place);
  }, { passive: true });
})();
