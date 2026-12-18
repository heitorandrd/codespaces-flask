"""Testes do Portal Saúde & Bem-Estar com um Firestore falso em memória (não precisa de internet).

Executar na raiz do projeto:  python -m unittest discover -s tests -v
"""
import io
import os
import shutil
import sys
import tempfile
import unittest

os.environ['SECRET_KEY'] = 'chave-de-teste'
os.environ['ADMIN_EMAIL'] = 'admin@portal.com'
os.environ['ADMIN_SENHA'] = 'Admin1234'
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_modulo  # noqa: E402
from config import firebase_config, settings  # noqa: E402
from services import auth_service, saude_service, tracking_service  # noqa: E402
from utils.recursos import _png  # noqa: E402


# ---------------------------------------------------------------
# Firestore falso: só a parte da API que o projeto usa
# ---------------------------------------------------------------
class FakeSnapshot:
    def __init__(self, doc_id, dados):
        self.id, self._dados = doc_id, dados

    @property
    def exists(self):
        return self._dados is not None

    def to_dict(self):
        return dict(self._dados) if self._dados is not None else None


class FakeQuery:
    def __init__(self, armazenamento, filtros=(), limite=None):
        self._armazenamento, self._filtros, self._limite = armazenamento, tuple(filtros), limite

    def where(self, campo, operador, valor):
        assert operador == '==', 'o fake só aceita =='
        return FakeQuery(self._armazenamento, self._filtros + ((campo, valor),), self._limite)

    def limit(self, n):
        return FakeQuery(self._armazenamento, self._filtros, n)

    def stream(self):
        achados = [FakeSnapshot(i, d) for i, d in self._armazenamento.items()
                   if all(d.get(c) == v for c, v in self._filtros)]
        return iter(achados[:self._limite] if self._limite else achados)


class FakeDocumento:
    def __init__(self, armazenamento, doc_id):
        self._armazenamento, self.id = armazenamento, doc_id

    def get(self):
        return FakeSnapshot(self.id, self._armazenamento.get(self.id))

    def set(self, dados):
        self._armazenamento[self.id] = dict(dados)

    def update(self, dados):
        self._armazenamento[self.id].update(dados)

    def delete(self):
        self._armazenamento.pop(self.id, None)


class FakeColecao(FakeQuery):
    def document(self, doc_id):
        return FakeDocumento(self._armazenamento, doc_id)


class FakeFirestore:
    def __init__(self):
        self.colecoes = {}

    def collection(self, nome):
        return FakeColecao(self.colecoes.setdefault(nome, {}))


# ---------------------------------------------------------------
# Base dos testes
# ---------------------------------------------------------------
class Base(unittest.TestCase):
    def setUp(self):
        self.db = FakeFirestore()
        firebase_config.definir_cliente(self.db)
        app_modulo._admin_verificado = False
        self.pasta = tempfile.mkdtemp()
        self._upload_original = settings.UPLOAD_BASE_DIR
        settings.UPLOAD_BASE_DIR = self.pasta
        app_modulo.app.config['TESTING'] = True
        self.cliente = app_modulo.app.test_client()

    def tearDown(self):
        settings.UPLOAD_BASE_DIR = self._upload_original
        shutil.rmtree(self.pasta, ignore_errors=True)

    def cadastrar(self, cliente=None, email='ana@exemplo.com', nome='Ana Souza', idade='25', sexo='0', altura='1.65'):
        return (cliente or self.cliente).post('/register', data={
            'nome': nome, 'email': email, 'idade': idade, 'sexo': sexo, 'altura': altura,
            'senha': 'Senha1234', 'confirmar_senha': 'Senha1234'})

    def entrar(self, cliente=None, email='ana@exemplo.com', senha='Senha1234'):
        return (cliente or self.cliente).post('/login', data={'email': email, 'senha': senha})

    def usuario_logado(self, email='ana@exemplo.com', **kw):
        self.cadastrar(email=email, **kw)
        self.entrar(email=email)
        return auth_service.buscar_por_email(email)

    def medicao(self, cliente=None, peso='70.5', periodicidade='mensal', nome='foto.jpg', conteudo=None, obs='em jejum'):
        dados = {'peso': peso, 'periodicidade': periodicidade, 'observacoes': obs}
        if nome is not None:
            dados['foto'] = (io.BytesIO(conteudo if conteudo is not None else _png(16, 'logo')), nome)
        return (cliente or self.cliente).post('/historico/novo', data=dados, content_type='multipart/form-data')


