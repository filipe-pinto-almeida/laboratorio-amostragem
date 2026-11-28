"""Simulador educativo de amostragem: dados inteiramente fictícios.

Motor Python 3 de biblioteca padrão, preparado para CPython/Pyodide.
Não lê/escreve ficheiros, não usa a rede e não recolhe dados pessoais.
O chamador decide como apresentar e guardar as strings de exportação.
"""

from collections import Counter
import csv
import io
import json
import math
import random
from statistics import NormalDist, mean, stdev


POPULATION_N = 1000
POPULATION_SEED = 20261126
GROUPS = (("18-29", 300), ("30-44", 350), ("45-59", 250), ("60+", 100))
PROBABILITIES = {
    "telemovel": {"lentidao": 0.60, "leitura": 0.45},
    "computador": {"lentidao": 0.20, "leitura": 0.15},
}
RECORD_FIELDS = (
    "id", "grupo_etario", "dispositivo", "lentidao", "leitura",
    "ordem_disponibilidade", "natureza_dados",
)
REPETITION_FIELDS = (
    "tecnica", "repeticao", "n", "lentidao_n", "lentidao_pct",
    "erro_lentidao_pp", "natureza_dados",
)
NATURE = "Dados inteiramente fictícios — simulação educativa controlada; não é um inquérito real."
ASSUMPTIONS = [
    "Margem aproximada e conservadora para uma proporção, com p=0,5.",
    "Aplicável à amostragem aleatória simples sem reposição, nesta população finita.",
    "A aproximação normal não garante cobertura exata em todas as situações.",
    "A simulação assume resposta completa e medição sem erro.",
    "A margem não inclui enviesamento de seleção, falta de resposta ou erros de medição.",
    "Não foi calculada uma margem própria para a amostragem estratificada.",
]


def _validate(sample_n, seed, confidence, repetitions):
    # bool é subclasse de int: type(... ) is int impede aceitar True como 1.
    if type(sample_n) is not int or not 20 <= sample_n <= 500 or sample_n % 20:
        raise ValueError("A dimensão da amostra tem de ser um inteiro de 20 a 500, em passos de 20.")
    if type(seed) is not int or not 0 <= seed <= 99999999:
        raise ValueError("A semente tem de ser um inteiro entre 0 e 99999999.")
    if type(confidence) is not int or confidence not in (90, 95, 99):
        raise ValueError("O nível de confiança tem de ser 90, 95 ou 99.")
    if type(repetitions) is not int or repetitions not in (0, 1000):
        raise ValueError("As repetições têm de ser 0 ou 1000.")


def _build_population():
    """Conserva a ordem exata dos sorteios do script original de 26/11/2026."""
    rng = random.Random(POPULATION_SEED)
    population = []
    for group, count in GROUPS:
        for _ in range(count):
            device = "telemovel" if rng.random() < 0.5 else "computador"
            rule = PROBABILITIES[device]
            population.append({
                "id": f"U{len(population) + 1:04d}",
                "grupo_etario": group,
                "dispositivo": device,
                "lentidao": int(rng.random() < rule["lentidao"]),
                "leitura": int(rng.random() < rule["leitura"]),
            })
    availability = list(range(POPULATION_N))
    random.Random(POPULATION_SEED + 1).shuffle(availability)
    for order, index in enumerate(availability, 1):
        population[index]["ordem_disponibilidade"] = order
    return population, availability


def _summarize(rows):
    count = len(rows)
    slow = sum(row["lentidao"] for row in rows)
    reading = sum(row["leitura"] for row in rows)
    return {
        "n": count,
        "lentidao_n": slow,
        "leitura_n": reading,
        "lentidao_pct": 100 * slow / count,
        "leitura_pct": 100 * reading / count,
        "grupos": dict(Counter(row["grupo_etario"] for row in rows)),
        "dispositivos": dict(Counter(row["dispositivo"] for row in rows)),
    }


