"""Persistent multiplayer API for Vercel."""
import math
import os
import re
import secrets
import time
from contextlib import contextmanager
from flask import Flask, jsonify, request
import psycopg

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2048
places = [(3, 3), (14, 3), (14, 10), (3, 10)]
initialized = False

@contextmanager
def database():
    global initialized
    url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
    if not url:
        raise RuntimeError("Banco de dados ainda não configurado.")
    with psycopg.connect(url, connect_timeout=5) as conn:
        if not initialized:
            with conn.transaction():
                conn.execute("select pg_advisory_xact_lock(7936581)")
                conn.execute("""create table if not exists btr_heroes (
                    token text primary key, name text unique not null, x int default 8,
                    y int default 7, seen double precision default 0, free int default 20000,
                    vip int default 120, mission int default 0, pending int default 0)""")
                conn.execute("""create table if not exists btr_messages (
                    id bigserial primary key, name text, msg text, t double precision)""")
            initialized = True
        yield conn

@app.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response

@app.route("/<path:route>", methods=["GET", "POST"])
def game(route):
    action = request.args.get("action", route)
    try:
        with database() as conn:
            return dispatch(conn, action)
    except psycopg.errors.UniqueViolation:
        return jsonify(error="Nome de personagem já utilizado."), 409
    except (psycopg.Error, RuntimeError):
        return jsonify(error="Banco do reino indisponível."), 503
    except (ValueError, TypeError, KeyError, IndexError):
        return jsonify(error="Ação inválida."), 400

def dispatch(conn, action):
    now = time.time()
    query = conn.execute
    if action == "status" and request.method == "GET":
        return jsonify(query("select count(*) from btr_heroes where seen>%s",(now-15,)).fetchone()[0])
    token = request.cookies.get("realm", "")
    row = query("select name,x,y,free,vip,mission,pending from btr_heroes where token=%s for update",(token,)).fetchone()
    data = request.get_json() if request.method == "POST" else {}
    if not isinstance(data, dict):
        raise ValueError()
    if action == "join" and request.method == "POST":
        if row:
            return jsonify(True)
        name = data["name"].strip()
        if not re.fullmatch(r"[^\W_][\w ]{1,19}", name):
            raise ValueError()
        token = secrets.token_hex(32)
        query("insert into btr_heroes(token,name,seen) values(%s,%s,%s)",(token,name,now))
        response = jsonify(True)
        response.set_cookie("realm",token,httponly=True,secure=True,samesite="Strict",max_age=2592000)
        return response
    if not row:
        return jsonify(error="Entre no reino."),401
    name,x,y,free,vip,mission,pending = row
    if action == "world" and request.method == "GET":
        query("update btr_heroes set seen=%s where token=%s",(now,token))
        return jsonify(name=name,x=x,y=y,free=free,vip=vip,mission=mission,pending=pending,
                       players=query("select name,x,y from btr_heroes where seen>%s",(now-15,)).fetchall(),
                       chat=query("select name,msg from btr_messages order by id desc limit 12").fetchall())
    if request.method != "POST":
        return jsonify(error="Método inválido."),405
    if action == "move":
        dx,dy = data["step"]
        if type(dx) != int or type(dy) != int or abs(dx)+abs(dy) != 1:
            raise ValueError()
        query("update btr_heroes set x=%s,y=%s where token=%s",(max(0,min(17,x+dx)),max(0,min(13,y+dy)),token))
    elif action == "mission":
        mode = data["mode"]
        if mode not in ("free","vip") or data["index"] != mission or math.dist((x,y),places[mission%4])>1.5:
            raise ValueError()
        premium = mode == "vip"
        if vip<20 if premium else free<2000:
            raise ValueError()
        query("update btr_heroes set free=free-%s,vip=vip-%s,pending=pending+%s,mission=mission+1 where token=%s",
              (0 if premium else 2000,20 if premium else 0,100 if premium else 0,token))
    elif action == "chat":
        msg = data["text"].strip()
        if not 0<len(msg)<=160 or query("select 1 from btr_messages where name=%s and t>%s",(name,now-2)).fetchone():
            raise ValueError()
        query("insert into btr_messages(name,msg,t) values(%s,%s,%s)",(name,msg,now))
    else:
        return jsonify(error="Rota desconhecida."),404
    return jsonify(True)
