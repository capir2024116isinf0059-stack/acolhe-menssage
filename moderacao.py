import re
import unicodedata

PALAVRAS_PROIBIDAS = [
    "idiota", "imbecil", "burro", "desgracado", "vai se ferrar","morreu","vitimizando","quero morrer","seu merda "
]

# Expressões gerais de urgência, sem tentar diagnosticar a pessoa.
SINAIS_DE_URGENCIA = [
    "preciso de ajuda urgente",
    "estou em perigo",
    "nao estou seguro",
    "nao me sinto seguro",
    "alguem esta me ameaçando",
]

def normalizar(texto):
    texto = (texto or "").lower()
    texto = unicodedata.normalize("NFD", texto)
    return "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )

def verificar_mensagem(mensagem):
    texto = normalizar(mensagem)

    for palavra in PALAVRAS_PROIBIDAS:
        termo = normalizar(palavra)
        if re.search(r"\b" + re.escape(termo) + r"\b", texto):
            return "bloqueada"

    for frase in SINAIS_DE_URGENCIA:
        if normalizar(frase) in texto:
            return "urgente"

    return "permitida"
