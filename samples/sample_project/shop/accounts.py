# Deliberately insecure demo code for Code Bandit AI.
import hashlib
import random


def hash_password(password):
    return hashlib.sha1(password.encode()).hexdigest()


def reset_code():
    return random.randint(1000, 9999)


def run_rule(rule, data):
    return eval(rule, {"data": data})
