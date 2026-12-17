# Deliberately insecure demo file for Code Bandit AI. Do not use this code.
import hashlib
import os
import pickle
import random
import sqlite3

from flask import Flask, request

app = Flask(__name__)
API_KEY = "sk-demo-1234567890abcdef"  # fake demo value


def login(username, password):
    conn = sqlite3.connect("users.db")
    query = "SELECT * FROM users WHERE name = '" + username + "' AND pw = '" + password + "'"
    return conn.execute(query).fetchone()


def hash_password(password):
    return hashlib.md5(password.encode()).hexdigest()


def make_reset_token():
    return str(random.randint(100000, 999999))


@app.route("/ping")
def ping():
    host = request.args.get("host")
    return os.popen("ping -c 1 " + host).read()


@app.route("/load")
def load_session():
    return str(pickle.loads(request.data))


@app.route("/file")
def read_file():
    name = request.args.get("name")
    with open("uploads/" + name) as f:
        return f.read()


if __name__ == "__main__":
    app.run(debug=True)
