// Ao voltar pelo histórico, atualiza também as linhas restauradas pelo navegador.
window.addEventListener('pageshow', event => {
    if (event.persisted) location.reload();
});

async function acompanhar(linha) {
    try {
        const resposta = await fetch(linha.dataset.consultar, { cache: 'no-store' });
        if (!resposta.ok) throw new Error();
        const { revisao_mensagem: estado } = await resposta.json();
        if (estado.status_avaliacao !== 'gerando') {
            linha.classList.remove('gerando');
            linha.textContent = estado.erro_geracao ? 'Falha na geração' :
                estado.status_avaliacao === 'rascunho' ? 'Mensagem pronta para revisão' : '';
            return;
        }
        setTimeout(() => acompanhar(linha), 3000);
    } catch {
        linha.classList.remove('gerando');
        linha.textContent = 'Consulte a mensagem nos detalhes';
    }
}

document.querySelectorAll('small[data-consultar]').forEach(acompanhar);
