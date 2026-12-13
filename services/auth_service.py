"""Cadastro, login e gestão da coleção 'usuarios' no Firestore."""
import re
import secrets

from flask import session
from werkzeug.security import check_password_hash, generate_password_hash

from config import settings
from config.firebase_config import get_db
from utils.formatacao import agora, num

COLECAO = 'usuarios'
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

# hash "de mentira": o login demora o mesmo tempo com e-mails que não existem
HASH_FALSO = generate_password_hash(secrets.token_hex(8), method='pbkdf2:sha256')


def _colecao():
    return get_db().collection(COLECAO)


# ---------------------------------------------------------------
# Validações
# ---------------------------------------------------------------
def validar_conta(nome, email):
    """Valida nome e e-mail. Levanta ValueError com uma mensagem amigável."""
    if not 2 <= len(nome) <= 80:
        raise ValueError('Informe um nome com 2 a 80 caracteres.')
    if len(email) > 120 or not EMAIL_RE.match(email):
        raise ValueError('Informe um e-mail válido.')


def validar_senha(senha):
    """Mínimo de 8 caracteres, com pelo menos uma letra e um número."""
    if not 8 <= len(senha) <= 128:
        raise ValueError('A senha deve ter de 8 a 128 caracteres.')
    if not re.search(r'[A-Za-z]', senha) or not re.search(r'\d', senha):
        raise ValueError('A senha deve ter pelo menos uma letra e um número.')


def validar_biometria(idade_txt, sexo_txt, altura_txt):
    """Converte idade, sexo (1 = masculino, 0 = feminino) e altura (m ou cm). Devolve (idade, sexo, altura)."""
    try:
        idade = int(num(idade_txt))
        altura = num(altura_txt)
    except ValueError:
        raise ValueError('Idade e altura precisam ser números.')
    if sexo_txt not in ('0', '1'):
        raise ValueError('Selecione o sexo.')
    if altura > 3:  # altura informada em centímetros (ex.: 175)
        altura = altura / 100
    if not 1 <= idade <= 120:
        raise ValueError('A idade deve estar entre 1 e 120 anos.')
    if not 0.5 <= altura <= 2.8:
        raise ValueError('A altura deve ser informada em metros (ex.: 1,75).')
    return idade, int(sexo_txt), round(altura, 2)


# ---------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------
def publico(usuario):
    """Cópia do usuário SEM o hash da senha (única versão que vai para os templates)."""
    return {chave: valor for chave, valor in usuario.items() if chave != 'senha_hash'}


def buscar_por_id(user_id):
    documento = _colecao().document(user_id).get()
    return documento.to_dict() if documento.exists else None


def buscar_por_email(email):
    email = email.strip().lower()
    for documento in _colecao().where('email', '==', email).limit(1).stream():
        return documento.to_dict()
    return None


def listar_usuarios():
    """Todos os usuários, do cadastro mais antigo para o mais recente (ordenado em Python)."""
    usuarios = [documento.to_dict() for documento in _colecao().stream()]
    return sorted(usuarios, key=lambda u: (u.get('data_cadastro', ''), u['user_id']))


def _outros_admins_ativos(ignorar_id):
    admins = _colecao().where('role', '==', 'admin').stream()
    return sum(1 for d in admins if d.to_dict().get('ativo') and d.id != ignorar_id)


def usuario_atual():
    """Usuário da sessão, lido do Firestore. Devolve None se não existir ou estiver desativado."""
    user_id = session.get('user_id')
    if not user_id:
        return None
    usuario = buscar_por_id(user_id)
    if usuario is None or usuario.get('ativo') is not True:
        return None
    return usuario


# ---------------------------------------------------------------
# Cadastro e login
# ---------------------------------------------------------------
def _novo_user_id():
    for _ in range(10):
        user_id = 'usr-' + secrets.token_hex(4)
        if not _colecao().document(user_id).get().exists:
            return user_id
    raise RuntimeError('Não foi possível gerar um identificador de usuário.')


def criar_usuario(nome, email, senha, idade, sexo, altura, role='user', user_id=None):
    """Cria o documento em 'usuarios'. Levanta ValueError se o e-mail já existir."""
    email = email.strip().lower()
    if buscar_por_email(email):
        raise ValueError('Este e-mail já está cadastrado.')
    if role not in settings.ROLES:
        role = 'user'

    usuario = {
        'user_id': user_id or _novo_user_id(),
        'nome': nome,
        'email': email,
        'senha_hash': generate_password_hash(senha, method='pbkdf2:sha256'),
        'idade': idade,
        'sexo': sexo,
        'altura': altura,
        'role': role,
        'data_cadastro': agora(),
        'ativo': True,
    }
    _colecao().document(usuario['user_id']).set(usuario)
    return usuario


