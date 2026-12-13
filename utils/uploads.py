"""Validação das fotos corporais enviadas junto com as medições."""
import os

from config import settings


def tipo_imagem(cabecalho):
    """Descobre o tipo real da imagem pelos primeiros bytes (não confia no nome do arquivo)."""
    if cabecalho.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if cabecalho.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if cabecalho[:4] == b'RIFF' and cabecalho[8:12] == b'WEBP':
        return 'webp'
    return None


def validar_foto(arquivo):
    """Valida a extensão (.jpg, .jpeg, .png, .webp) e o conteúdo. Devolve a extensão real."""
    if arquivo is None or not arquivo.filename:
        raise ValueError('Envie a foto corporal desta medição.')

    extensao_nome = os.path.splitext(arquivo.filename)[1].lower().lstrip('.')
    if extensao_nome not in settings.EXTENSOES_PERMITIDAS:
        raise ValueError('Envie uma imagem nos formatos .jpg, .jpeg, .png ou .webp.')

    cabecalho = arquivo.stream.read(12)
    arquivo.stream.seek(0)
    extensao = tipo_imagem(cabecalho)
    if extensao is None:
        raise ValueError('Esse arquivo não é uma imagem válida.')
    return extensao