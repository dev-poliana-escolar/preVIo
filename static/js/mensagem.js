// Gera a mensagem SÓ quando o usuário clica. Nada é enviado: o texto
// aparece numa caixa editável para revisão humana.
const btn = document.getElementById("btn-msg");
if (btn) {
  const area = document.getElementById("msg-area"), txt = document.getElementById("msg-txt"),
        info = document.getElementById("msg-info"), copiar = document.getElementById("btn-copiar");
  btn.addEventListener("click", async () => {
    btn.disabled = true; btn.textContent = "Isso pode levar alguns segundos...";
    try {
      const r = await fetch(btn.dataset.url, { method: "POST" });
      const j = await r.json();
      txt.value = j.mensagem; info.textContent = j.aviso; area.hidden = false;
    } catch (e) { info.textContent = "Falha ao gerar a mensagem."; area.hidden = false; }
    btn.disabled = false; btn.textContent = "Gerar nova mensagem";
  });
  copiar.addEventListener("click", async () => {
    await navigator.clipboard.writeText(txt.value); copiar.textContent = "Copiado";
    setTimeout(() => copiar.textContent = "Copiar", 1800);
  });
}