class TestSaude(unittest.TestCase):
    def test_imc_e_classificacao(self):
        self.assertAlmostEqual(saude_service.calcular_imc(70, 1.75), 22.857, places=3)
        self.assertEqual(saude_service.classificar_imc(18.4)[1], 'Magreza')
        self.assertEqual(saude_service.classificar_imc(18.5)[1], 'Normal')
        self.assertEqual(saude_service.classificar_imc(24.9)[1], 'Normal')
        self.assertEqual(saude_service.classificar_imc(25)[1], 'Sobrepeso')
        self.assertEqual(saude_service.classificar_imc(30)[1], 'Obesidade')

    def test_peso_ideal_e_limites(self):
        self.assertAlmostEqual(saude_service.peso_ideal(1.75), 67.375)
        self.assertAlmostEqual(saude_service.limites_peso(1.75)[0], 56.65625)

    def test_deurenberg(self):
        # 1,20×23,02 + 0,23×25 − 10,8×1 − 5,4 = 17,174
        self.assertAlmostEqual(saude_service.calcular_gordura(23.02, 25, 1), 17.174, places=3)
        # mulher: 1,20×22 + 0,23×30 − 0 − 5,4 = 27,9
        self.assertAlmostEqual(saude_service.calcular_gordura(22, 30, 0), 27.9, places=3)
        self.assertEqual(saude_service.calcular_gordura(10, 1, 1), 0)  # nunca negativo

    def test_classificacao_gordura(self):
        self.assertEqual(saude_service.classificar_gordura(5.9, 1)[1], 'Essencial')
        self.assertEqual(saude_service.classificar_gordura(14, 1)[1], 'Fitness')
        self.assertEqual(saude_service.classificar_gordura(13.9, 1)[1], 'Atlético')
        self.assertEqual(saude_service.classificar_gordura(24.9, 1)[1], 'Aceitável')
        self.assertEqual(saude_service.classificar_gordura(25, 1)[1], 'Obesidade')
        self.assertEqual(saude_service.classificar_gordura(24, 0)[1], 'Fitness')
        self.assertEqual(saude_service.classificar_gordura(32, 0)[1], 'Obesidade')

    def test_progresso_meta(self):
        registros = [
            {'data_registro': '2026-09-01 10:00:00', 'peso': 80.0, 'percentual_gordura': 25.0},
            {'data_registro': '2026-10-01 10:00:00', 'peso': 76.0, 'percentual_gordura': 22.0},
            {'data_registro': '2026-11-01 10:00:00', 'peso': 74.0, 'percentual_gordura': 20.0},
        ]
        meta_peso = {'titulo': 'Chegar a 70 kg', 'tipo': 'peso', 'valor_alvo': 70, 'data_criacao': '2026-08-20 09:00:00'}
        self.assertEqual(saude_service.progresso_meta(meta_peso, registros), 60.0)  # (74−80)/(70−80)
        meta_gordura = {'titulo': 'Atingir 18% de gordura corporal', 'valor_alvo': 18.0, 'data_criacao': '2026-10-15 00:00:00'}
        self.assertEqual(saude_service.tipo_da_meta(meta_gordura), 'gordura')  # deduzido do título
        self.assertEqual(saude_service.progresso_meta(meta_gordura, registros), 50.0)  # partida 22 → (20−22)/(18−22)
        meta_ganho = {'titulo': 'Subir para 80', 'tipo': 'peso', 'valor_alvo': 80, 'data_criacao': '2026-10-15 00:00:00'}
        self.assertEqual(saude_service.progresso_meta(meta_ganho, registros), 0.0)  # foi na direção errada
        meta_batida = {'titulo': 'x', 'tipo': 'peso', 'valor_alvo': 75, 'data_criacao': '2026-09-01 10:00:00'}
        self.assertEqual(saude_service.progresso_meta(meta_batida, registros), 100.0)
        self.assertEqual(saude_service.progresso_meta(meta_peso, []), 0.0)


