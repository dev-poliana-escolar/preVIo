import math
from pathlib import Path
from flask import Flask, render_template, request
from conectores.fontes import FonteArquivos
from motor.preve_risco import classificar_risco

app = Flask(__name__)

PASTA_DADOS = Path(__file__).parent / "dados"
_CACHE_CLIENTES = None
POR_PAGINA = 5


def obter_dados_dashboard(forcar_atualizacao=False):
    global _CACHE_CLIENTES
    if _CACHE_CLIENTES is None or forcar_atualizacao:
        fonte = FonteArquivos(PASTA_DADOS, usar_cache=True)
        _CACHE_CLIENTES = classificar_risco(fonte)
    return _CACHE_CLIENTES


@app.route("/")
def index():
    todos_clientes = obter_dados_dashboard()

    pagina = request.args.get("pagina", 1, type=int)
    if pagina < 1:
        pagina = 1

    total_clientes = len(todos_clientes)
    total_paginas = max(1, math.ceil(total_clientes / POR_PAGINA))

    if pagina > total_paginas:
        pagina = total_paginas

    inicio = (pagina - 1) * POR_PAGINA
    fim = inicio + POR_PAGINA
    clientes_paginados = todos_clientes[inicio:fim]

    return render_template(
        "dashboard.html",
        clientes=clientes_paginados,
        pagina=pagina,
        total_paginas=total_paginas,
        total_clientes=total_clientes,
    )


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)