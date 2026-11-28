"""Simulacao educativa com dados totalmente ficticios. Python 3, biblioteca padrao.

Executar: py simulacao_amostragem.py
Nao recolhe dados pessoais, nao contacta utilizadores e nao usa a Internet.
"""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parent
SEED = 20261126
N = 1000
SAMPLE_N = 100
REPETITIONS = 1000
GROUPS = [('18-29', 300), ('30-44', 350), ('45-59', 250), ('60+', 100)]
ALLOCATION = {group: size * SAMPLE_N // N for group, size in GROUPS}
PROBABILITIES = {
    'telemovel': {'lentidao': 0.60, 'leitura': 0.45},
    'computador': {'lentidao': 0.20, 'leitura': 0.15},
}
FIELDS = ['id', 'grupo_etario', 'dispositivo', 'lentidao', 'leitura', 'ordem_disponibilidade']


def save_csv(name, records, fields):
    with (ROOT / name).open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter=';')
        writer.writeheader()
        writer.writerows(records)


def summarize(rows):
    count = len(rows)
    return {
        'n': count,
        'lentidao_n': sum(r['lentidao'] for r in rows),
        'leitura_n': sum(r['leitura'] for r in rows),
        'lentidao_pct': 100 * sum(r['lentidao'] for r in rows) / count,
        'leitura_pct': 100 * sum(r['leitura'] for r in rows) / count,
        'grupos': dict(Counter(r['grupo_etario'] for r in rows)),
        'dispositivos': dict(Counter(r['dispositivo'] for r in rows)),
    }


def run():
    rng = random.Random(SEED)
    population = []
    for group, count in GROUPS:
        for _ in range(count):
            device = 'telemovel' if rng.random() < 0.5 else 'computador'
            rule = PROBABILITIES[device]
            population.append({
                'id': f'U{len(population)+1:04d}',
                'grupo_etario': group,
                'dispositivo': device,
                'lentidao': int(rng.random() < rule['lentidao']),
                'leitura': int(rng.random() < rule['leitura']),
            })
    # Baralhar a disponibilidade evita favorecer idades devido a ordem dos IDs.
    availability = list(range(N))
    random.Random(SEED + 1).shuffle(availability)
    for order, index in enumerate(availability, 1):
        population[index]['ordem_disponibilidade'] = order
    group_indices = {g: [i for i, r in enumerate(population) if r['grupo_etario'] == g] for g, _ in GROUPS}

    def stratified(rng):
        result = []
        for group, _ in GROUPS:
            result.extend(rng.sample(group_indices[group], ALLOCATION[group]))
        return result

    selections = {
        'aleatoria_simples': random.Random(SEED + 2).sample(range(N), SAMPLE_N),
        'estratificada_idade': stratified(random.Random(SEED + 3)),
        'conveniencia': [i for i in availability if population[i]['dispositivo'] == 'computador'][:SAMPLE_N],
    }
    baseline = summarize(population)
    samples = {}
    for name, indices in selections.items():
        assert len(indices) == len(set(indices)) == SAMPLE_N
        records = [population[i] for i in indices]
        samples[name] = summarize(records)
        samples[name]['erro_lentidao_pp'] = samples[name]['lentidao_pct'] - baseline['lentidao_pct']
        samples[name]['erro_leitura_pp'] = samples[name]['leitura_pct'] - baseline['leitura_pct']
        save_csv(f'amostra_{name}.csv', records, FIELDS)

    repetition_rows = []
    streams = {'aleatoria_simples': random.Random(SEED + 10), 'estratificada_idade': random.Random(SEED + 11)}
    for name, stream in streams.items():
        for repetition in range(1, REPETITIONS + 1):
            indices = stream.sample(range(N), SAMPLE_N) if name == 'aleatoria_simples' else stratified(stream)
            assert len(indices) == len(set(indices)) == SAMPLE_N
            sample = summarize([population[i] for i in indices])
            repetition_rows.append({
                'tecnica': name, 'repeticao': repetition,
                'n': SAMPLE_N, 'lentidao_n': sample['lentidao_n'],
                'lentidao_pct': sample['lentidao_pct'],
                'erro_lentidao_pp': round(sample['lentidao_pct'] - baseline['lentidao_pct'], 10),
            })
    repeats = {}
    for name in streams:
        rows = [r for r in repetition_rows if r['tecnica'] == name]
        values = [r['lentidao_pct'] for r in rows]
        errors = [r['erro_lentidao_pp'] for r in rows]
        repeats[name] = {
            'repeticoes': len(rows),
            'media_pct': statistics.mean(values),
            'erro_medio_pp': statistics.mean(errors),
            'erro_absoluto_medio_pp': statistics.mean(abs(e) for e in errors),
            'min_pct': min(values), 'max_pct': max(values),
            'desvio_padrao_pct': statistics.stdev(values),
        }
    result = {
        'natureza': 'Simulacao educativa controlada, dados inteiramente ficticios; nao e um inquerito real nem um ensaio controlado.',
        'data_execucao': '2026-11-26', 'python': sys.version.split()[0],
        'semente_base': SEED, 'n_populacao': N, 'n_amostra': SAMPLE_N,
        'grupos_planeados': dict(GROUPS), 'alocacao_estratificada': ALLOCATION,
        'regras_artificiais': PROBABILITIES,
        'regra_dispositivo': 'probabilidade 0.5 para telemovel, independente do grupo etario',
        'populacao': baseline,
        'populacao_por_dispositivo': {d: summarize([r for r in population if r['dispositivo'] == d]) for d in PROBABILITIES},
        'populacao_por_idade': {g: summarize([r for r in population if r['grupo_etario'] == g]) for g, _ in GROUPS},
        'amostras': samples, 'repeticoes': repeats,
        'regras_comparacao': [
            'Mesma populacao fixa e mesma dimensao de amostra em todas as tecnicas.',
            'Sem repeticao de utilizadores dentro de cada amostra.',
            'Resposta completa: nao foi simulada falta de resposta.',
            'Conveniência: primeiros 100 utilizadores disponiveis de computador; amostra fixa, nao repetida.',
            'As 1000 repeticoes aplicam-se apenas as duas tecnicas probabilisticas.',
            'A idade nao determina as probabilidades de queixa.',
            'O erro observado nao e uma margem de erro nem um intervalo de confianca.',
        ],
    }
    assert len(population) == len({r['id'] for r in population}) == N
    assert baseline['grupos'] == dict(GROUPS)
    assert samples['estratificada_idade']['grupos'] == ALLOCATION
    assert samples['conveniencia']['dispositivos'] == {'computador': SAMPLE_N}
    assert sum(ALLOCATION.values()) == SAMPLE_N
    save_csv('populacao_simulada.csv', population, FIELDS)
    save_csv('repeticoes.csv', repetition_rows, ['tecnica','repeticao','n','lentidao_n','lentidao_pct','erro_lentidao_pp'])
    (ROOT / 'resultados.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    names = ['populacao_simulada.csv','amostra_aleatoria_simples.csv','amostra_estratificada_idade.csv','amostra_conveniencia.csv','repeticoes.csv','resultados.json']
    hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}
    (ROOT / 'manifesto_sha256.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    run()
