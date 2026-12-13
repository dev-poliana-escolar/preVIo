# Protótipo Interjato — setup local de Laya

Instale Ollama 0.40 ou superior no Linux:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama --version
```

Se `curl http://localhost:11434/api/version` não responder, inicie `ollama serve`
em outro terminal e deixe-o aberto. Para uma instalação manual em
`~/.local/ollama`, adicione o binário ao `PATH` antes dos comandos abaixo:

```bash
export PATH="$HOME/.local/ollama/bin:$PATH"
```

O Laya está no catálogo oficial do Ollama; não precisa de GGUF ou Modelfile.

```bash
ollama pull laya
curl http://localhost:11434/api/version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python src/test_laya.py
```

`TYPESAFE_API_KEY=ollama` é um valor fictício aceito pelo servidor local.
O `.env` local fica fora do Git. O teste usa somente um caso inventado e faz
uma chamada a `/v1/systemone`. Laya é treinado para inglês; este exemplo
mantém a descrição e os critérios em inglês, com rótulos em português.
