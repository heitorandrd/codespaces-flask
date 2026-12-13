"""Decoradores de proteção de rotas: @login_required (401) e @admin_required (403)."""
from functools import wraps

from flask import abort, g, session

from services import auth_service


def login_required(funcao):
    """Bloqueia visitantes sem sessão ativa (HTTP 401) e contas desativadas."""
    @wraps(funcao)
    def protegida(*args, **kwargs):
        usuario = auth_service.usuario_atual()
        if usuario is None:
            session.clear()
            abort(401)
        # mantém a sessão igual ao banco (se um admin mudou o nome ou o perfil)
        session['nome'] = usuario['nome']
        session['email'] = usuario['email']
        session['role'] = usuario['role']
        g.usuario = usuario
        return funcao(*args, **kwargs)
    return protegida


def admin_required(funcao):
    """Exige login e role 'admin' (HTTP 403 para os demais)."""
    @login_required
    def protegida(*args, **kwargs):
        if session.get('role') != 'admin':
            abort(403)
        return funcao(*args, **kwargs)
    return wraps(funcao)(protegida)