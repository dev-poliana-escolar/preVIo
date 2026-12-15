const modal = document.querySelector('#revisao');
const abrir = document.querySelector('#abrir-revisao');
const situacao = modal.querySelector('#situacao');
const conteudo = modal.querySelector('#conteudo-revisao');
const mensagem = modal.querySelector('#mensagem');
const observacao = modal.querySelector('#observacao');
const decisao = modal.querySelector('#decisao');
const recarregar = modal.querySelector('#recarregar');
const regenerar = modal.querySelector('#regenerar');
let rascunhoId;

function exibir(estado) {
    rascunhoId = estado.rascunho_id;
    const pendente = estado.status_avaliacao === 'rascunho';
    const aprovado = estado.status_avaliacao === 'aprovado';
    situacao.textContent = pendente ? 'Aguardando revisão' :
        aprovado ? 'Mensagem aprovada. Nenhum envio realizado.' : 'Mensagem rejeitada.';
    modal.querySelector('#origem').textContent = estado.aviso_mensagem || '';
    mensagem.value = estado.mensagem_final ?? estado.mensagem_rascunho ?? '';
    observacao.value = estado.observacao_revisor || '';
    mensagem.readOnly = observacao.readOnly = !pendente;
    decisao.hidden = !pendente;
    regenerar.hidden = estado.status_avaliacao !== 'rejeitado';
    conteudo.hidden = false;
    abrir.textContent = pendente ? 'Revisar mensagem' : 'Ver mensagem';
}

async function solicitar(acao) {
    const opcoes = { method: 'POST' };
    const url = new URL(modal.dataset.gerar, document.baseURI);
    if (acao === 'regenerar') {
        url.searchParams.set('regenerar', rascunhoId);
    } else if (acao) {
        if (acao === 'aprovar' && !mensagem.value.trim()) {
            situacao.textContent = 'Preencha a mensagem antes de aprovar.';
            mensagem.focus();
            return;
        }
        opcoes.headers = { 'Content-Type': 'application/json' };
        opcoes.body = JSON.stringify({
            acao,
            rascunho_id: rascunhoId,
            texto_final: acao === 'aprovar' ? mensagem.value : null,
            observacao: observacao.value
        });
    }
    regenerar.hidden = recarregar.hidden = decisao.hidden = true;
    mensagem.readOnly = observacao.readOnly = true;
    situacao.textContent = acao === 'regenerar' ? 'Gerando nova mensagem…' :
        acao ? 'Registrando avaliação…' : 'Preparando mensagem…';
    try {
        const resposta = await fetch(opcoes.body ? modal.dataset.avaliar : url, opcoes);
        const dados = await resposta.json();
        if (!resposta.ok) {
            situacao.textContent = dados.erro || 'Não foi possível concluir a solicitação.';
            recarregar.hidden = false;
            return;
        }
        const repetida = acao === 'regenerar' && mensagem.value === dados.mensagem_rascunho;
        exibir(dados);
        if (repetida) situacao.textContent = 'O gerador retornou o mesmo texto. Revise ou edite antes de aprovar.';
    } catch {
        situacao.textContent = 'Não foi possível confirmar o resultado. Recarregue a mensagem para consultar o estado atual.';
        recarregar.hidden = false;
    }
}

abrir.addEventListener('click', () => {
    modal.showModal();
    // Preserva as edições locais ao fechar e reabrir na mesma página.
    if (!situacao.textContent) solicitar();
});
recarregar.addEventListener('click', () => solicitar());
regenerar.addEventListener('click', () => solicitar('regenerar'));
modal.querySelector('#aprovar').addEventListener('click', () => solicitar('aprovar'));
modal.querySelector('#rejeitar').addEventListener('click', () => solicitar('rejeitar'));
