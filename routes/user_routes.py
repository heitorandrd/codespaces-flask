"""Rotas @login_required: /dashboard, /perfil, /historico/novo e /metas."""
import os

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from config import settings
from services import auth_service, saude_service, tracking_service
from utils.decorators import login_required
from utils.formatacao import formatar
from utils.uploads import validar_foto

user_bp = Blueprint('user', __name__)

FORM_MEDICAO_VAZIO = {'peso': '', 'periodicidade': 'mensal', 'observacoes': ''}


def _renderizar_dashboard(usuario, form=None, erro=None):
    """Monta o painel: formulário de medição, gráfico vs. metas e linha do tempo fotográfica."""
    user_id = usuario['user_id']
    registros = tracking_service.listar_historico(user_id)
    metas = tracking_service.listar_metas(user_id)
    for meta in metas:
        meta['tipo'] = saude_service.tipo_da_meta(meta)
        meta['progresso'] = saude_service.progresso_meta(meta, registros)

    return render_template(
        'dashboard.html',
        usuario=auth_service.publico(usuario),
        registros=list(reversed(registros)),  # mais recentes primeiro
        metas=metas,
        dados_grafico=tracking_service.montar_dados_grafico(registros, metas),
        periodicidades=settings.PERIODICIDADES,
        tipos_meta=settings.TIPOS_META,
        sexos=settings.SEXOS,
        form=form or FORM_MEDICAO_VAZIO,
        erro_medicao=erro,
    ), (400 if erro else 200)


@user_bp.route('/dashboard')
@login_required
def dashboard():
    return _renderizar_dashboard(g.usuario)


# ---------------------------------------------------------------
# Registro unificado: medição + foto corporal
# ---------------------------------------------------------------
@user_bp.route('/historico/novo', methods=['POST'])
@login_required
def novo_historico():
    usuario = g.usuario
    user_id = usuario['user_id']
    form = {
        'peso': request.form.get('peso', '').strip(),
        'periodicidade': request.form.get('periodicidade', ''),
        'observacoes': request.form.get('observacoes', '').strip()[:300],
    }
    caminho_fisico = None

    try:
        peso = saude_service.validar_peso(form['peso'])
        if form['periodicidade'] not in settings.PERIODICIDADES:
            raise ValueError('Escolha a periodicidade da medição.')

        # Validar a extensão (.jpg, .jpeg, .png, .webp) e o conteúdo da foto (obrigatória)
        extensao = validar_foto(request.files.get('foto'))

        # 1. ID único do registro: hist_<user_id>_<AAAAMMDDHHMMSS>
        historico_id = tracking_service.gerar_historico_id(user_id)

        # 2. Diretório do usuário: static/uploads/evolucao/<user_id>/ (criado se não existir)
        pasta_usuario = os.path.join(settings.UPLOAD_BASE_DIR, user_id)

        # 3. Salvar o arquivo usando o historico_id como nome da imagem
        nome_arquivo = f'{historico_id}.{extensao}'
        caminho_fisico = os.path.join(pasta_usuario, nome_arquivo)
        try:
            os.makedirs(pasta_usuario, exist_ok=True)
            request.files['foto'].save(caminho_fisico)
        except OSError:
            caminho_fisico = None
            raise ValueError('Não foi possível salvar a foto neste ambiente de hospedagem.')

        # 4. Gravar a url relativa em url_foto (exibida com url_for('static', filename=item.url_foto))
        url_relativa = f'{settings.UPLOAD_URL_PREFIX}/{user_id}/{nome_arquivo}'
        registro = tracking_service.criar_registro(
            historico_id, user_id, peso, usuario['altura'], usuario['idade'], usuario['sexo'],
            form['periodicidade'], url_relativa, form['observacoes'])
    except ValueError as erro:
        return _renderizar_dashboard(usuario, form, str(erro))
    except Exception:
        # falha no Firestore: não deixa a foto órfã no disco
        if caminho_fisico and os.path.exists(caminho_fisico):
            os.remove(caminho_fisico)
        raise

    flash('Medição registrada! IMC %s (%s) e %s%% de gordura (%s).' % (
        formatar(registro['imc']), registro['classificacao_imc'],
        formatar(registro['percentual_gordura']), registro['classificacao_gordura']), 'ok')
    return redirect(url_for('user.dashboard') + '#evolucao')


# ---------------------------------------------------------------
# Metas
# ---------------------------------------------------------------
@user_bp.route('/metas', methods=['POST'])
@login_required
def nova_meta():
    try:
        tracking_service.criar_meta(
            g.usuario['user_id'],
            request.form.get('titulo', ''),
            request.form.get('tipo', ''),
            request.form.get('valor_alvo', ''),
            request.form.get('prazo', ''))
    except ValueError as erro:
        flash(str(erro), 'erro')
    else:
        flash('Meta adicionada.', 'ok')
    return redirect(url_for('user.dashboard') + '#evolucao')


@user_bp.route('/metas/<meta_id>/alternar', methods=['POST'])
@login_required
def alternar_meta(meta_id):
    if not tracking_service.alternar_meta(meta_id, g.usuario['user_id']):
        flash('Meta não encontrada.', 'erro')
    return redirect(url_for('user.dashboard') + '#evolucao')


@user_bp.route('/metas/<meta_id>/excluir', methods=['POST'])
@login_required
def excluir_meta(meta_id):
    if tracking_service.excluir_meta(meta_id, g.usuario['user_id']):
        flash('Meta removida.', 'ok')
    else:
        flash('Meta não encontrada.', 'erro')
    return redirect(url_for('user.dashboard') + '#evolucao')


# ---------------------------------------------------------------
# Perfil e gestão da conta
# ---------------------------------------------------------------
@user_bp.route('/perfil', methods=['GET', 'POST'])
@login_required
def perfil():
    usuario = g.usuario
    erro = None
    campos = {
        'nome': usuario['nome'],
        'idade': str(usuario['idade']),
        'sexo': str(usuario['sexo']),
        'altura': formatar(usuario['altura']),
    }

    if request.method == 'POST':
        campos = {
            'nome': request.form.get('nome', '').strip(),
            'idade': request.form.get('idade', '').strip(),
            'sexo': request.form.get('sexo', ''),
            'altura': request.form.get('altura', '').strip(),
        }
        nova_senha = request.form.get('nova_senha', '')
        try:
            auth_service.validar_conta(campos['nome'], usuario['email'])
            idade, sexo, altura = auth_service.validar_biometria(campos['idade'], campos['sexo'], campos['altura'])
            if nova_senha:
                auth_service.validar_senha(nova_senha)
            auth_service.atualizar_perfil(usuario['user_id'], campos['nome'], idade, sexo, altura, nova_senha)
        except ValueError as e:
            erro = str(e)
        else:
            session['nome'] = campos['nome']
            flash('Dados atualizados com sucesso!', 'ok')
            return redirect(url_for('user.perfil'))

    return render_template('profile.html', usuario=auth_service.publico(usuario), campos=campos, erro=erro,
                           roles=settings.ROLES, sexos=settings.SEXOS), (400 if erro else 200)


@user_bp.route('/perfil/desativar', methods=['POST'])
@login_required
def desativar_conta():
    """Soft delete: ativo = False e encerra a sessão."""
    try:
        auth_service.definir_ativo(g.usuario['user_id'], False)
    except ValueError as erro:
        flash(str(erro), 'erro')
        return redirect(url_for('user.perfil'))
    session.clear()
    flash('Sua conta foi desativada. Só um administrador pode reativá-la.', 'ok')
    return redirect(url_for('auth.login'))