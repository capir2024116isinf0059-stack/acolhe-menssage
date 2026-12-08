import os
import re
import secrets
import string
import uuid
from functools import wraps

from flask import (
    Flask, render_template, request, jsonify, session,
    redirect, url_for, flash, abort
)
from werkzeug.security import generate_password_hash, check_password_hash

from database import conectar, criar_tabelas, registrar_auditoria, CATEGORIAS
from moderacao import verificar_mensagem

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "DEV-NAO-USE-EM-PRODUCAO-" + secrets.token_hex(24))
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

criar_tabelas()

def criar_codigo(tamanho=8):
    alfabeto = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alfabeto) for _ in range(tamanho))

def criar_identificador(sufixo):
    return secrets.token_urlsafe(9).replace("-", "").replace("_", "") + "-" + sufixo

def usuario_atual():
    if session.get("user_id"):
        with conectar() as db:
            return db.execute(
                "SELECT id, username, nome, papel, ativo FROM usuarios WHERE id=?",
                (session["user_id"],)
            ).fetchone()
    return None

def login_requerido(*papeis):
    def decorador(func):
        @wraps(func)
        def interno(*args, **kwargs):
            user = usuario_atual()
            if not user or not user["ativo"] or (papeis and user["papel"] not in papeis):
                session.clear()
                return redirect(url_for("login"))
            return func(*args, **kwargs)
        return interno
    return decorador

def sala_do_participante():
    codigo = session.get("codigo_sala")
    anonimo = session.get("anonimo")
    papel = session.get("papel")
    if not codigo or not anonimo or papel not in ("aluno", "apoiador"):
        return None
    with conectar() as db:
        sala = db.execute("SELECT * FROM salas WHERE codigo=?", (codigo,)).fetchone()
    if not sala or sala["status"] == "encerrada":
        return None
    if papel == "aluno" and sala["estudante_id"] != anonimo:
        return None
    if papel == "apoiador" and sala["apoiador_anonimo"] != anonimo:
        return None
    return sala

def categorias_do_usuario(user_id):
    with conectar() as db:
        rows = db.execute(
            "SELECT categoria FROM usuario_categorias WHERE usuario_id=?",
            (user_id,)
        ).fetchall()
    return {r["categoria"] for r in rows}

def garantir_reitor_inicial():
    username = os.environ.get("ADMIN_USERNAME")
    password = os.environ.get("ADMIN_PASSWORD")
    if not username or not password:
        app.logger.warning("ADMIN_USERNAME/ADMIN_PASSWORD não configurados; configure para criar o primeiro Reitor.")
        return
    with conectar() as db:
        existente = db.execute(
            "SELECT id FROM usuarios WHERE papel='reitor' LIMIT 1"
        ).fetchone()
        if not existente:
            db.execute(
                "INSERT INTO usuarios (username,nome,senha_hash,papel) VALUES (?,?,?,?)",
                (username.strip(), "Reitor", generate_password_hash(password), "reitor")
            )

garantir_reitor_inicial()

@app.route("/")
def inicio():
    return render_template("index.html", categorias=CATEGORIAS)

