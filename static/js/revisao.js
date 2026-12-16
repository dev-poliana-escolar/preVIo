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
const andamento = modal.querySelector('#andamento');
const copiar = modal.querySelector('#copiar');

function carregando(ativo) {
    andamento.hidden = !ativo;
    abrir.classList.toggle('gerando', ativo);
    situacao.classList.toggle('gerando', ativo);
    if (ativo) {
        conteudo.hidden = true;
        abrir.textContent = situacao.textContent = 'Gerando mensagem…';
    }
}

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
    abrir.textContent = 'Ver mensagem';
    if (estado.erro_geracao) situacao.textContent = estado.erro_geracao;
}

async function requisitar(url, opcoes) {
    const resposta = await fetch(url, opcoes);
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.erro || 'Não foi possível concluir a solicitação.');
    return dados.revisao_mensagem ?? dados;
}

async function solicitar(acao) {
    const opcoes = { method: 'POST', keepalive: true };
    const url = new URL(modal.dataset.gerar, document.baseURI);
    if (acao === 'regenerar') {
        url.searchParams.set('regenerar', rascunhoId);
    } else if (acao === 'aprovar' || acao === 'rejeitar') {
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
    situacao.textContent = opcoes.body ? 'Registrando avaliação…' : 'Consultando mensagem…';
    if (acao === 'gerar' || acao === 'regenerar' || acao === 'acompanhar') carregando(true);
    const consultar = () => requisitar(modal.dataset.consultar, { cache: 'no-store' });
    try {
        let dados = acao === 'consultar' || acao === 'acompanhar' ? await consultar() :
            await requisitar(opcoes.body ? modal.dataset.avaliar : url, opcoes);
        if (dados.status_avaliacao === 'gerando') carregando(true);
        while (dados.status_avaliacao === 'gerando') {
            await new Promise(resolve => setTimeout(resolve, 2000));
            dados = await consultar();
        }
        carregando(false);
        if (dados.status_avaliacao === 'pendente') {
            situacao.textContent = dados.erro_geracao || 'Não há mensagem disponível.';
            conteudo.hidden = true;
            abrir.textContent = 'Gerar mensagem';
            recarregar.dataset.acao = 'gerar';
            recarregar.textContent = 'Gerar mensagem';
            recarregar.hidden = false;
            return;
        }
        const repetida = acao === 'regenerar' && mensagem.value === dados.mensagem_rascunho;
        exibir(dados);
        if (repetida) situacao.textContent = 'O gerador retornou o mesmo texto. Revise ou edite antes de aprovar.';
    } catch (erro) {
        carregando(false);
        abrir.textContent = 'Consultar mensagem';
        situacao.textContent = erro.constructor === Error ? erro.message :
            'Não foi possível confirmar o resultado. Recarregue a mensagem para consultar o estado atual.';
        recarregar.dataset.acao = 'consultar';
        recarregar.textContent = 'Recarregar mensagem';
        recarregar.hidden = false;
    }
}

abrir.addEventListener('click', () => {
    modal.showModal();
    // Preserva as edições locais ao fechar e reabrir na mesma página.
    if (!situacao.textContent) solicitar(modal.dataset.estado === 'pendente' ? 'gerar' : 'consultar');
});
if (modal.dataset.estado === 'gerando') solicitar('acompanhar');
recarregar.addEventListener('click', () => solicitar(recarregar.dataset.acao));
copiar.addEventListener('click', async () => {
    try {
        await navigator.clipboard.writeText(mensagem.value);
        copiar.textContent = 'Copiado';
    } catch {
        mensagem.select();
        copiar.textContent = 'Use Ctrl+C para copiar';
    }
    setTimeout(() => { copiar.textContent = 'Copiar'; }, 1800);
});
regenerar.addEventListener('click', () => solicitar('regenerar'));
modal.querySelector('#aprovar').addEventListener('click', () => solicitar('aprovar'));
modal.querySelector('#rejeitar').addEventListener('click', () => solicitar('rejeitar'));
