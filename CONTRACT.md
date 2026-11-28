# Contrato do motor Python

`simulador.py` usa apenas a biblioteca padrão Python. Não acede ao disco nem à rede.
O frontend carrega este ficheiro no Pyodide 0.27.7 e chama:

```python
run_simulation(sample_n=100, seed=20261126, confidence=95, repetitions=0)
```

O resultado é um `dict` serializável com `json.dumps`. Entradas inválidas lançam
`ValueError` com mensagem em português. Todos os argumentos exigem `int` exato:
strings, floats, valores vazios e booleanos são rejeitados.

| Entrada | Valores aceites |
| --- | --- |
| `sample_n` | 20 a 500, em passos de **20** |
| `seed` | 0 a 99 999 999 |
| `confidence` | 90, 95 ou 99 |
| `repetitions` | 0 ou 1000 |

## População, sorteios e alocação

A população é sempre a mesma: N=1000, semente **20261126**. Alterar `seed` muda
apenas os sorteios das amostras e das repetições. Os 4 grupos, na ordem original,
são `18-29` (300), `30-44` (350), `45-59` (250) e `60+` (100).

A geração replica exatamente a sequência do script original: sorteio do
dispositivo com P(telemóvel)=0,5, seguido de lentidão e leitura. As probabilidades
artificiais para telemóvel são 0,60 e 0,45; para computador, 0,20 e 0,15. Estas
regras não dependem da idade e não são dados reais sobre utilizadores.

A ordem de disponibilidade usa semente fixa 20261127. A amostra de conveniência
contém os primeiros `n` utilizadores de computador nessa ordem (existem 524).
Não depende da semente de seleção e não é repetida como experiência aleatória.

Aleatória simples: `Random(seed+2).sample(range(1000), n)`. Estratificada:
`Random(seed+3)`, percorrendo os grupos na ordem acima. Sem reposição.

Os passos de 20 garantem alocação proporcional **exata**: para cada 20 pessoas,
selecionam-se 6/7/5/2 nos quatro grupos. Não há arredondamento nem maiores restos.
Consequentemente, a percentagem bruta da amostra estratificada equivale à
estimativa ponderada pelos pesos populacionais dos grupos.

## Resultado

```text
schema_version: 1
nature: aviso de dados fictícios
config: {population_n, population_seed, sample_n, seed, confidence, repetitions}
population: Summary
population_by_device: {telemovel: Summary, computador: Summary}
allocation: {"18-29": int, "30-44": int, "45-59": int, "60+": int}
samples:
  aleatoria_simples: SampleSummary
  estratificada_idade: SampleSummary
  conveniencia: SampleSummary
sample_preview: {aleatoria_simples: [Record], estratificada_idade: [Record], conveniencia: [Record]}
margin: Margin
repetitions: {} ou {aleatoria_simples: Repeated, estratificada_idade: Repeated}
exports: Exports
```

`Summary` contém `n`, `lentidao_n`, `leitura_n`, `lentidao_pct`, `leitura_pct`,
`grupos` (contagens por idade) e `dispositivos` (contagens por dispositivo).
Uma categoria com zero pessoas pode estar ausente: usar `get(chave, 0)`.

`SampleSummary` acrescenta `erro_lentidao_pp`, `erro_leitura_pp` (amostra menos
população, sinal preservado) e `ids` na ordem de seleção. Percentagens estão em
**0–100**. Erros e margem estão em **pontos percentuais**. Não arredondar antes de
calcular; arredondar apenas para apresentação.

`sample_preview` contém as **primeiras 12 respostas fictícias** de cada amostra,
na mesma ordem de `samples[metodo].ids` e do CSV completo. Cada `Record` tem
`id`, `grupo_etario`, `dispositivo`, `lentidao` e `leitura`. As respostas são
inteiros `0` (Não) ou `1` (Sim); o dispositivo é `telemovel` ou `computador`.
Esta prévia não é uma nova amostra: todos os cálculos continuam a usar as `n`
pessoas selecionadas. A UI deve indicar que mostra apenas 12 das `n` respostas.
Na estratificada, os registos estão agrupados pela ordem dos grupos etários;
as primeiras linhas podem, por isso, pertencer todas ao mesmo grupo.