@app.route("/criar-sala", methods=["POST"])
def criar_sala():
    categoria = request.form.get("categoria", "").strip()
    if categoria not in CATEGORIAS:
        flash("Escolha uma categoria válida.")
        return redirect(url_for("inicio"))

    estudante_id = uuid.uuid4().hex
    estudante_nome = criar_identificador("Aluno")
    with conectar() as db:
        codigo = criar_codigo()
        while db.execute("SELECT 1 FROM salas WHERE codigo=?", (codigo,)).fetchone():
            codigo = criar_codigo()
        db.execute("""
            INSERT INTO salas (codigo, estudante_id, estudante_nome, categoria)
            VALUES (?, ?, ?, ?)
        """, (codigo, estudante_id, estudante_nome, categoria))

    session.clear()
    session.update({
        "anonimo": estudante_id,
        "nome_anonimo": estudante_nome,
        "papel": "aluno",
        "codigo_sala": codigo
    })
    return redirect(url_for("chat"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        with conectar() as db:
            user = db.execute(
                "SELECT * FROM usuarios WHERE username=? AND ativo=1",
                (username,)
            ).fetchone()

        app.logger.warning(
            "LOGIN TESTE: usuario_encontrado=%s",
            user is not None
        )

        if user and check_password_hash(user["senha_hash"], password):
            session.clear()
            session["user_id"] = user["id"]

            registrar_auditoria(
                user["id"], "login", "Login realizado"
            )

            if user["papel"] == "reitor":
                return redirect(url_for("admin"))

            return redirect(url_for("hub"))

        flash("Usuário ou senha inválidos.")

    return render_template("login.html")


@app.route("/sair", methods=["POST"])
def sair():
    user = usuario_atual()
    if user:
        registrar_auditoria(user["id"], "logout", "Sessão encerrada")
    session.clear()
    return redirect(url_for("inicio"))

@app.route("/hub")
@login_requerido("apoiador")
def hub():
    user = usuario_atual()
    categorias = categorias_do_usuario(user["id"])
    if not categorias:
        salas = []
    else:
        marcadores = ",".join("?" for _ in categorias)
        with conectar() as db:
            salas = db.execute(f"""
                SELECT codigo, estudante_nome, categoria, criada_em
                FROM salas
                WHERE status='aguardando' AND categoria IN ({marcadores})
                ORDER BY criada_em ASC
            """, tuple(categorias)).fetchall()
    return render_template("hub.html", user=user, salas=salas, categorias=CATEGORIAS)

@app.route("/api/hub")
@login_requerido("apoiador")
def api_hub():
    user = usuario_atual()
    categorias = categorias_do_usuario(user["id"])
    if not categorias:
        return jsonify([])
    marcadores = ",".join("?" for _ in categorias)
    with conectar() as db:
        salas = db.execute(f"""
            SELECT codigo, estudante_nome, categoria, criada_em
            FROM salas
            WHERE status='aguardando' AND categoria IN ({marcadores})
            ORDER BY criada_em ASC
        """, tuple(categorias)).fetchall()
    return jsonify([dict(r) for r in salas])

@app.route("/assumir/<codigo>", methods=["POST"])
@login_requerido("apoiador")
def assumir_sala(codigo):
    user = usuario_atual()
    anonimo = criar_identificador("Apoio")
    with conectar() as db:
        sala = db.execute("SELECT * FROM salas WHERE codigo=?", (codigo,)).fetchone()
        if not sala or sala["status"] != "aguardando":
            flash("Este chamado já foi assumido ou encerrado.")
            return redirect(url_for("hub"))
        if sala["categoria"] not in categorias_do_usuario(user["id"]):
            abort(403)
        atualizacao = db.execute("""
            UPDATE salas
            SET status='em_atendimento', apoiador_id=?, apoiador_anonimo=?,
                assumida_em=CURRENT_TIMESTAMP
            WHERE codigo=? AND status='aguardando'
        """, (user["id"], anonimo, codigo))
        if atualizacao.rowcount != 1:
            flash("Outro apoiador acabou de assumir este chamado.")
            return redirect(url_for("hub"))
    session["codigo_sala"] = codigo
    session["anonimo"] = anonimo
    session["nome_anonimo"] = anonimo
    session["papel"] = "apoiador"
    registrar_auditoria(user["id"], "assumiu_chamado", codigo)
    return redirect(url_for("chat"))

@app.route("/chat")
def chat():
    sala = sala_do_participante()
    if not sala:
        session.pop("codigo_sala", None)
        session.pop("anonimo", None)
        session.pop("papel", None)
        return redirect(url_for("inicio"))
    return render_template(
        "chat.html",
        papel=session["papel"],
        nome=session["nome_anonimo"],
        codigo=sala["codigo"],
        categoria=CATEGORIAS.get(sala["categoria"], "Outro")
    )

@app.route("/api/mensagem", methods=["POST"])
def enviar_mensagem():
    sala = sala_do_participante()
    if not sala:
        return jsonify({"erro": "Sessão inválida ou sala encerrada."}), 403
    dados = request.get_json(silent=True) or {}
    mensagem = str(dados.get("mensagem", "")).strip()
    if not mensagem:
        return jsonify({"erro": "Digite uma mensagem."}), 400
    if len(mensagem) > 1000:
        return jsonify({"erro": "A mensagem deve ter no máximo 1000 caracteres."}), 400

    resultado = verificar_mensagem(mensagem)
    if resultado == "bloqueada":
        return jsonify({"erro": "Mensagem bloqueada pela moderação."}), 400

    remetente_nome = session.get("nome_anonimo", "Participante")
    with conectar() as db:
        db.execute("""
            INSERT INTO mensagens (codigo_sala, remetente, remetente_nome, mensagem, urgente)
            VALUES (?, ?, ?, ?, ?)
        """, (
            sala["codigo"], session["papel"], remetente_nome,
            mensagem, 1 if resultado == "urgente" else 0
        ))

    aviso = None
    if resultado == "urgente":
        aviso = (
            "Esta mensagem indica que pode ser necessário apoio imediato. "
            "Procure agora um adulto de confiança ou um profissional responsável. "
            "Se houver perigo imediato, procure um serviço de emergência local."
        )
    return jsonify({"sucesso": True, "alerta": aviso})

@app.route("/api/mensagens")
def receber_mensagens():
    sala = sala_do_participante()
    if not sala:
        return jsonify({"erro": "Sessão inválida."}), 403
    try:
        ultimo_id = max(0, int(request.args.get("de", 0)))
    except (ValueError, TypeError):
        return jsonify({"erro": "Identificador inválido."}), 400
    with conectar() as db:
        mensagens = db.execute("""
            SELECT id, remetente, remetente_nome, mensagem, urgente, criada_em
            FROM mensagens
            WHERE codigo_sala=? AND id>?
            ORDER BY id ASC
        """, (sala["codigo"], ultimo_id)).fetchall()
    return jsonify([{
        "id": r["id"],
        "remetente": r["remetente"],
        "remetente_nome": r["remetente_nome"],
        "mensagem": r["mensagem"],
        "urgente": bool(r["urgente"]),
        "criada_em": r["criada_em"]
    } for r in mensagens])

@app.route("/encerrar", methods=["POST"])
def encerrar():
    sala = sala_do_participante()
    if not sala:
        return redirect(url_for("inicio"))
    user = usuario_atual()
    with conectar() as db:
        db.execute("""
            UPDATE salas SET status='encerrada', encerrada_em=CURRENT_TIMESTAMP
            WHERE codigo=?
        """, (sala["codigo"],))
    if user:
        registrar_auditoria(user["id"], "encerrou_chamado", sala["codigo"])
    session.clear()
    return redirect(url_for("inicio"))

@app.route("/admin")
@login_requerido("reitor")
def admin():
    user = usuario_atual()
    with conectar() as db:
        apoiadores = db.execute("""
            SELECT id, username, nome, ativo FROM usuarios
            WHERE papel='apoiador' ORDER BY nome
        """).fetchall()
        salas = db.execute("""
            SELECT codigo, estudante_nome, categoria, status, criada_em, encerrada_em
            FROM salas ORDER BY criada_em DESC LIMIT 100
        """).fetchall()
    categorias_por_usuario = {}
    for apoiador in apoiadores:
        categorias_por_usuario[apoiador["id"]] = categorias_do_usuario(apoiador["id"])
    return render_template(
        "admin.html", user=user, apoiadores=apoiadores,
        categorias_por_usuario=categorias_por_usuario,
        categorias=CATEGORIAS, salas=salas
    )

@app.route("/admin/apoiadores/criar", methods=["POST"])
@login_requerido("reitor")
def criar_apoiador():
    nome = request.form.get("nome", "").strip()
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    selecionadas = request.form.getlist("categorias")
    if not nome or not re.fullmatch(r"[A-Za-z0-9_.-]{3,40}", username):
        flash("Informe nome e usuário válido (3 a 40 caracteres).")
        return redirect(url_for("admin"))
    if len(password) < 10:
        flash("A senha do apoiador deve ter pelo menos 10 caracteres.")
        return redirect(url_for("admin"))
    selecionadas = [c for c in selecionadas if c in CATEGORIAS]
    if not selecionadas:
        flash("Selecione ao menos uma categoria.")
        return redirect(url_for("admin"))
    try:
        with conectar() as db:
            cur = db.execute("""
                INSERT INTO usuarios (username, nome, senha_hash, papel)
                VALUES (?, ?, ?, 'apoiador')
            """, (username, nome, generate_password_hash(password)))
            user_id = cur.lastrowid
            db.executemany(
                "INSERT INTO usuario_categorias (usuario_id, categoria) VALUES (?, ?)",
                [(user_id, c) for c in selecionadas]
            )
        registrar_auditoria(usuario_atual()["id"], "criou_apoiador", username)
        flash("Apoiador criado com sucesso.")
    except Exception:
        flash("Não foi possível criar. Verifique se o nome de usuário já existe.")
    return redirect(url_for("admin"))

@app.route("/admin/apoiadores/<int:user_id>/status", methods=["POST"])
@login_requerido("reitor")
def alterar_status_apoiador(user_id):
    ativo = 1 if request.form.get("ativo") == "1" else 0
    with conectar() as db:
        db.execute(
            "UPDATE usuarios SET ativo=? WHERE id=? AND papel='apoiador'",
            (ativo, user_id)
        )
    registrar_auditoria(usuario_atual()["id"], "alterou_status_apoiador", str(user_id))
    flash("Acesso atualizado.")
    return redirect(url_for("admin"))

@app.route("/admin/historico")
@login_requerido("reitor")
def historico():
    with conectar() as db:
        salas = db.execute("""
            SELECT s.codigo, s.estudante_nome, s.categoria, s.status,
                   s.criada_em, s.encerrada_em, u.nome AS apoiador
            FROM salas s
            LEFT JOIN usuarios u ON u.id=s.apoiador_id
            ORDER BY s.criada_em DESC
        """).fetchall()
    return render_template("historico.html", salas=salas, categorias=CATEGORIAS)

@app.route("/admin/historico/<codigo>")
@login_requerido("reitor")
def detalhe_historico(codigo):
    with conectar() as db:
        sala = db.execute("""
            SELECT s.*, u.nome AS apoiador
            FROM salas s LEFT JOIN usuarios u ON u.id=s.apoiador_id
            WHERE s.codigo=?
        """, (codigo,)).fetchone()
        if not sala:
            abort(404)
        mensagens = db.execute("""
            SELECT remetente_nome, mensagem, criada_em, urgente
            FROM mensagens WHERE codigo_sala=? ORDER BY id
        """, (codigo,)).fetchall()
    registrar_auditoria(usuario_atual()["id"], "consultou_historico", codigo)
    return render_template(
        "historico_detalhe.html", sala=sala, mensagens=mensagens,
        categoria=CATEGORIAS.get(sala["categoria"], "Outro")
    )

@app.errorhandler(403)
def proibido(_):
    return "Acesso não autorizado.", 403

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