class TestPublico(Base):
    def test_paginas_publicas_e_math_removido(self):
        self.assertEqual(self.cliente.get('/').status_code, 200)
        self.assertEqual(self.cliente.get('/sobre').status_code, 200)
        self.assertEqual(self.cliente.get('/login').status_code, 200)
        self.assertEqual(self.cliente.get('/register').status_code, 200)
        self.assertEqual(self.cliente.get('/math').status_code, 404)
        self.assertEqual(self.cliente.get('/math/soma/1/2').status_code, 404)

    def test_calculadora_nao_persiste(self):
        antes = {k: dict(v) for k, v in self.db.colecoes.items()}
        resposta = self.cliente.post('/calcular', data={'peso': '70', 'altura': '1.75', 'idade': '25', 'sexo': '1'})
        html = resposta.get_data(as_text=True)
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('22.86', html)
        self.assertIn('17.0%', html)
        self.assertIn('Fitness', html)
        self.assertIn('67.38 kg', html)
        depois = {k: dict(v) for k, v in self.db.colecoes.items()}
        self.assertEqual(antes.get('historico_medidas', {}), depois.get('historico_medidas', {}))
        self.assertEqual(depois.get('metas', {}), {})

    def test_calculadora_valida(self):
        for dados in ({'peso': 'abc', 'altura': '1.75', 'idade': '25', 'sexo': '1'},
                      {'peso': '70', 'altura': '9', 'idade': '25', 'sexo': '1'},
                      {'peso': '70', 'altura': '1.75', 'idade': '0', 'sexo': '1'},
                      {'peso': '70', 'altura': '1.75', 'idade': '25', 'sexo': 'x'}):
            resposta = self.cliente.post('/calcular', data=dados)
            self.assertEqual(resposta.status_code, 400, dados)
            self.assertIn('alerta-erro', resposta.get_data(as_text=True))
        # altura em centímetros é aceita
        self.assertEqual(self.cliente.post('/calcular', data={'peso': '70', 'altura': '175', 'idade': '25', 'sexo': '0'}).status_code, 200)


class TestAutenticacao(Base):
    def test_cadastro_grava_documento_conforme_modelo(self):
        resposta = self.cadastrar(sexo='1', altura='1.75', idade='25')
        self.assertEqual(resposta.status_code, 302)
        usuario = auth_service.buscar_por_email('ana@exemplo.com')
        self.assertEqual(set(usuario), {'user_id', 'nome', 'email', 'senha_hash', 'idade', 'sexo', 'altura',
                                        'role', 'data_cadastro', 'ativo'})
        self.assertTrue(usuario['user_id'].startswith('usr-'))
        self.assertTrue(usuario['senha_hash'].startswith('pbkdf2:sha256'))
        self.assertEqual((usuario['idade'], usuario['sexo'], usuario['altura'], usuario['role'], usuario['ativo']),
                         (25, 1, 1.75, 'user', True))
        self.assertNotIn('Senha1234', str(usuario))

    def test_cadastro_nao_permite_virar_admin(self):
        self.cliente.post('/register', data={'nome': 'Hacker', 'email': 'h@x.com', 'idade': '20', 'sexo': '1',
                                             'altura': '1.8', 'senha': 'Senha1234', 'confirmar_senha': 'Senha1234',
                                             'role': 'admin'})
        self.assertEqual(auth_service.buscar_por_email('h@x.com')['role'], 'user')

    def test_cadastro_validacoes(self):
        self.cadastrar()
        self.assertEqual(self.cadastrar().status_code, 400)                      # e-mail repetido
        self.assertEqual(self.cadastrar(email='b@x.com', idade='abc').status_code, 400)
        self.assertEqual(self.cadastrar(email='c@x.com', altura='5').status_code, 400)
        resposta = self.cliente.post('/register', data={'nome': 'Ana', 'email': 'd@x.com', 'idade': '20', 'sexo': '0',
                                                         'altura': '1.6', 'senha': 'Senha1234', 'confirmar_senha': 'outra123'})
        self.assertEqual(resposta.status_code, 400)

    def test_login_sessao_e_logout(self):
        self.cadastrar()
        erro = self.entrar(senha='errada123')
        self.assertIn('E-mail ou senha incorretos.', erro.get_data(as_text=True))
        self.assertIn('value="ana@exemplo.com"', erro.get_data(as_text=True))   # mantém o e-mail preenchido
        resposta = self.entrar()
        self.assertEqual(resposta.status_code, 302)
        with self.cliente.session_transaction() as sessao:
            self.assertEqual(set(sessao), {'user_id', 'nome', 'email', 'role'})
            self.assertEqual(sessao['role'], 'user')
        self.assertEqual(self.cliente.get('/dashboard').status_code, 200)
        self.cliente.get('/logout')
        self.assertEqual(self.cliente.get('/dashboard').status_code, 401)

    def test_login_conta_desativada(self):
        usuario = self.usuario_logado()
        auth_service.definir_ativo(usuario['user_id'], False)
        self.assertEqual(self.cliente.get('/dashboard').status_code, 401)        # sessão aberta deixa de valer
        outro = app_modulo.app.test_client()
        resposta = self.entrar(outro)
        self.assertIn('desativada', resposta.get_data(as_text=True))

    def test_senha_hash_nunca_vai_para_o_html(self):
        usuario = self.usuario_logado()
        for url in ('/dashboard', '/perfil'):
            self.assertNotIn(usuario['senha_hash'], self.cliente.get(url).get_data(as_text=True))
            self.assertNotIn('pbkdf2', self.cliente.get(url).get_data(as_text=True))

    def test_admin_padrao_criado_no_firestore(self):
        self.cliente.get('/')
        admin = auth_service.buscar_por_email('admin@portal.com')
        self.assertEqual((admin['role'], admin['ativo'], admin['user_id']), ('admin', True, 'usr-admin'))
        self.assertEqual(self.entrar(email='admin@portal.com', senha='Admin1234').status_code, 302)


