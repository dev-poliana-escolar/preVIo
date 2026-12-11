from flask import Flask, render_template
from motor.preve_risco import gerar_analise_risco

app = Flask(__name__)

@app.route("/")
def index():
    clientes = gerar_analise_risco()
    return render_template("dashboard.html", clientes=clientes)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)