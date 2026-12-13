"""Configurações do portal: variáveis de ambiente, chaves secretas e regras de upload."""
import os
import secrets

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, '.env')

load_dotenv(ENV_PATH)


def _garantir_variaveis():
    """Cria o que estiver faltando (SECRET_KEY, ADMIN_EMAIL, ADMIN_SENHA).

    Em desenvolvimento os valores gerados são gravados no .env (ignorado pelo git).
    Em hospedagens com disco somente leitura a gravação falha: os valores valem só
    para este processo, por isso SECRET_KEY e ADMIN_SENHA devem ser cadastradas no
    painel da hospedagem.
    """
    padroes = [
        ('SECRET_KEY', secrets.token_hex(32)),
        ('ADMIN_EMAIL', 'admin@portal.com'),
        ('ADMIN_SENHA', secrets.token_urlsafe(9)),
    ]
    novos = [(chave, valor) for chave, valor in padroes if not os.environ.get(chave)]
    if not novos:
        return set(), True

    for chave, valor in novos:
        os.environ[chave] = valor

    try:
        precisa_quebra = False
        if os.path.exists(ENV_PATH) and os.path.getsize(ENV_PATH) > 0:
            with open(ENV_PATH, 'rb') as arquivo:
                arquivo.seek(-1, os.SEEK_END)
                precisa_quebra = arquivo.read(1) != b'\n'
        with open(ENV_PATH, 'a', encoding='utf-8') as arquivo:
            if precisa_quebra:
                arquivo.write('\n')
            for chave, valor in novos:
                arquivo.write('%s=%s\n' % (chave, valor))
        gravado = True
    except OSError:
        gravado = False
        print('>>> Aviso: não foi possível gravar o .env. Defina SECRET_KEY e ADMIN_SENHA '
              'nas variáveis de ambiente da hospedagem.')
    return {chave for chave, _ in novos}, gravado


VARIAVEIS_GERADAS, ENV_GRAVADO = _garantir_variaveis()

# --- Segurança e sessão -----------------------------------------------------
SECRET_KEY = os.environ['SECRET_KEY']
ADMIN_EMAIL = os.environ['ADMIN_EMAIL'].strip().lower()
ADMIN_SENHA = os.environ['ADMIN_SENHA']

# --- Firebase ---------------------------------------------------------------
# Credenciais: variável FIREBASE_CREDENTIALS_JSON (conteúdo do JSON) ou arquivo local
FIREBASE_CREDENTIALS_PATH = os.environ.get(
    'FIREBASE_CREDENTIALS_PATH', os.path.join(BASE_DIR, 'firebase-credentials.json'))

# --- Upload das fotos de evolução -------------------------------------------
# static/uploads/evolucao/<user_id>/<historico_id>.<ext>
UPLOAD_BASE_DIR = os.path.join(BASE_DIR, 'static', 'uploads', 'evolucao')
UPLOAD_URL_PREFIX = 'uploads/evolucao'  # caminho relativo à pasta static (vai para o Firestore)
EXTENSOES_PERMITIDAS = {'jpg', 'jpeg', 'png', 'webp'}
TAMANHO_MAX_UPLOAD = 5 * 1024 * 1024  # 5 MB
AVATAR_PADRAO = 'images/default_avatar.png'

# --- Dados fixos --------------------------------------------------------------
ROLES = {'user': 'Usuário', 'admin': 'Administrador'}
SEXOS = {1: 'Masculino', 0: 'Feminino'}
PERIODICIDADES = {'diario': 'Diário', 'semanal': 'Semanal', 'quinzenal': 'Quinzenal', 'mensal': 'Mensal'}
TIPOS_META = {'peso': 'Peso (kg)', 'gordura': '% de gordura'}

EQUIPE = [
    {'nome': 'Diego', 'papel': 'Aluno'},
    {'nome': 'Gustavo', 'papel': 'Aluno'},
    {'nome': 'Heitor', 'papel': 'Aluno'},
    {'nome': 'Kauanny', 'papel': 'Aluna'},
]