class TestDecoradores(Base):
    ROTAS_USER = ('/dashboard', '/perfil')
    ROTAS_ADMIN = ('/admin/dashboard', '/admin/usuario/novo')

    def test_visitante_recebe_401(self):
        for rota in self.ROTAS_USER + self.ROTAS_ADMIN:
            self.assertEqual(self.cliente.get(rota).status_code, 401, rota)
        for rota in ('/historico/novo', '/metas', '/perfil/desativar'):
            self.assertEqual(self.cliente.post(rota).status_code, 401, rota)

    def test_usuario_comum_recebe_403_no_admin(self):
        self.usuario_logado()
        for rota in self.ROTAS_USER:
            self.assertEqual(self.cliente.get(rota).status_code, 200, rota)
        for rota in self.ROTAS_ADMIN:
            self.assertEqual(self.cliente.get(rota).status_code, 403, rota)

    def test_admin_acessa(self):
        self.cliente.get('/')
        self.entrar(email='admin@portal.com', senha='Admin1234')
        for rota in self.ROTAS_USER + self.ROTAS_ADMIN:
            self.assertEqual(self.cliente.get(rota).status_code, 200, rota)

    def test_cookie_adulterado_nao_vira_admin(self):
        self.usuario_logado()
        with self.cliente.session_transaction() as sessao:
            sessao['role'] = 'admin'          # tentativa de escalar privilégio na sessão
        self.assertEqual(self.cliente.get('/admin/dashboard').status_code, 403)  # o banco manda


