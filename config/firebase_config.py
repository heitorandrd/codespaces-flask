"""Inicialização do firebase-admin e acesso ao cliente do Firestore."""
import json
import os
import threading

from config import settings


class FirebaseNaoConfigurado(RuntimeError):
    """Levantada quando as credenciais do Firebase não existem ou são inválidas."""


_db = None
_trava = threading.Lock()


def definir_cliente(db):
    """Injeta um cliente já pronto (usado nos testes com um Firestore falso)."""
    global _db
    _db = db


def _credencial():
    from firebase_admin import credentials

    bruto = os.environ.get('FIREBASE_CREDENTIALS_JSON', '').strip()
    if bruto:
        try:
            return credentials.Certificate(json.loads(bruto))
        except ValueError as erro:
            raise FirebaseNaoConfigurado(
                'FIREBASE_CREDENTIALS_JSON não contém um JSON de credenciais válido.') from erro

    if os.path.isfile(settings.FIREBASE_CREDENTIALS_PATH):
        try:
            return credentials.Certificate(settings.FIREBASE_CREDENTIALS_PATH)
        except ValueError as erro:
            raise FirebaseNaoConfigurado(
                'O arquivo de credenciais do Firebase é inválido.') from erro

    raise FirebaseNaoConfigurado(
        'Credenciais do Firebase não encontradas. Defina FIREBASE_CREDENTIALS_JSON '
        'ou coloque o JSON em %s.' % settings.FIREBASE_CREDENTIALS_PATH)


def get_db():
    """Devolve o cliente do Firestore, inicializando o firebase-admin na primeira chamada."""
    global _db
    if _db is not None:
        return _db
    with _trava:
        if _db is None:
            try:
                import firebase_admin
                from firebase_admin import firestore
            except ImportError as erro:
                raise FirebaseNaoConfigurado(
                    'O pacote firebase-admin não está instalado (pip install -r requirements.txt).') from erro
            if not firebase_admin._apps:
                firebase_admin.initialize_app(_credencial())
            _db = firestore.client()
    return _db