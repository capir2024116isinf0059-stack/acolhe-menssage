import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)
DATABASE = os.environ.get("DATABASE_PATH", str(INSTANCE_DIR / "acolhe.db"))

CATEGORIAS = {
    "luto": "Apoio ao luto",
    "financeiro": "Apoio financeiro",
    "familiar": "Problemas familiares",
    "escolar": "Apoio escolar",
    "outro": "Outro tipo de apoio",
}

def conectar():
    conexao = sqlite3.connect(DATABASE, timeout=20)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao

def criar_tabelas():
    with conectar() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            nome TEXT NOT NULL,
            senha_hash TEXT NOT NULL,
            papel TEXT NOT NULL CHECK (papel IN ('reitor', 'apoiador')),
            ativo INTEGER NOT NULL DEFAULT 1,
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS usuario_categorias (
            usuario_id INTEGER NOT NULL,
            categoria TEXT NOT NULL,
            PRIMARY KEY (usuario_id, categoria),
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS salas (
            codigo TEXT PRIMARY KEY,
            estudante_id TEXT NOT NULL,
            estudante_nome TEXT NOT NULL,
            categoria TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'aguardando'
                CHECK (status IN ('aguardando', 'em_atendimento', 'encerrada')),
            apoiador_id INTEGER,
            apoiador_anonimo TEXT,
            criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            assumida_em TEXT,
            encerrada_em TEXT,
            FOREIGN KEY (apoiador_id) REFERENCES usuarios(id)
        );

        CREATE TABLE IF NOT EXISTS mensagens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo_sala TEXT NOT NULL,
            remetente TEXT NOT NULL,
            remetente_nome TEXT NOT NULL,
            mensagem TEXT NOT NULL,
            urgente INTEGER NOT NULL DEFAULT 0,
            criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (codigo_sala) REFERENCES salas(codigo)
        );

        CREATE TABLE IF NOT EXISTS auditoria (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER,
            acao TEXT NOT NULL,
            detalhe TEXT,
            criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        );

        CREATE INDEX IF NOT EXISTS idx_salas_status ON salas(status);
        CREATE INDEX IF NOT EXISTS idx_mensagens_sala ON mensagens(codigo_sala, id);
        """)
        # Migração simples para bases criadas por versões antigas.
        colunas = {r["name"] for r in db.execute("PRAGMA table_info(salas)")}
        if "estudante_nome" not in colunas:
            db.execute("ALTER TABLE salas ADD COLUMN estudante_nome TEXT NOT NULL DEFAULT 'Aluno'")
        if "categoria" not in colunas:
            db.execute("ALTER TABLE salas ADD COLUMN categoria TEXT NOT NULL DEFAULT 'outro'")
        if "status" not in colunas:
            db.execute("ALTER TABLE salas ADD COLUMN status TEXT NOT NULL DEFAULT 'aguardando'")
        if "apoiador_id" not in colunas:
            db.execute("ALTER TABLE salas ADD COLUMN apoiador_id INTEGER")
        if "apoiador_anonimo" not in colunas:
            db.execute("ALTER TABLE salas ADD COLUMN apoiador_anonimo TEXT")
        if "criada_em" not in colunas:
            db.execute("ALTER TABLE salas ADD COLUMN criada_em TEXT")
        if "assumida_em" not in colunas:
            db.execute("ALTER TABLE salas ADD COLUMN assumida_em TEXT")
        if "encerrada_em" not in colunas:
            db.execute("ALTER TABLE salas ADD COLUMN encerrada_em TEXT")

        # Migração da tabela de mensagens criada na primeira versão do projeto.
        colunas_mensagens = {
            r["name"] for r in db.execute("PRAGMA table_info(mensagens)")
        }
        if "remetente_nome" not in colunas_mensagens:
            db.execute(
                "ALTER TABLE mensagens ADD COLUMN remetente_nome TEXT NOT NULL DEFAULT 'Participante'"
            )
        if "urgente" not in colunas_mensagens:
            db.execute(
                "ALTER TABLE mensagens ADD COLUMN urgente INTEGER NOT NULL DEFAULT 0"
            )
        if "criada_em" not in colunas_mensagens:
            db.execute("ALTER TABLE mensagens ADD COLUMN criada_em TEXT")

def registrar_auditoria(usuario_id, acao, detalhe=""):
    with conectar() as db:
        db.execute(
            "INSERT INTO auditoria (usuario_id, acao, detalhe) VALUES (?, ?, ?)",
            (usuario_id, acao, detalhe[:500])
        )
