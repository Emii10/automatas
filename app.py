from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import string  # <- para detectar prácticamente cualquier símbolo de puntuación

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

# =====================================================
#      LÓGICA DEL AFN
# =====================================================

def build_transition_map(transitions):
    """
    Transforma la lista de transiciones en un diccionario:
    (estado, símbolo) -> conjunto de estados destino
    """
    trans_map = {}
    for t in transitions:
        src = t["from"]
        symbol = t["symbol"]
        for dst in t["to"]:
            key = (src, symbol)
            if key not in trans_map:
                trans_map[key] = set()
            trans_map[key].add(dst)
    return trans_map


def epsilon_closure(trans_map, states):
    """
    Cierre epsilon de un conjunto de estados.
    Acepta símbolos 'ε' y 'eps' como epsilon.
    """
    stack = list(states)
    closure = set(states)

    while stack:
        s = stack.pop()
        for sym in ("ε", "eps"):
            key = (s, sym)
            for dst in trans_map.get(key, set()):
                if dst not in closure:
                    closure.add(dst)
                    stack.append(dst)

    return closure


def move(trans_map, states, symbol):
    """
    Mueve el AFN con un símbolo dado desde un conjunto de estados.
    """
    result = set()
    for s in states:
        key = (s, symbol)
        result |= trans_map.get(key, set())
    return result


def simulate_nfa(nfa, input_str):
    """
    Simula el AFN recibido en formato JSON.
    """
    start = nfa["start_state"]
    accept_states = set(nfa["accept_states"])
    transitions = nfa["transitions"]

    trans_map = build_transition_map(transitions)

    current = epsilon_closure(trans_map, {start})
    steps = [{
        "position": 0,
        "symbol": "",
        "current_states": sorted(current),
        "note": "ε-cierre inicial"
    }]

    pos = 0
    for ch in input_str:
        pos += 1
        moved = move(trans_map, current, ch)
        current = epsilon_closure(trans_map, moved)
        steps.append({
            "position": pos,
            "symbol": ch,
            "current_states": sorted(current),
            "note": ""
        })

    accepted = any(s in accept_states for s in current)
    return {
        "accepted": accepted,
        "current_states": sorted(current),
        "steps": steps
    }

# =====================================================
#      ANALIZADOR LÉXICO MEJORADO (MÁS CARACTERES)
# =====================================================

KEYWORDS = {
    "int", "float", "if", "else", "while", "for",
    "return", "string", "bool", "true", "false", "void",
    "char", "double"
}

DOUBLE_OPS = {
    "==", "!=", ">=", "<=", "&&", "||",
    "++", "--", "+=", "-=", "*=", "/=", "%=",
    "<<", ">>", "->", "::"
}

SINGLE_OPS = set("+-*/%=!<>&|^~")
DELIMITERS = set("(){}[];,.:#")

