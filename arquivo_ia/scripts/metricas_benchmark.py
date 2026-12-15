import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def _gravar(caminho: Path, dados: dict | list[dict]) -> None:
    # A troca atômica preserva o último checkpoint completo se a execução parar.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=caminho.parent, delete=False) as arquivo:
        temporario = Path(arquivo.name)
        try:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2, allow_nan=False)
            arquivo.write("\n")
            arquivo.flush()
            temporario.replace(caminho)
        finally:
            temporario.unlink(missing_ok=True)


def _metricas(linhas: list[dict], alertas: list[bool]) -> dict:
    reais = [linha["alvo_cancelamento_total"] or linha["alvo_cancelamento_parcial"] for linha in linhas]
    tp = sum(real and alerta for real, alerta in zip(reais, alertas, strict=True))
    fp = sum(not real and alerta for real, alerta in zip(reais, alertas, strict=True))
    fn = sum(reais) - tp
    tn = len(reais) - sum(reais) - fp
    capturado = sum(linha["alvo_valor_mensal_impactado"] or 0
                    for linha, real, alerta in zip(linhas, reais, alertas, strict=True) if real and alerta)
    return {
        "vp": tp, "fp": fp, "fn": fn, "vn": tn,
        "recall": tp / (tp + fn) if tp + fn else None,
        "precisao": tp / (tp + fp) if tp + fp else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        "taxa_falsos_positivos": fp / (fp + tn) if fp + tn else None,
        "impacto_mensal_capturado_brl": round(capturado, 2),
    }
