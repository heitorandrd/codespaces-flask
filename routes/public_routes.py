"""Rotas públicas: GET /, GET /sobre e POST /calcular (calculadora rápida, sem gravar no Firestore)."""
from flask import Blueprint, render_template, request

from config import settings
from services import auth_service, saude_service
from utils.formatacao import formatar

public_bp = Blueprint('public', __name__)


def _pagina_inicial(campos, resultado=None, erro=None):
    return render_template('index.html', campos=campos, resultado=resultado, erro=erro,
                           sexos=settings.SEXOS), (400 if erro else 200)


@public_bp.route('/')
def index():
    return _pagina_inicial({'peso': '', 'altura': '', 'idade': '', 'sexo': '1'})


@public_bp.route('/sobre')
def sobre():
    return render_template('sobre.html', equipe=settings.EQUIPE)


@public_bp.route('/calcular', methods=['POST'])
def calcular():
    """Calcula IMC, peso ideal e % de gordura e mostra o resultado na tela (nada é persistido)."""
    campos = {chave: request.form.get(chave, '').strip() for chave in ('peso', 'altura', 'idade', 'sexo')}
    try:
        peso = saude_service.validar_peso(campos['peso'])
        idade, sexo, altura = auth_service.validar_biometria(campos['idade'], campos['sexo'], campos['altura'])
    except ValueError as erro:
        return _pagina_inicial(campos, erro=str(erro))

    resultado = saude_service.avaliar(peso, altura, idade, sexo)
    resultado.update({
        'peso_txt': formatar(peso),
        'altura_cm': round(altura * 100),
        'idade': idade,
        'sexo_label': settings.SEXOS[sexo],
    })
    return _pagina_inicial(campos, resultado=resultado)