class TestMedicoes(Base):
    def test_medicao_com_foto_salva_arquivo_e_documento(self):
        usuario = self.usuario_logado(sexo='1', idade='25', altura='1.75')
        uid = usuario['user_id']
        resposta = self.medicao(peso='70.5', periodicidade='mensal', nome='foto_dezembro.JPG',
                                conteudo=b'\xff\xd8\xff\xe0' + b'0' * 30)
        self.assertEqual(resposta.status_code, 302)

        registros = tracking_service.listar_historico(uid)
        self.assertEqual(len(registros), 1)
        registro = registros[0]
        self.assertEqual(set(registro), {'historico_id', 'user_id', 'peso', 'altura', 'imc', 'classificacao_imc',
                                         'percentual_gordura', 'classificacao_gordura', 'periodicidade', 'url_foto',
                                         'observacoes', 'data_registro'})
        self.assertRegex(registro['historico_id'], r'^hist_%s_\d{14}$' % uid)
        self.assertEqual(registro['url_foto'], 'uploads/evolucao/%s/%s.jpg' % (uid, registro['historico_id']))
        self.assertEqual((registro['peso'], registro['altura'], registro['imc']), (70.5, 1.75, 23.02))
        self.assertEqual((registro['percentual_gordura'], registro['classificacao_gordura']), (17.2, 'Fitness'))
        self.assertEqual(registro['classificacao_imc'], 'Normal')
        caminho = os.path.join(self.pasta, uid, registro['historico_id'] + '.jpg')
        self.assertTrue(os.path.isfile(caminho))
        with open(caminho, 'rb') as arquivo:
            self.assertEqual(arquivo.read(3), b'\xff\xd8\xff')

    def test_pasta_por_usuario(self):
        a = self.usuario_logado(email='a@x.com')
        outro = app_modulo.app.test_client()
        self.cadastrar(outro, email='b@x.com')
        self.entrar(outro, email='b@x.com')
        self.medicao()
        self.medicao(outro)
        b = auth_service.buscar_por_email('b@x.com')
        self.assertEqual(len(os.listdir(os.path.join(self.pasta, a['user_id']))), 1)
        self.assertEqual(len(os.listdir(os.path.join(self.pasta, b['user_id']))), 1)
        self.assertEqual(len(tracking_service.listar_historico(a['user_id'])), 1)  # não vê o do outro

    def test_dois_registros_no_mesmo_segundo_nao_se_sobrescrevem(self):
        usuario = self.usuario_logado()
        self.medicao()
        self.medicao()
        ids = [r['historico_id'] for r in tracking_service.listar_historico(usuario['user_id'])]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(os.listdir(os.path.join(self.pasta, usuario['user_id']))), 2)

    def test_foto_e_obrigatoria(self):
        usuario = self.usuario_logado()
        resposta = self.medicao(nome=None)
        self.assertEqual(resposta.status_code, 400)
        self.assertIn('Envie a foto corporal', resposta.get_data(as_text=True))
        self.assertEqual(tracking_service.listar_historico(usuario['user_id']), [])

    def test_rejeita_extensao_e_conteudo_invalidos(self):
        usuario = self.usuario_logado()
        casos = [('foto.gif', b'GIF89a' + b'0' * 20),     # gif não é permitido
                 ('foto.txt', b'ola mundo'),
                 ('foto.jpg', b'isto nao e uma imagem')]  # extensão boa, conteúdo falso
        for nome, conteudo in casos:
            self.assertEqual(self.medicao(nome=nome, conteudo=conteudo).status_code, 400, nome)
        self.assertEqual(tracking_service.listar_historico(usuario['user_id']), [])
        self.assertFalse(os.path.exists(os.path.join(self.pasta, usuario['user_id'])) and
                         os.listdir(os.path.join(self.pasta, usuario['user_id'])))

    def test_webp_e_png_aceitos(self):
        usuario = self.usuario_logado()
        self.assertEqual(self.medicao(nome='a.webp', conteudo=b'RIFF\x00\x00\x00\x00WEBPVP8 ' + b'0' * 10).status_code, 302)
        self.assertEqual(self.medicao(nome='b.png').status_code, 302)
        extensoes = sorted(r['url_foto'].rsplit('.', 1)[1] for r in tracking_service.listar_historico(usuario['user_id']))
        self.assertEqual(extensoes, ['png', 'webp'])

    def test_dados_invalidos(self):
        usuario = self.usuario_logado()
        self.assertEqual(self.medicao(peso='abc').status_code, 400)
        self.assertEqual(self.medicao(peso='5').status_code, 400)
        self.assertEqual(self.medicao(periodicidade='anual').status_code, 400)
        self.assertEqual(tracking_service.listar_historico(usuario['user_id']), [])

    def test_falha_no_firestore_remove_a_foto(self):
        usuario = self.usuario_logado()
        original = tracking_service.criar_registro
        def quebrar(*args, **kwargs):
            raise RuntimeError('firestore fora do ar')
        tracking_service.criar_registro = quebrar
        app_modulo.app.config['PROPAGATE_EXCEPTIONS'] = False
        try:
            self.assertEqual(self.medicao().status_code, 500)
        finally:
            tracking_service.criar_registro = original
        pasta = os.path.join(self.pasta, usuario['user_id'])
        self.assertEqual(os.listdir(pasta) if os.path.exists(pasta) else [], [])