def cadastrar_pelo_formulario(form, permitir_role=False):
    """Valida o formulário de cadastro e cria o usuário. Devolve (campos, erro, usuario).

    Só o painel administrativo pode escolher a role; no cadastro público ela é sempre 'user'.
    """
    campos = {
        'nome': form.get('nome', '').strip(),
        'email': form.get('email', '').strip().lower(),
        'idade': form.get('idade', '').strip(),
        'sexo': form.get('sexo', '1'),
        'altura': form.get('altura', '').strip(),
        'role': form.get('role', 'user'),
    }
    if not permitir_role or campos['role'] not in settings.ROLES:
        campos['role'] = 'user'

    senha = form.get('senha', '')
    try:
        validar_conta(campos['nome'], campos['email'])
        idade, sexo, altura = validar_biometria(campos['idade'], campos['sexo'], campos['altura'])
        validar_senha(senha)
        if senha != form.get('confirmar_senha', ''):
            raise ValueError('As senhas não conferem.')
        usuario = criar_usuario(campos['nome'], campos['email'], senha, idade, sexo, altura, campos['role'])
    except ValueError as erro:
        return campos, str(erro), None
    return campos, None, usuario


def autenticar(email, senha):
    """Confere e-mail, senha (check_password_hash) e ativo == True. Devolve (usuario, erro)."""
    usuario = buscar_por_email(email)
    # confere a senha mesmo se o e-mail não existir (o tempo de resposta é o mesmo)
    senha_correta = check_password_hash(usuario['senha_hash'] if usuario else HASH_FALSO, senha)
    if not usuario or not senha_correta:
        return None, 'E-mail ou senha incorretos.'
    if usuario.get('ativo') is not True:
        return None, 'Esta conta foi desativada e não pode mais entrar.'
    return usuario, None


def iniciar_sessao(usuario):
    """Começa uma sessão nova guardando apenas user_id, nome, email e role."""
    session.clear()
    session['user_id'] = usuario['user_id']
    session['nome'] = usuario['nome']
    session['email'] = usuario['email']
    session['role'] = usuario['role']


# ---------------------------------------------------------------
# Atualizações
# ---------------------------------------------------------------
def atualizar_perfil(user_id, nome, idade, sexo, altura, nova_senha=''):
    """Atualiza nome e dados biométricos; troca a senha (novo hash) só se uma nova for enviada."""
    campos = {'nome': nome, 'idade': idade, 'sexo': sexo, 'altura': altura}
    if nova_senha:
        campos['senha_hash'] = generate_password_hash(nova_senha, method='pbkdf2:sha256')
    _colecao().document(user_id).update(campos)


def definir_ativo(user_id, ativo):
    """Ativa ou desativa a conta (soft delete). Protege o último administrador ativo."""
    usuario = buscar_por_id(user_id)
    if usuario is None:
        raise ValueError('Usuário não encontrado.')
    if not ativo and usuario['role'] == 'admin' and usuario.get('ativo') and _outros_admins_ativos(user_id) == 0:
        raise ValueError('Não é possível desativar o último administrador ativo.')
    _colecao().document(user_id).update({'ativo': bool(ativo)})


def definir_role(user_id, role):
    """Troca o perfil entre 'user' e 'admin'. Protege o último administrador ativo."""
    if role not in settings.ROLES:
        raise ValueError('Perfil inválido.')
    usuario = buscar_por_id(user_id)
    if usuario is None:
        raise ValueError('Usuário não encontrado.')
    if role != 'admin' and usuario['role'] == 'admin' and usuario.get('ativo') and _outros_admins_ativos(user_id) == 0:
        raise ValueError('O sistema precisa de pelo menos um administrador ativo.')
    _colecao().document(user_id).update({'role': role})


def garantir_admin_padrao():
    """Cria o administrador padrão (ADMIN_EMAIL / ADMIN_SENHA) se ainda não existir nenhum admin."""
    if any(True for _ in _colecao().where('role', '==', 'admin').limit(1).stream()):
        return False
    if buscar_por_email(settings.ADMIN_EMAIL):
        return False

    criar_usuario('Administrador', settings.ADMIN_EMAIL, settings.ADMIN_SENHA, 30, 1, 1.75,
                  role='admin', user_id='usr-admin')
    print('\n>>> Administrador padrão criado no Firestore: %s' % settings.ADMIN_EMAIL)
    if 'ADMIN_SENHA' in settings.VARIAVEIS_GERADAS and not settings.ENV_GRAVADO:
        print('>>> Senha gerada (o .env não pôde ser gravado): %s' % settings.ADMIN_SENHA)
    elif 'ADMIN_SENHA' in settings.VARIAVEIS_GERADAS:
        print('>>> A senha está no arquivo .env (variável ADMIN_SENHA).')
    print('>>> Troque a senha depois de entrar.\n')
    return True