"""Regras de saúde: IMC, peso ideal, percentual de gordura (Deurenberg) e progresso das metas."""
from utils.formatacao import num

# Faixas de gordura por sexo (1 = homem, 0 = mulher): (limite superior, classe, rótulo)
FAIXAS_GORDURA = {
    1: [(6, 'essencial', 'Essencial'), (14, 'atletico', 'Atlético'),
        (18, 'fitness', 'Fitness'), (25, 'aceitavel', 'Aceitável')],
    0: [(14, 'essencial', 'Essencial'), (21, 'atletico', 'Atlético'),
        (25, 'fitness', 'Fitness'), (32, 'aceitavel', 'Aceitável')],
}

RECOMENDACOES = {
    'essencial': [
        'Procure orientação de um profissional de saúde para avaliar esse nível de gordura.',
        'Mantenha uma alimentação com energia e nutrientes suficientes para o seu dia a dia.',
    ],
    'atletico': [
        'Mantenha a rotina de treinos e a alimentação equilibrada.',
        'Hidrate-se bem e respeite os dias de descanso.',
    ],
    'fitness': [
        'Continue praticando atividades físicas regularmente.',
        'Priorize frutas, legumes, grãos integrais e boas fontes de proteína.',
    ],
    'aceitavel': [
        'Reduza o consumo de alimentos ultraprocessados e açúcares.',
        'Aumente a frequência de atividades físicas para pelo menos 3x por semana.',
    ],
    'obesidade': [
        'Procure acompanhamento de um médico ou nutricionista.',
        'Comece com atividades leves, como caminhadas diárias, e aumente aos poucos.',
        'Reduza o consumo de alimentos ultraprocessados e açúcares.',
    ],
}

# Campo do registro de histórico usado por cada tipo de meta
CAMPO_DA_META = {'peso': 'peso', 'gordura': 'percentual_gordura'}


def validar_peso(texto):
    """Converte e valida o peso em kg (20 a 500). Levanta ValueError com mensagem amigável."""
    try:
        peso = num(texto)
    except ValueError:
        raise ValueError('O peso precisa ser um número.')
    if not 20 <= peso <= 500:
        raise ValueError('O peso deve estar entre 20 e 500 kg.')
    return peso


def calcular_imc(peso, altura):
    """IMC = peso / altura²  (peso em kg, altura em metros)."""
    return peso / (altura ** 2)


def classificar_imc(imc):
    """Classificação da OMS. Devolve (classe CSS, rótulo)."""
    if imc < 18.5:
        return 'magreza', 'Magreza'
    if imc < 25:
        return 'normal', 'Normal'
    if imc < 30:
        return 'sobrepeso', 'Sobrepeso'
    return 'obesidade', 'Obesidade'


def peso_ideal(altura):
    """Peso ideal estimado com IMC 22."""
    return 22 * altura ** 2


def limites_peso(altura):
    """Pesos que correspondem aos IMC 18,5 / 25 / 30 para a altura informada."""
    return 18.5 * altura ** 2, 25 * altura ** 2, 30 * altura ** 2


def posicao_na_regua(imc):
    """Posição (0 a 100) do marcador na régua, que vai do IMC 15 ao IMC 35."""
    return round(min(max((imc - 15) / 20 * 100, 0), 100), 1)


def calcular_gordura(imc, idade, sexo):
    """Fórmula de Deurenberg: %Gordura = 1,20×IMC + 0,23×Idade − 10,8×Sexo − 5,4 (sexo 1 = homem, 0 = mulher)."""
    return max(1.20 * imc + 0.23 * idade - 10.8 * sexo - 5.4, 0)


def classificar_gordura(gordura, sexo):
    """Essencial, Atlético, Fitness, Aceitável ou Obesidade. Devolve (classe CSS, rótulo)."""
    for limite, classe, rotulo in FAIXAS_GORDURA[1 if sexo == 1 else 0]:
        if gordura < limite:
            return classe, rotulo
    return 'obesidade', 'Obesidade'


def avaliar(peso, altura, idade, sexo):
    """Calcula todas as métricas corporais de uma medição."""
    imc = calcular_imc(peso, altura)
    gordura = calcular_gordura(imc, idade, sexo)
    imc_classe, imc_rotulo = classificar_imc(imc)
    gordura_classe, gordura_rotulo = classificar_gordura(gordura, sexo)
    limite1, limite2, limite3 = limites_peso(altura)
    return {
        'imc': imc,
        'imc_classe': imc_classe,
        'imc_rotulo': imc_rotulo,
        'gordura': gordura,
        'gordura_classe': gordura_classe,
        'gordura_rotulo': gordura_rotulo,
        'peso_ideal': peso_ideal(altura),
        'lim1': limite1,
        'lim2': limite2,
        'lim3': limite3,
        'posicao': posicao_na_regua(imc),
        'recomendacoes': RECOMENDACOES[gordura_classe],
    }


def tipo_da_meta(meta):
    """Tipo da meta ('peso' ou 'gordura'). Metas sem o campo 'tipo' são deduzidas pelo título."""
    tipo = meta.get('tipo')
    if tipo in CAMPO_DA_META:
        return tipo
    titulo = str(meta.get('titulo', '')).lower()
    return 'gordura' if ('gordura' in titulo or '%' in titulo) else 'peso'


def progresso_meta(meta, registros):
    """Percentual (0 a 100) já percorrido até o valor alvo da meta.

    Ponto de partida: último registro feito até a criação da meta (ou o primeiro registro
    do usuário, se todos forem posteriores). Valor atual: registro mais recente.
    progresso = (atual − partida) / (alvo − partida). Serve para perder ou ganhar.
    """
    campo = CAMPO_DA_META[tipo_da_meta(meta)]
    serie = sorted((r['data_registro'], r[campo]) for r in registros if r.get(campo) is not None)
    if not serie:
        return 0.0

    alvo = float(meta['valor_alvo'])
    atual = serie[-1][1]
    ate_criacao = [valor for data, valor in serie if data <= meta.get('data_criacao', '')]
    partida = ate_criacao[-1] if ate_criacao else serie[0][1]

    if partida == alvo:
        return 100.0 if atual == alvo else 0.0
    progresso = (atual - partida) / (alvo - partida) * 100
    return round(max(0.0, min(100.0, progresso)), 1)