class TestPainel(Base):
    def test_dashboard_mostra_grafico_metas_e_timeline(self):
        usuario = self.usuario_logado(sexo='1', idade='25', altura='1.75')
        self.medicao(peso='74', obs='Início do acompanhamento')
        self.medicao(peso='70.5', obs='Medição em jejum pela manhã')
        self.cliente.post('/metas', data={'titulo': 'Atingir 18% de gordura corporal', 'tipo': 'gordura', 'valor_alvo': '18'})
        html = self.cliente.get('/dashboard').get_data(as_text=True)
        self.assertIn('id="dados-grafico"', html)
        self.assertIn('Atingir 18% de gordura corporal', html)
        self.assertIn('Início do acompanhamento', html)
        self.assertIn('/static/uploads/evolucao/%s/' % usuario['user_id'], html)
        self.assertIn("onerror=", html)
        self.assertIn('Bloco 1', html), self.assertIn('Bloco 2', html), self.assertIn('Bloco 3', html)
        self.assertIn('chart.js', html)

    def test_metas_crud_e_isolamento(self):
        usuario = self.usuario_logado(email='a@x.com')
        r = self.cliente.post('/metas', data={'titulo': 'Chegar a 69 kg', 'tipo': 'peso', 'valor_alvo': '69', 'prazo': '2027-02-01'})
        self.assertEqual(r.status_code, 302)
        meta = tracking_service.listar_metas(usuario['user_id'])[0]
        self.assertEqual((meta['titulo'], meta['tipo'], meta['valor_alvo'], meta['prazo'], meta['concluida']),
                         ('Chegar a 69 kg', 'peso', 69.0, '2027-02-01', False))

        self.cliente.post('/metas/%s/alternar' % meta['meta_id'])
        self.assertTrue(tracking_service.listar_metas(usuario['user_id'])[0]['concluida'])

        invasor = app_modulo.app.test_client()
        self.cadastrar(invasor, email='b@x.com')
        self.entrar(invasor, email='b@x.com')
        invasor.post('/metas/%s/alternar' % meta['meta_id'])
        invasor.post('/metas/%s/excluir' % meta['meta_id'])
        self.assertEqual(len(tracking_service.listar_metas(usuario['user_id'])), 1)   # outro usuário não mexe
        self.assertTrue(tracking_service.listar_metas(usuario['user_id'])[0]['concluida'])

        self.cliente.post('/metas/%s/excluir' % meta['meta_id'])
        self.assertEqual(tracking_service.listar_metas(usuario['user_id']), [])

    def test_meta_invalida(self):
        usuario = self.usuario_logado()
        for dados in ({'titulo': 'ab', 'tipo': 'peso', 'valor_alvo': '70'},
                      {'titulo': 'Meta boa', 'tipo': 'altura', 'valor_alvo': '70'},
                      {'titulo': 'Meta boa', 'tipo': 'peso', 'valor_alvo': 'x'},
                      {'titulo': 'Meta boa', 'tipo': 'gordura', 'valor_alvo': '150'},
                      {'titulo': 'Meta boa', 'tipo': 'peso', 'valor_alvo': '70', 'prazo': '32/13/2026'}):
            self.cliente.post('/metas', data=dados)
        self.assertEqual(tracking_service.listar_metas(usuario['user_id']), [])

    def test_dados_do_grafico(self):
        usuario = self.usuario_logado()
        self.medicao(peso='70', periodicidade='semanal')
        self.cliente.post('/metas', data={'titulo': 'Meta A', 'tipo': 'peso', 'valor_alvo': '65'})
        self.cliente.post('/metas', data={'titulo': 'Meta B', 'tipo': 'peso', 'valor_alvo': '60'})
        concluida = tracking_service.listar_metas(usuario['user_id'])[1]
        self.cliente.post('/metas/%s/alternar' % concluida['meta_id'])
        dados = tracking_service.montar_dados_grafico(tracking_service.listar_historico(usuario['user_id']),
                                                      tracking_service.listar_metas(usuario['user_id']))
        self.assertEqual([m['titulo'] for m in dados['metas']], ['Meta A'])   # só as ativas
        self.assertEqual(dados['registros'][0]['periodicidade'], 'semanal')


