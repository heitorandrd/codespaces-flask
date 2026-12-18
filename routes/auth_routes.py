"""Autenticação: GET/POST /login, GET/POST /register e GET /logout."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from config import settings
from services import auth_service

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if auth_service.usuario_atual():
        return redirect(url_for('user.dashboard'))

    email, erro = '', None
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        usuario, erro = auth_service.autenticar(email, request.form.get('senha', ''))
        if usuario:
            auth_service.iniciar_sessao(usuario)
            resposta = redirect(url_for('user.dashboard'))
            # cookie de uso único (60 s): o header mostra "Bem-vindo de volta!" uma vez; a sessão não muda
            resposta.set_cookie('boas_vindas', '1', max_age=60, httponly=True, samesite='Lax')
            return resposta
    return render_template('login.html', email=email, erro=erro)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if auth_service.usuario_atual():
        return redirect(url_for('user.dashboard'))

    campos, erro = {'nome': '', 'email': '', 'idade': '', 'sexo': '1', 'altura': '', 'role': 'user'}, None
    if request.method == 'POST':
        campos, erro, usuario = auth_service.cadastrar_pelo_formulario(request.form)
        if usuario:
            flash('Conta criada com sucesso! Entre com o seu e-mail e a senha.', 'ok')
            return redirect(url_for('auth.login'))
    return render_template('register.html', campos=campos, erro=erro, sexos=settings.SEXOS,
                           roles=settings.ROLES, modo_admin=False), (400 if erro else 200)


@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('public.index'))