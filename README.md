# Acolhe IFPI

Aplicação educacional Flask com chamados anônimos, categorias de apoio, painel de apoiadores e área administrativa.

## Instalação local

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

Configure as variáveis de ambiente antes de iniciar. É obrigatório definir uma chave secreta forte e as credenciais iniciais do Reitor:

```bash
# Linux/macOS
export SECRET_KEY="uma-chave-longa-e-aleatoria"
export ADMIN_USERNAME="reitor"
export ADMIN_PASSWORD="uma-senha-forte-com-mais-de-10-caracteres"
python app.py
```

No PowerShell:

```powershell
$env:SECRET_KEY="uma-chave-longa-e-aleatoria"
$env:ADMIN_USERNAME="reitor"
$env:ADMIN_PASSWORD="uma-senha-forte-com-mais-de-10-caracteres"
python app.py
```

Abra http://127.0.0.1:5000.

## Publicação

Configure no serviço de hospedagem:
- `SECRET_KEY`: segredo longo e aleatório.
- `ADMIN_USERNAME`: usuário inicial do Reitor.
- `ADMIN_PASSWORD`: senha forte do Reitor.
- `COOKIE_SECURE=1` quando o site estiver publicado em HTTPS.
- `DATABASE_PATH`: caminho de armazenamento persistente, se a plataforma exigir.

Comando de inicialização: `gunicorn app:app`.

**Atenção ao SQLite na hospedagem:** use disco persistente. Em plataformas cujo sistema de arquivos é temporário ou com múltiplas instâncias, migre para PostgreSQL antes de uso real. Não dependa de armazenamento efêmero para preservar conversas.

## Funcionalidades

- Aluno cria chamado sem conta e escolhe uma categoria.
- O sistema gera código de sala e identificador anônimo.
- Apoiador entra com credenciais criadas pelo Reitor.
- O Hub lista chamados das categorias atribuídas ao apoiador.
- A ação de assumir é atômica para evitar dois atendentes na mesma sala.
- Conversas ficam no banco após encerramento.
- Somente o Reitor tem rota para consultar o conteúdo do arquivo de conversas.
- Ações de login e consulta ao histórico são registradas em auditoria.

## Antes de usar com estudantes

Este é um protótipo educacional, não um serviço clínico. Faça revisão de segurança e validação institucional. Defina aviso de privacidade, base legal, prazo de retenção, processo de exclusão, responsáveis pelo tratamento, plano de resposta a incidentes e procedimento de encaminhamento para profissionais. O acesso exclusivo do Reitor no código não substitui controles institucionais, auditoria independente e avaliação da LGPD.

Para produção, acrescente proteção CSRF em todos os formulários, limitação de tentativas de login, política de troca de senha, backups criptografados, HTTPS, monitoramento e testes de autorização. Não publique com a senha de exemplo nem com a chave secreta padrão.