class TestPerfil(Base):
    def test_editar_dados_e_senha(self):
        usuario = self.usuario_logado()
        hash_antigo = usuario['senha_hash']
        resposta = self.cliente.post('/perfil', data={'nome': 'Ana Maria', 'idade': '26', 'sexo': '0', 'altura': '168',
                                                      'nova_senha': 'NovaSenha99'})
        self.assertEqual(resposta.status_code, 302)
        novo = auth_service.buscar_por_id(usuario['user_id'])
        self.assertEqual((novo['nome'], novo['idade'], novo['altura']), ('Ana Maria', 26, 1.68))
        self.assertNotEqual(novo['senha_hash'], hash_antigo)
        self.assertEqual(novo['email'], 'ana@exemplo.com')
        self.assertEqual(novo['data_cadastro'], usuario['data_cadastro'])
        with self.cliente.session_transaction() as sessao:
            self.assertEqual(sessao['nome'], 'Ana Maria')
        outro = app_modulo.app.test_client()
        self.assertEqual(self.entrar(outro, senha='NovaSenha99').status_code, 302)

    def test_sem_nova_senha_mantem_hash(self):
        usuario = self.usuario_logado()
        self.cliente.post('/perfil', data={'nome': 'Ana', 'idade': '25', 'sexo': '0', 'altura': '1.65', 'nova_senha': ''})
        self.assertEqual(auth_service.buscar_por_id(usuario['user_id'])['senha_hash'], usuario['senha_hash'])

    def test_perfil_invalido(self):
        self.usuario_logado()
        self.assertEqual(self.cliente.post('/perfil', data={'nome': 'Ana', 'idade': '0', 'sexo': '0', 'altura': '1.65'}).status_code, 400)
        self.assertEqual(self.cliente.post('/perfil', data={'nome': 'Ana', 'idade': '25', 'sexo': '0', 'altura': '1.65',
                                                            'nova_senha': 'curta'}).status_code, 400)

    def test_desativar_conta_soft_delete(self):
        usuario = self.usuario_logado()
        resposta = self.cliente.post('/perfil/desativar')
        self.assertEqual(resposta.status_code, 302)
        self.assertIn('/login', resposta.headers['Location'])
        guardado = auth_service.buscar_por_id(usuario['user_id'])
        self.assertIsNotNone(guardado)           # o documento continua no Firestore
        self.assertFalse(guardado['ativo'])
        with self.cliente.session_transaction() as sessao:
            self.assertEqual(dict(sessao).get('user_id'), None)
        self.assertEqual(self.cliente.get('/dashboard').status_code, 401)
        self.assertIn('desativada', self.entrar(app_modulo.app.test_client()).get_data(as_text=True))


class TestAdmin(Base):
    def entrar_admin(self):
        self.cliente.get('/')
        self.entrar(email='admin@portal.com', senha='Admin1234')

    def test_painel_indicadores_e_tabela(self):
        self.cadastrar(email='ana@exemplo.com')
        self.entrar_admin()
        html = self.cliente.get('/admin/dashboard').get_data(as_text=True)
        self.assertIn('ana@exemplo.com', html)
        self.assertIn('Registros de medidas', html)
        self.assertNotIn('pbkdf2', html)

    def test_alterar_perfil_e_ativar_desativar(self):
        self.cadastrar(email='ana@exemplo.com')
        ana = auth_service.buscar_por_email('ana@exemplo.com')
        self.entrar_admin()
        self.cliente.post('/admin/usuario/%s/role' % ana['user_id'], data={'role': 'admin'})
        self.assertEqual(auth_service.buscar_por_id(ana['user_id'])['role'], 'admin')
        self.cliente.post('/admin/usuario/%s/role' % ana['user_id'], data={'role': 'user'})
        self.assertEqual(auth_service.buscar_por_id(ana['user_id'])['role'], 'user')
        self.cliente.post('/admin/usuario/%s/ativo' % ana['user_id'], data={'ativo': '0'})
        self.assertFalse(auth_service.buscar_por_id(ana['user_id'])['ativo'])
        self.cliente.post('/admin/usuario/%s/ativo' % ana['user_id'], data={'ativo': '1'})
        self.assertTrue(auth_service.buscar_por_id(ana['user_id'])['ativo'])
        self.assertEqual(self.cliente.post('/admin/usuario/%s/role' % ana['user_id'], data={'role': 'root'}).status_code, 302)
        self.assertEqual(auth_service.buscar_por_id(ana['user_id'])['role'], 'user')

    def test_usuario_comum_nao_altera_nada(self):
        self.cadastrar(email='ana@exemplo.com')
        ana = self.usuario_logado(email='b@x.com')
        r = self.cliente.post('/admin/usuario/%s/role' % auth_service.buscar_por_email('ana@exemplo.com')['user_id'],
                              data={'role': 'admin'})
        self.assertEqual(r.status_code, 403)

    def test_ultimo_admin_protegido(self):
        self.entrar_admin()
        self.cliente.post('/admin/usuario/usr-admin/ativo', data={'ativo': '0'})
        self.assertTrue(auth_service.buscar_por_id('usr-admin')['ativo'])
        self.cliente.post('/admin/usuario/usr-admin/role', data={'role': 'user'})
        self.assertEqual(auth_service.buscar_por_id('usr-admin')['role'], 'admin')

    def test_admin_cria_usuario_com_role(self):
        self.entrar_admin()
        resposta = self.cliente.post('/admin/usuario/novo', data={
            'nome': 'Novo Admin', 'email': 'novo@x.com', 'idade': '40', 'sexo': '1', 'altura': '1.8',
            'senha': 'Senha1234', 'confirmar_senha': 'Senha1234', 'role': 'admin'})
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(auth_service.buscar_por_email('novo@x.com')['role'], 'admin')


