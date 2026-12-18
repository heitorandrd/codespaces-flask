"""Funções de apoio: números, datas e textos."""
import unicodedata
from datetime import datetime, timedelta, timezone
from math import isfinite

FORMATO_DATA = '%Y-%m-%d %H:%M:%S'


def agora():
    """Data e hora atuais no formato guardado no Firestore ('2026-12-03 13:15:00')."""
    return datetime.now().strftime(FORMATO_DATA)


FUSO_BRASILIA = timezone(timedelta(hours=-3))  # o Render roda em UTC; o Brasil não usa horário de verão

def saudacao(momento=None):
    """'Bom dia', 'Boa tarde' ou 'Boa noite' pelo horário de Brasília."""
    hora = (momento or datetime.now(FUSO_BRASILIA)).hour
    if 5 <= hora < 12:
        return 'Bom dia'
    if 12 <= hora < 18:
        return 'Boa tarde'
    return 'Boa noite'

def primeiro_nome(nome):
    """'Maria da Silva' vira 'Maria' (vazio se não houver nome)."""
    partes = str(nome or '').split()
    return partes[0] if partes else ''


def num(texto):
    """Converte texto em número (aceita vírgula). Dá ValueError se não for número."""
    valor = float(str(texto).strip().replace(',', '.'))
    if not isfinite(valor):
        raise ValueError('número inválido')
    return valor


def formatar(valor):
    """62.0 vira '62' e 20.67 continua '20.67'."""
    return str(int(valor)) if valor == int(valor) else str(valor)


def data_br(texto, hora=True):
    """'2026-12-03 13:15:00' vira '03/12/2026 às 13:15' (ou só '03/12/2026')."""
    try:
        data = datetime.strptime(texto, FORMATO_DATA)
    except (TypeError, ValueError):
        return texto or ''
    return data.strftime('%d/%m/%Y às %H:%M' if hora else '%d/%m/%Y')


def slug(texto):
    """'Atlético' vira 'atletico' (usado para escolher a classe CSS do selo)."""
    sem_acento = unicodedata.normalize('NFKD', str(texto)).encode('ascii', 'ignore').decode('ascii')
    return sem_acento.strip().lower().replace(' ', '-')