### Margem e intervalo

`Margin` contém `confidence`, `z`, `margin_pp`, `variable: "lentidao"`, `formula`,
`srs`, `convenience_invalid`, `assumptions` (lista) e `invalid_reason` (texto).

`z = NormalDist().inv_cdf((1 + confidence/100)/2)`; para 95%, z≈1,9599639845.

```text
E = 100 × z × √(0,25/n) × √((N−n)/(N−1))
```

É uma margem **aproximada e conservadora** para uma proporção em amostragem
aleatória simples sem reposição, com correção de população finita. Assume
resposta completa e medição sem erro. Não corrige enviesamento de seleção nem
assegura cobertura exata de 95% em todos os casos.

Cada intervalo tem `{lower, upper, contains, valid}`. `lower` e `upper` estão em
percentagem, limitados a [0,100]. `margin_pp` conserva o valor completo, sem corte.
`contains` compara limites inclusivos com os 38,4% de lentidão da população.

- `srs.valid` é `true`, sob as condições aproximadas acima.
- `convenience_invalid.valid` é **sempre false**. A mesma fórmula é aplicada
  deliberadamente de forma incorreta, exclusivamente para mostrar o erro de
  generalizar uma amostra de computadores a toda a população. O frontend tem de
  mostrar permanentemente que este intervalo é inválido. Um `contains: true`
  não valida a técnica. Uma falha isolada também não é a causa da invalidade.
- **Não existe intervalo da estratificada**: não foi implementada a sua variância
  própria. Não reutilizar a margem da aleatória simples para esta técnica.

### Repetições

Quando pedidas, executam-se 1000 seleções independentes por método probabilístico,
em fluxos `Random(seed+10)` e `Random(seed+11)`, preservando as sequências originais.
Cada `Repeated` contém:

```text
count: 1000
mean_pct, mean_error_pp, mae_pp, min_pct, max_pct, sd_pp: números
estimates_pct: lista dos 1000 resultados de lentidão, por ordem
coverage: fração 0..1 só na aleatória simples; null na estratificada
coverage_count: inteiro 0..1000 só na aleatória simples; null na estratificada
```

`sd_pp` usa o desvio-padrão amostral (denominador 999). `coverage` é a proporção
observada de intervalos aproximados da aleatória simples que incluem a população
fixa. Não é uma garantia para uma amostra concreta nem tem de coincidir exatamente
com o nível de confiança escolhido. Não há cobertura calculada para conveniência.

### Exportações

`Exports` contém strings prontas para descarregar:

- `population_csv`
- `sample_aleatoria_simples_csv`
- `sample_estratificada_idade_csv`
- `sample_conveniencia_csv`
- `repetitions_csv` (apenas cabeçalho quando `repetitions=0`)
- `metadata_json`

Todos os CSV incluem BOM UTF-8 (`\ufeff`), separador `;`, CRLF e coluna
`natureza_dados` que identifica os dados como fictícios. O frontend deve preservar
o BOM, sem acrescentar outro. Os nomes sugeridos devem conter `simulado` ou
`simulacao`. `metadata_json` contém configuração, sementes, probabilidades,
unidades e pressupostos; não contém dados pessoais nem data variável de execução.

## Referência e verificação

Configuração predefinida: lentidão 38,4% na população e 36%/36%/17% nas amostras;
leitura 28,9% e 34%/31%/17%. A margem de 95% é ≈9,30157744 pp.
As 1000 repetições produzem médias 38,413%/38,396% e erros absolutos médios
3,757/3,7068 pp.

Os testes comparam todas as linhas, células e ordem dos cinco CSV contra hashes
dos CSV originais. Verificam ainda todas as dimensões aceites, validade dos
argumentos, reprodutibilidade, limites de intervalos e separação entre técnicas.

```powershell
py -m unittest discover -s tests -v
```
