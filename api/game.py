import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from flask import Flask, jsonify, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2048
ENDPOINT = "https://jreabhxtfpjvcuqfcnps.supabase.co/rest/v1/rpc/btr_action"

@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response

@app.route("/<path:route>", methods=["GET", "POST"])
def game(route):
    action = request.args.get("action", route)
    allowed = ("world", "status") if request.method == "GET" else ("join", "move", "chat", "mission")
    if action not in allowed:
        return jsonify(error="Rota inválida."), 404
    payload = request.get_json() if request.method == "POST" else {}
    if not isinstance(payload, dict):
        return jsonify(error="Dados inválidos."), 400
    body = {"action": action, "session_key": request.cookies.get("realm", ""), "payload": payload}
    try:
        rpc = Request(ENDPOINT, data=json.dumps(body).encode(), headers={
            "apikey": os.environ["BTR_PUBLISHABLE_KEY"], "Content-Type": "application/json"})
        with urlopen(rpc, timeout=6) as result:
            data = json.load(result)
    except HTTPError as exc:
        if exc.code in (400,409):
            return jsonify(error="Confira o nome, o destino e o saldo ou aguarde para tentar novamente."), exc.code
        return jsonify(error="Banco indisponível."), 503
    except (KeyError, TimeoutError, URLError, ValueError):
        return jsonify(error="Banco indisponível."), 503
    if isinstance(data, dict) and "error" in data:
        return jsonify(error=data["error"]), data.get("status", 400)
    if action == "join" and isinstance(data, dict):
        response = jsonify(True)
        response.set_cookie("realm", data["session"], httponly=True, secure=True, samesite="Strict", max_age=2592000)
        return response
    return jsonify(data)
