"""Portal Saúde & Bem-Estar: ponto de entrada Flask (monolito com Blueprints, Jinja2 e Firestore).

Desenvolvimento:  flask --debug run
Produção:         gunicorn app:app
"""
from flask import Flask, render_template, request, session, url_for

from config import settings
from config.firebase_config import FirebaseNaoConfigurado
from routes.admin_routes import admin_bp
from routes.auth_routes import auth_bp
from routes.public_routes import public_bp
from routes.user_routes import user_bp
from services import auth_service
from utils import formatacao
from utils.recursos import garantir_recursos

app = Flask(__name__)
app.secret_key = settings.SECRET_KEY                   # assina o cookie da sessão (impede adulteração)
app.config['MAX_CONTENT_LENGTH'] = settings.TAMANHO_MAX_UPLOAD
app.config['SESSION_COOKIE_HTTPONLY'] = True           # o JavaScript não consegue ler o cookie
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'          # o cookie não vai em formulários de outros sites

garantir_recursos()

app.register_blueprint(public_bp)
app.register_blueprint(auth_bp)
app.register_blueprint(user_bp)
app.register_blueprint(admin_bp)


# ---------------------------------------------------------------
# Administrador padrão (criado na primeira requisição que consegue falar com o Firestore)
# ---------------------------------------------------------------
_admin_verificado = False


@app.before_request
def garantir_admin_padrao():
    global _admin_verificado
    if _admin_verificado or request.endpoint == 'static':
        return
    try:
        auth_service.garantir_admin_padrao()
        _admin_verificado = True
    except FirebaseNaoConfigurado:
        pass  # as rotas que usam o banco mostram a página 503
    except Exception:  # noqa: BLE001 - falha temporária do Firestore não pode derrubar a página
        app.logger.exception('Não foi possível verificar o administrador padrão.')


# ---------------------------------------------------------------
# Auxiliares dos templates
# ---------------------------------------------------------------
@app.context_processor
def injetar_contexto():
    return {
        'ano': formatacao.agora()[:4],
        'usuario_logado': 'user_id' in session,
        'usuario_admin': session.get('role') == 'admin',
        'usuario_nome': session.get('nome', ''),
        'primeiro_nome': formatacao.primeiro_nome(session.get('nome', '')),
        'saudacao': formatacao.saudacao(),
        'boas_vindas': request.cookies.get('boas_vindas') == '1',
    }


@app.after_request
def limpar_boas_vindas(resposta):
    """Apaga o cookie de boas-vindas depois que a página que o usou foi montada."""
    if request.cookies.get('boas_vindas') and request.endpoint != 'static':
        resposta.delete_cookie('boas_vindas')
    return resposta


app.add_template_filter(formatacao.data_br, 'data_br')
app.add_template_filter(formatacao.slug, 'slug')


# ---------------------------------------------------------------
# Páginas de erro
# ---------------------------------------------------------------
def pagina_erro(codigo, tipo, titulo, subtitulo, mensagem, botao_texto, botao_url):
    return render_template('erro.html', codigo=codigo, tipo=tipo, titulo=titulo, subtitulo=subtitulo,
                           mensagem=mensagem, botao_texto=botao_texto, botao_url=botao_url), codigo


@app.errorhandler(401)
def erro_401(erro):
    return pagina_erro(401, 'bloqueio', 'Não autorizado', 'Acesso restrito',
                       'Você precisa estar logado para acessar esta página. Por favor, autentique-se para continuar.',
                       'Ir para o Login', url_for('auth.login'))


@app.errorhandler(403)
def erro_403(erro):
    return pagina_erro(403, 'escudo', 'Acesso negado', 'Permissão insuficiente',
                       'Esta área é restrita a administradores.',
                       'Voltar ao Meu Painel', url_for('user.dashboard'))


@app.errorhandler(404)
def erro_404(erro):
    return pagina_erro(404, 'aviso', 'Página não encontrada', 'Esse endereço não existe',
                       'Confira o endereço digitado ou volte para a página inicial.',
                       'Voltar ao Início', url_for('public.index'))


@app.errorhandler(413)
def erro_413(erro):
    limite = settings.TAMANHO_MAX_UPLOAD // (1024 * 1024)
    return pagina_erro(413, 'aviso', 'Arquivo muito grande', 'O envio passou do limite',
                       'A foto deve ter no máximo %d MB. Escolha uma imagem menor e tente de novo.' % limite,
                       'Voltar ao Início', url_for('public.index'))


@app.errorhandler(FirebaseNaoConfigurado)
def erro_firebase(erro):
    app.logger.error('Firebase indisponível: %s', erro)
    return pagina_erro(503, 'aviso', 'Banco de dados indisponível', 'Conexão com o Firestore',
                       'O portal não conseguiu se conectar ao banco de dados. Tente novamente em instantes.',
                       'Voltar ao Início', url_for('public.index'))


if __name__ == '__main__':
    app.run(debug=True)