"""Rotas @admin_required: /admin/dashboard e /admin/usuario/<user_id>/..."""
from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from config import settings
from services import auth_service, tracking_service
from utils.decorators import admin_required

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


@admin_bp.route('/')
@admin_required
def raiz():
    return redirect(url_for('admin.dashboard'))


@admin_bp.route('/dashboard')
@admin_required
def dashboard():
    usuarios = auth_service.listar_usuarios()
    hoje = datetime.now().strftime('%Y-%m-%d')
    ativos = [u for u in usuarios if u.get('ativo')]
    estatisticas = {
        'total': len(usuarios),
        'ativos': len(ativos),
        'inativos': len(usuarios) - len(ativos),
        'admins': sum(1 for u in ativos if u['role'] == 'admin'),
        'comuns': sum(1 for u in ativos if u['role'] == 'user'),
        'hoje': sum(1 for u in usuarios if u.get('data_cadastro', '').startswith(hoje)),
        'registros': tracking_service.contar_registros(),
    }
    return render_template('admin_dashboard.html', usuarios=[auth_service.publico(u) for u in usuarios],
                           estatisticas=estatisticas, roles=settings.ROLES, sexos=settings.SEXOS)


@admin_bp.route('/usuario/novo', methods=['GET', 'POST'])
@admin_required
def novo_usuario():
    campos, erro = {'nome': '', 'email': '', 'idade': '', 'sexo': '1', 'altura': '', 'role': 'user'}, None
    if request.method == 'POST':
        campos, erro, usuario = auth_service.cadastrar_pelo_formulario(request.form, permitir_role=True)
        if usuario:
            flash('Usuário %s criado com sucesso.' % usuario['nome'], 'ok')
            return redirect(url_for('admin.dashboard'))
    return render_template('register.html', campos=campos, erro=erro, sexos=settings.SEXOS,
                           roles=settings.ROLES, modo_admin=True), (400 if erro else 200)


@admin_bp.route('/usuario/<user_id>/role', methods=['POST'])
@admin_required
def alterar_role(user_id):
    novo_role = request.form.get('role', '')
    try:
        auth_service.definir_role(user_id, novo_role)
    except ValueError as erro:
        flash(str(erro), 'erro')
        return redirect(url_for('admin.dashboard'))

    flash('Perfil do usuário alterado para %s.' % settings.ROLES[novo_role], 'ok')
    if user_id == session.get('user_id') and novo_role != 'admin':
        return redirect(url_for('user.dashboard'))  # o admin deixou de ser admin
    return redirect(url_for('admin.dashboard'))


@admin_bp.route('/usuario/<user_id>/ativo', methods=['POST'])
@admin_required
def alterar_ativo(user_id):
    ativo = request.form.get('ativo') == '1'
    try:
        auth_service.definir_ativo(user_id, ativo)
    except ValueError as erro:
        flash(str(erro), 'erro')
        return redirect(url_for('admin.dashboard'))

    if user_id == session.get('user_id') and not ativo:  # o admin desativou a si mesmo
        session.clear()
        flash('Sua conta foi desativada.', 'ok')
        return redirect(url_for('auth.login'))
    flash('Usuário %s.' % ('reativado' if ativo else 'desativado'), 'ok')
    return redirect(url_for('admin.dashboard'))