class TestSaudacao(Base):
    def test_saudacao_por_horario_de_brasilia(self):
        from datetime import datetime
        from utils.formatacao import saudacao
        self.assertEqual(saudacao(datetime(2026, 1, 1, 5)), 'Bom dia')
        self.assertEqual(saudacao(datetime(2026, 1, 1, 12)), 'Boa tarde')
        self.assertEqual(saudacao(datetime(2026, 1, 1, 18)), 'Boa noite')
        self.assertEqual(saudacao(datetime(2026, 1, 1, 3)), 'Boa noite')

    def test_header_do_visitante_nao_tem_saudacao(self):
        html = self.cliente.get('/').get_data(as_text=True)
        self.assertNotIn('class="saudacao"', html)

    def test_bem_vindo_de_volta_so_na_primeira_pagina_depois_do_login(self):
        self.cadastrar(nome='Ana Souza')
        resposta = self.entrar()
        self.assertIn('boas_vindas=1', resposta.headers.get('Set-Cookie', ''))
        primeira = self.cliente.get('/dashboard').get_data(as_text=True)
        self.assertIn('Bem-vindo de volta!', primeira)
        self.assertIn('<strong>Ana</strong>', primeira)
        segunda = self.cliente.get('/dashboard').get_data(as_text=True)
        self.assertNotIn('Bem-vindo de volta!', segunda)
        self.assertRegex(segunda, r'(Bom dia|Boa tarde|Boa noite),\s*<strong>Ana</strong>')

    def test_admin_ve_saudacao_com_admin(self):
        self.cliente.post('/login', data={'email': 'admin@portal.com', 'senha': 'Admin1234'})
        html = self.cliente.get('/admin/dashboard').get_data(as_text=True)
        self.assertIn('<strong>Admin</strong>', html)

    def test_sessao_continua_so_com_os_quatro_campos(self):
        self.cadastrar()
        self.entrar()
        with self.cliente.session_transaction() as sessao:
            self.assertEqual(set(sessao), {'user_id', 'nome', 'email', 'role'})


class TestFirebaseConfig(unittest.TestCase):
    def test_sem_credenciais_levanta_erro_amigavel(self):
        firebase_config.definir_cliente(None)
        os.environ.pop('FIREBASE_CREDENTIALS_JSON', None)
        settings_path = settings.FIREBASE_CREDENTIALS_PATH
        settings.FIREBASE_CREDENTIALS_PATH = '/caminho/que/nao/existe.json'
        try:
            with self.assertRaises(firebase_config.FirebaseNaoConfigurado):
                firebase_config.get_db()
        finally:
            settings.FIREBASE_CREDENTIALS_PATH = settings_path

    def test_pagina_503_quando_firebase_indisponivel(self):
        firebase_config.definir_cliente(None)
        app_modulo._admin_verificado = False
        settings_path = settings.FIREBASE_CREDENTIALS_PATH
        settings.FIREBASE_CREDENTIALS_PATH = '/caminho/que/nao/existe.json'
        try:
            cliente = app_modulo.app.test_client()
            self.assertEqual(cliente.get('/').status_code, 200)            # páginas sem banco continuam no ar
            resposta = cliente.get('/login')
            self.assertEqual(resposta.status_code, 200)                    # GET /login não consulta o banco
            self.assertEqual(cliente.post('/login', data={'email': 'a@x.com', 'senha': 'x'}).status_code, 503)
        finally:
            settings.FIREBASE_CREDENTIALS_PATH = settings_path


if __name__ == '__main__':
    unittest.main()