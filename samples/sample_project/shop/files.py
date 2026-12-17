# Deliberately insecure demo code for Code Bandit AI.
import os
import subprocess

import yaml


def read_invoice(invoice_id):
    with open(os.path.join("invoices", invoice_id + ".txt")) as f:
        return f.read()


def load_settings(text):
    return yaml.load(text)


def compress(folder):
    subprocess.run("tar czf backup.tgz " + folder, shell=True)
