"""Operações nas coleções 'historico_medidas' e 'metas' do Firestore."""
import secrets
from datetime import datetime

from config.firebase_config import get_db
from services import saude_service
from utils.formatacao import agora, num

COL_HISTORICO = 'historico_medidas'
COL_METAS = 'metas'


# ---------------------------------------------------------------
# Histórico de medidas
# ---------------------------------------------------------------
def gerar_historico_id(user_id):
    """Identificador único do registro: hist_<user_id>_<AAAAMMDDHHMMSS> (com sufixo se já existir)."""
    base = 'hist_%s_%s' % (user_id, datetime.now().strftime('%Y%m%d%H%M%S'))
    historico_id, contador = base, 1
    while get_db().collection(COL_HISTORICO).document(historico_id).get().exists:
        contador += 1
        historico_id = '%s_%d' % (base, contador)
    return historico_id


def criar_registro(historico_id, user_id, peso, altura, idade, sexo, periodicidade, url_foto, observacoes):
    """Calcula IMC e % de gordura e grava o documento em 'historico_medidas'."""
    avaliacao = saude_service.avaliar(peso, altura, idade, sexo)
    registro = {
        'historico_id': historico_id,
        'user_id': user_id,
        'peso': peso,
        'altura': altura,
        'imc': round(avaliacao['imc'], 2),
        'classificacao_imc': avaliacao['imc_rotulo'],
        'percentual_gordura': round(avaliacao['gordura'], 1),
        'classificacao_gordura': avaliacao['gordura_rotulo'],
        'periodicidade': periodicidade,
        'url_foto': url_foto,
        'observacoes': observacoes,
        'data_registro': agora(),
    }
    get_db().collection(COL_HISTORICO).document(historico_id).set(registro)
    return registro


def listar_historico(user_id):
    """Registros do usuário, do mais antigo para o mais recente.

    Consulta só com .where('user_id', '==', ...) e ordena em Python: evita o índice composto do Firestore.
    """
    documentos = get_db().collection(COL_HISTORICO).where('user_id', '==', user_id).stream()
    registros = [documento.to_dict() for documento in documentos]
    return sorted(registros, key=lambda x: x['data_registro'])


def contar_registros():
    """Total de medições gravadas (indicador do painel administrativo)."""
    return sum(1 for _ in get_db().collection(COL_HISTORICO).stream())


# ---------------------------------------------------------------
# Metas
# ---------------------------------------------------------------
def listar_metas(user_id):
    documentos = get_db().collection(COL_METAS).where('user_id', '==', user_id).stream()
    metas = [documento.to_dict() for documento in documentos]
    return sorted(metas, key=lambda m: m['data_criacao'])


def criar_meta(user_id, titulo, tipo, valor_alvo_txt, prazo=''):
    """Valida e grava uma meta. Levanta ValueError com mensagem amigável."""
    titulo = titulo.strip()
    if not 3 <= len(titulo) <= 120:
        raise ValueError('Dê à meta um título de 3 a 120 caracteres.')
    if tipo not in saude_service.CAMPO_DA_META:
        raise ValueError('Escolha se a meta é de peso ou de percentual de gordura.')
    try:
        valor_alvo = num(valor_alvo_txt)
    except ValueError:
        raise ValueError('O valor alvo precisa ser um número.')
    if not 0 < valor_alvo <= (500 if tipo == 'peso' else 100):
        raise ValueError('O valor alvo está fora do limite permitido.')
    prazo = prazo.strip()
    if prazo:
        try:
            datetime.strptime(prazo, '%Y-%m-%d')
        except ValueError:
            raise ValueError('Informe um prazo válido.')

    meta = {
        'meta_id': 'meta_%s' % secrets.token_hex(6),
        'user_id': user_id,
        'titulo': titulo,
        'tipo': tipo,
        'valor_alvo': valor_alvo,
        'prazo': prazo,
        'concluida': False,
        'data_criacao': agora(),
    }
    get_db().collection(COL_METAS).document(meta['meta_id']).set(meta)
    return meta


def obter_meta(meta_id, user_id):
    """Meta do usuário, ou None se não existir ou pertencer a outra pessoa."""
    documento = get_db().collection(COL_METAS).document(meta_id).get()
    if not documento.exists:
        return None
    meta = documento.to_dict()
    return meta if meta.get('user_id') == user_id else None


def alternar_meta(meta_id, user_id):
    """Marca ou desmarca a meta como concluída. Devolve False se a meta não for do usuário."""
    meta = obter_meta(meta_id, user_id)
    if meta is None:
        return False
    get_db().collection(COL_METAS).document(meta_id).update({'concluida': not meta.get('concluida', False)})
    return True


def excluir_meta(meta_id, user_id):
    """Remove a meta do usuário. Devolve False se ela não for dele."""
    if obter_meta(meta_id, user_id) is None:
        return False
    get_db().collection(COL_METAS).document(meta_id).delete()
    return True


# ---------------------------------------------------------------
# Dados para o gráfico (Chart.js)
# ---------------------------------------------------------------
def montar_dados_grafico(registros, metas):
    """Estrutura JSON lida por static/js/charts.js: evolução + linhas de alvo das metas ativas."""
    return {
        'registros': [
            {
                'data': r['data_registro'][:10],
                'periodicidade': r.get('periodicidade', ''),
                'peso': r['peso'],
                'gordura': r['percentual_gordura'],
            }
            for r in registros
        ],
        'metas': [
            {
                'titulo': m['titulo'],
                'tipo': saude_service.tipo_da_meta(m),
                'valor_alvo': m['valor_alvo'],
            }
            for m in metas if not m.get('concluida')
        ],
    }