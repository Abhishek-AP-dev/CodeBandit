# Deliberately insecure demo code for Code Bandit AI.
from flask import Flask, request

from shop.db import find_product
from shop.files import read_invoice

app = Flask(__name__)


@app.route("/product")
def product():
    return str(find_product(request.args.get("name", "")))


@app.route("/invoice")
def invoice():
    return read_invoice(request.args.get("id", ""))


if __name__ == "__main__":
    app.run(debug=True)