def lex_code(code: str):
    """
    Analizador léxico sencillo estilo C.
    Recorre TODO el código y genera tokens con:
    - type  : tipo de token (PALABRA_RESERVADA, IDENTIFICADOR, NUMERO, CADENA,
              CARACTER, OPERADOR, DELIMITADOR, SIMBOLO, ERROR)
    - lexeme: texto del token
    - line  : número de línea (1-based)
    - column: columna inicial (1-based)
    """
    tokens = []
    lines = code.splitlines()

    for line_number, line in enumerate(lines, start=1):
        i = 0
        length = len(line)

        while i < length:
            ch = line[i]

            # Espacios en blanco
            if ch.isspace():
                i += 1
                continue

            # Comentario //
            if ch == "/" and i + 1 < length and line[i+1] == "/":
                # ignorar el resto de la línea
                break

            # Cadenas "..."
            if ch == '"':
                start_col = i + 1
                lexeme = '"'
                i += 1
                while True:
                    if i >= length:
                        # cadena sin cerrar
                        tokens.append({
                            "type": "ERROR",
                            "lexeme": lexeme,
                            "line": line_number,
                            "column": start_col
                        })
                        break
                    # escape \" o \\ etc.
                    if line[i] == '\\' and i + 1 < length:
                        lexeme += line[i] + line[i+1]
                        i += 2
                        continue
                    if line[i] == '"':
                        lexeme += '"'
                        i += 1
                        tokens.append({
                            "type": "CADENA",
                            "lexeme": lexeme,
                            "line": line_number,
                            "column": start_col
                        })
                        break
                    lexeme += line[i]
                    i += 1
                continue

            # Literales de carácter: 'a' o '\n'
            if ch == "'":
                start_col = i + 1
                lexeme = "'"
                i += 1
                if i < length:
                    if line[i] == '\\' and i + 1 < length:
                        lexeme += line[i] + line[i+1]
                        i += 2
                    else:
                        lexeme += line[i]
                        i += 1
                if i < length and line[i] == "'":
                    lexeme += "'"
                    i += 1
                    tokens.append({
                        "type": "CARACTER",
                        "lexeme": lexeme,
                        "line": line_number,
                        "column": start_col
                    })
                else:
                    tokens.append({
                        "type": "ERROR",
                        "lexeme": lexeme,
                        "line": line_number,
                        "column": start_col
                    })
                continue

            # Identificadores o palabras reservadas
            if ch.isalpha() or ch == "_":
                start_col = i + 1
                lexeme = ch
                i += 1
                while i < length and (line[i].isalnum() or line[i] == "_"):
                    lexeme += line[i]
                    i += 1
                token_type = "PALABRA_RESERVADA" if lexeme in KEYWORDS else "IDENTIFICADOR"
                tokens.append({
                    "type": token_type,
                    "lexeme": lexeme,
                    "line": line_number,
                    "column": start_col
                })
                continue

            # Números (enteros y flotantes)
            if ch.isdigit():
                start_col = i + 1
                lexeme = ch
                i += 1
                has_dot = False
                while i < length and (line[i].isdigit() or (line[i] == "." and not has_dot)):
                    if line[i] == ".":
                        has_dot = True
                    lexeme += line[i]
                    i += 1
                tokens.append({
                    "type": "NUMERO",
                    "lexeme": lexeme,
                    "line": line_number,
                    "column": start_col
                })
                continue

            # Operadores de dos caracteres
            if i + 1 < length:
                two = line[i:i+2]
                if two in DOUBLE_OPS:
                    tokens.append({
                        "type": "OPERADOR",
                        "lexeme": two,
                        "line": line_number,
                        "column": i + 1
                    })
                    i += 2
                    continue

            # Operadores de un carácter
            if ch in SINGLE_OPS:
                tokens.append({
                    "type": "OPERADOR",
                    "lexeme": ch,
                    "line": line_number,
                    "column": i + 1
                })
                i += 1
                continue

            # Delimitadores clásicos
            if ch in DELIMITERS:
                tokens.append({
                    "type": "DELIMITADOR",
                    "lexeme": ch,
                    "line": line_number,
                    "column": i + 1
                })
                i += 1
                continue

            # Cualquier otro signo de puntuación lo tomamos como SIMBOLO,
            # para que también "cuente" y no se pierda ni corte el análisis.
            if ch in string.punctuation:
                tokens.append({
                    "type": "SIMBOLO",
                    "lexeme": ch,
                    "line": line_number,
                    "column": i + 1
                })
                i += 1
                continue

            # Cualquier otra cosa MUY rara: ERROR
            tokens.append({
                "type": "ERROR",
                "lexeme": ch,
                "line": line_number,
                "column": i + 1
            })
            i += 1

    return tokens

# =====================================================
#      RUTAS FLASK
# =====================================================

@app.route("/")
def index():
    # Sirve tu index.html de la misma carpeta
    return send_from_directory(".", "index.html")

@app.post("/simulate_nfa")
def api_simulate_nfa():
    data = request.get_json(force=True)
    nfa = data.get("nfa", {})
    input_str = data.get("input_str", "")
    result = simulate_nfa(nfa, input_str)
    return jsonify(result)

@app.post("/lex")
def api_lex():
    data = request.get_json(force=True)
    code = data.get("code", "")
    tokens = lex_code(code)
    return jsonify({"tokens": tokens})

# =====================================================

if __name__ == "__main__":
    app.run(debug=True)