def _csv_string(records, fields):
    # BOM permite abrir acentos no Excel; ponto e vírgula facilita a importação em PT.
    output = io.StringIO(newline="")
    output.write("\ufeff")
    writer = csv.DictWriter(output, fieldnames=fields, delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    for record in records:
        writer.writerow({**record, "natureza_dados": "FICTÍCIOS — simulação educativa"})
    return output.getvalue()


def _interval(estimate_pct, margin_pp, population_pct, valid):
    lower = max(0.0, estimate_pct - margin_pp)
    upper = min(100.0, estimate_pct + margin_pp)
    return {
        "lower": lower,
        "upper": upper,
        "contains": lower <= population_pct <= upper,
        "valid": valid,
    }


def run_simulation(sample_n=100, seed=20261126, confidence=95, repetitions=0):
    """Devolve um dict JSON serializável. Ver CONTRACT.md para unidades e significado."""
    _validate(sample_n, seed, confidence, repetitions)
    population, availability = _build_population()
    baseline = _summarize(population)
    # Passos de 20 garantem alocação proporcional inteira: 6/7/5/2 por cada 20.
    allocation = {group: size * sample_n // POPULATION_N for group, size in GROUPS}
    group_indices = {
        group: [i for i, row in enumerate(population) if row["grupo_etario"] == group]
        for group, _ in GROUPS
    }

    def stratified(rng):
        indices = []
        for group, _ in GROUPS:
            indices.extend(rng.sample(group_indices[group], allocation[group]))
        return indices

    eligible = [i for i in availability if population[i]["dispositivo"] == "computador"]
    if len(eligible) < sample_n:
        raise ValueError("Não existem utilizadores de computador suficientes para esta amostra.")
    selections = {
        "aleatoria_simples": random.Random(seed + 2).sample(range(POPULATION_N), sample_n),
        "estratificada_idade": stratified(random.Random(seed + 3)),
        "conveniencia": eligible[:sample_n],
    }
    samples = {}
    sample_records = {}
    for method, indices in selections.items():
        rows = [population[i] for i in indices]
        sample_records[method] = rows
        summary = _summarize(rows)
        summary["erro_lentidao_pp"] = summary["lentidao_pct"] - baseline["lentidao_pct"]
        summary["erro_leitura_pp"] = summary["leitura_pct"] - baseline["leitura_pct"]
        summary["ids"] = [row["id"] for row in rows]
        samples[method] = summary

    z = NormalDist().inv_cdf((1 + confidence / 100) / 2)
    margin_pp = 100 * z * 0.5 / math.sqrt(sample_n) * math.sqrt(
        (POPULATION_N - sample_n) / (POPULATION_N - 1)
    )
    margin = {
        "confidence": confidence,
        "z": z,
        "margin_pp": margin_pp,
        "variable": "lentidao",
        "formula": "100 × z × √(0,25/n) × √((N−n)/(N−1))",
        "srs": _interval(samples["aleatoria_simples"]["lentidao_pct"], margin_pp,
                         baseline["lentidao_pct"], True),
        "convenience_invalid": _interval(samples["conveniencia"]["lentidao_pct"], margin_pp,
                                         baseline["lentidao_pct"], False),
        "assumptions": list(ASSUMPTIONS),
        "invalid_reason": (
            "Aplicação incorreta da fórmula: este intervalo não é válido para representar toda a população. "
            "A seleção por conveniência exclui todos os utilizadores de telemóvel. "
            "A invalidade mantém-se mesmo que o intervalo contenha o valor da população."
        ),
    }

    repetition_results = {}
    repetition_rows = []
    if repetitions:
        streams = {
            "aleatoria_simples": random.Random(seed + 10),
            "estratificada_idade": random.Random(seed + 11),
        }
        for method, stream in streams.items():
            values, errors = [], []
            covered = 0
            for repetition in range(1, repetitions + 1):
                indices = (stream.sample(range(POPULATION_N), sample_n)
                           if method == "aleatoria_simples" else stratified(stream))
                slow = sum(population[i]["lentidao"] for i in indices)
                value = 100 * slow / sample_n
                error = round(value - baseline["lentidao_pct"], 10)
                values.append(value)
                errors.append(error)
                if method == "aleatoria_simples":
                    covered += _interval(value, margin_pp, baseline["lentidao_pct"], True)["contains"]
                repetition_rows.append({
                    "tecnica": method, "repeticao": repetition, "n": sample_n,
                    "lentidao_n": slow, "lentidao_pct": value, "erro_lentidao_pp": error,
                })
            repetition_results[method] = {
                "count": repetitions,
                "mean_pct": mean(values),
                "mean_error_pp": mean(errors),
                "mae_pp": mean(abs(error) for error in errors),
                "min_pct": min(values),
                "max_pct": max(values),
                "sd_pp": stdev(values),
                "estimates_pct": values,
                "coverage": covered / repetitions if method == "aleatoria_simples" else None,
                "coverage_count": covered if method == "aleatoria_simples" else None,
            }

    config = {
        "population_n": POPULATION_N,
        "population_seed": POPULATION_SEED,
        "sample_n": sample_n,
        "seed": seed,
        "confidence": confidence,
        "repetitions": repetitions,
    }
    metadata = {
        "schema_version": 1,
        "nature": NATURE,
        "config": config,
        "allocation": allocation,
        "artificial_probabilities": PROBABILITIES,
        "device_rule": "Probabilidade de telemóvel 0,5, independente do grupo etário.",
        "streams": {"availability": POPULATION_SEED + 1, "aleatoria_simples": seed + 2,
                    "estratificada_idade": seed + 3, "repetitions_srs": seed + 10,
                    "repetitions_stratified": seed + 11},
        "assumptions": list(ASSUMPTIONS),
        "units": {"pct": "percentagem, 0 a 100", "pp": "pontos percentuais", "coverage": "fração, 0 a 1"},
        "selection_rule": "Sem reposição; conveniência = primeiros n computadores por ordem de disponibilidade fixa.",
    }
    exports = {
        "population_csv": _csv_string(population, RECORD_FIELDS),
        **{f"sample_{method}_csv": _csv_string(rows, RECORD_FIELDS)
           for method, rows in sample_records.items()},
        "repetitions_csv": _csv_string(repetition_rows, REPETITION_FIELDS),
        "metadata_json": json.dumps(metadata, ensure_ascii=False, indent=2),
    }
    return {
        "schema_version": 1,
        "nature": NATURE,
        "config": config,
        "population": baseline,
        "population_by_device": {
            device: _summarize([row for row in population if row["dispositivo"] == device])
            for device in PROBABILITIES
        },
        "allocation": allocation,
        "samples": samples,
        "sample_preview": {
            method: [
                {field: row[field] for field in ("id", "grupo_etario", "dispositivo", "lentidao", "leitura")}
                for row in rows[:12]
            ]
            for method, rows in sample_records.items()
        },
        "margin": margin,
        "repetitions": repetition_results,
        "exports": exports,
    }
