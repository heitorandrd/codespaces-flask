"""Recursos gerados automaticamente (só se ainda não existirem): avatar, logo e favicon."""
import os
import struct
import zlib

from config import settings

STATIC_DIR = os.path.join(settings.BASE_DIR, 'static')


def _cobertura(distancia):
    """Suaviza a borda: 1 dentro da forma, 0 fora e valores intermediários na borda."""
    return max(0.0, min(1.0, 0.5 - distancia))


def _desenhar_icone(tamanho, tipo):
    """Desenha um ícone redondo verde e devolve as linhas de pixels RGBA."""
    verde, branco = (32, 110, 90), (255, 255, 255)
    centro = tamanho / 2
    linhas = []
    for y in range(tamanho):
        linha = bytearray()
        for x in range(tamanho):
            px, py = x + 0.5, y + 0.5
            fundo = _cobertura(((px - centro) ** 2 + (py - centro) ** 2) ** 0.5 - centro)
            if tipo == 'avatar':  # cabeça + ombros
                cabeca = _cobertura(((px - centro) ** 2 + (py - tamanho * 0.38) ** 2) ** 0.5 - tamanho * 0.18)
                elipse = (((px - centro) / (tamanho * 0.31)) ** 2 + ((py - tamanho * 0.92) / (tamanho * 0.30)) ** 2) ** 0.5
                forma = max(cabeca, _cobertura((elipse - 1) * tamanho * 0.30))
            else:  # logo: cruz da saúde
                horizontal = _cobertura(max(abs(px - centro) - tamanho * 0.26, abs(py - centro) - tamanho * 0.08))
                vertical = _cobertura(max(abs(px - centro) - tamanho * 0.08, abs(py - centro) - tamanho * 0.26))
                forma = max(horizontal, vertical)
            rgb = [round(v * (1 - forma) + b * forma) for v, b in zip(verde, branco)]
            linha += bytes(rgb + [round(255 * fundo)])
        linhas.append(bytes(linha))
    return linhas


def _png(tamanho, tipo):
    """Monta um arquivo PNG (sem bibliotecas externas) a partir do desenho."""
    bruto = b''.join(b'\x00' + linha for linha in _desenhar_icone(tamanho, tipo))

    def bloco(nome, dados):
        corpo = nome + dados
        return struct.pack('>I', len(dados)) + corpo + struct.pack('>I', zlib.crc32(corpo) & 0xffffffff)

    return (b'\x89PNG\r\n\x1a\n'
            + bloco(b'IHDR', struct.pack('>IIBBBBB', tamanho, tamanho, 8, 6, 0, 0, 0))
            + bloco(b'IDAT', zlib.compress(bruto, 9))
            + bloco(b'IEND', b''))


def garantir_recursos():
    """Cria as pastas e os arquivos padrão (avatar, logo e favicon) caso não existam.

    Em hospedagens com disco somente leitura (como a Vercel) a criação é ignorada em silêncio.
    """
    try:
        for pasta in (settings.UPLOAD_BASE_DIR, os.path.join(STATIC_DIR, 'images'), os.path.join(STATIC_DIR, 'icons')):
            os.makedirs(pasta, exist_ok=True)

        avatar = os.path.join(STATIC_DIR, 'images', 'default_avatar.png')
        if not os.path.exists(avatar):
            with open(avatar, 'wb') as arquivo:
                arquivo.write(_png(192, 'avatar'))

        logo = os.path.join(STATIC_DIR, 'images', 'logo.png')
        if not os.path.exists(logo):
            with open(logo, 'wb') as arquivo:
                arquivo.write(_png(128, 'logo'))

        favicon = os.path.join(STATIC_DIR, 'icons', 'favicon.ico')
        if not os.path.exists(favicon):
            png = _png(32, 'logo')
            cabecalho = struct.pack('<HHH', 0, 1, 1) + struct.pack('<BBBBHHII', 32, 32, 0, 0, 1, 32, len(png), 22)
            with open(favicon, 'wb') as arquivo:
                arquivo.write(cabecalho + png)
    except OSError:
        pass