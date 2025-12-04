from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import re
from typing import Dict, Set, List
import os

app = Flask(__name__)
CORS(app)  # permite que el frontend pueda llamar a la API

# ------------ Servir index.html ------------

@app.route("/")
def index():
    # Sirve el index.html desde la misma carpeta donde está app.py
    return send_from_directory(".", "index.html")

# =====================
#   LÓGICA DE AFN
# =====================

class NFA:
    def __init__(self, states, alphabet, transitions, start_state, accept_states):
        self.states = set(states)
        self.alphabet = set(alphabet)
        self.transitions: Dict[tuple, Set[str]] = transitions
        self.start_state = start_state
        self.accept_states = set(accept_states)

    def epsilon_closure(self, states: Set[str]) -> Set[str]:
        stack = list(states)
        closure = set(states)

        while stack:
            state = stack.pop()
            for (s, symbol), dests in self.transitions.items():
                if s == state and symbol == 'ε':
                    for d in dests:
                        if d not in closure:
                            closure.add(d)
                            stack.append(d)
        return closure

    def move(self, states: Set[str], symbol: str) -> Set[str]:
        result = set()
        for state in states:
            dests = self.transitions.get((state, symbol), set())
            result |= dests
        return result

    def simulate(self, input_str: str):
        current_states = self.epsilon_closure({self.start_state})
        steps = [{
            "symbol": "ε-closure(start)",
            "current_states": sorted(list({self.start_state})),
            "closure": sorted(list(current_states))
        }]

        for symbol in input_str:
            move_states = self.move(current_states, symbol)
            closure = self.epsilon_closure(move_states)
            steps.append({
                "symbol": symbol,
                "current_states": sorted(list(move_states)),
                "closure": sorted(list(closure))
            })
            current_states = closure

        accepted = len(current_states & self.accept_states) > 0
        return {
            "steps": steps,
            "accepted": accepted,
            "final_states": sorted(list(current_states))
        }


def build_nfa_from_json(data) -> NFA:
    states = data["states"]
    alphabet = data["alphabet"]
    start_state = data["start_state"]
    accept_states = data["accept_states"]
    trans_list = data["transitions"]

    transitions: Dict[tuple, Set[str]] = {}
    for t in trans_list:
        key = (t["from"], t["symbol"])
        dests = set(t["to"])
        if key in transitions:
            transitions[key] |= dests
        else:
            transitions[key] = dests

    return NFA(states, alphabet, transitions, start_state, accept_states)


@app.route("/simulate_nfa", methods=["POST"])
def simulate_nfa():
    data = request.get_json()
    nfa_data = data["nfa"]
    input_str = data.get("input_str", "")

    nfa = build_nfa_from_json(nfa_data)
    result = nfa.simulate(input_str)
    return jsonify(result)

# =========================
#   ANALIZADOR LÉXICO
# =========================

TOKEN_SPECS = [
    ("NUMBER",   r'\d+(\.\d+)?'),
    ("ID",       r'[A-Za-z_]\w*'),
    ("OP",       r'==|!=|<=|>=|\+|-|\*|/|=|<|>'),
    ("LPAREN",   r'\('),
    ("RPAREN",   r'\)'),
    ("LBRACE",   r'\{'),
    ("RBRACE",   r'\}'),
    ("SEMICOL",  r';'),
    ("COMMA",    r','),
    ("WS",       r'[ \t\n]+'),
    ("MISMATCH", r'.'),
]

KEYWORDS = {
    "if", "else", "while", "for", "int", "float", "return", "void"
}

master_pat = re.compile(
    "|".join(f"(?P<{name}>{pattern})" for name, pattern in TOKEN_SPECS)
)

def lex(code: str):
    tokens: List[dict] = []
    for mo in master_pat.finditer(code):
        kind = mo.lastgroup
        value = mo.group()
        pos = mo.start()

        if kind == "WS":
            continue
        elif kind == "ID" and value in KEYWORDS:
            kind = "KEYWORD"
        elif kind == "MISMATCH":
            tokens.append({"type": "ERROR", "value": value, "pos": pos})
            continue

        tokens.append({"type": kind, "value": value, "pos": pos})
    return tokens


@app.route("/lex", methods=["POST"])
def lex_endpoint():
    data = request.get_json()
    code = data.get("code", "")
    tokens = lex(code)
    return jsonify({"tokens": tokens})


if __name__ == "__main__":
    # Para local usa 5000, en servidores tipo Render lee la variable PORT
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port,)
