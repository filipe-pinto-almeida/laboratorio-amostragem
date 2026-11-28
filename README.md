# Laboratório de amostragem

Simulação educativa preparada com apoio de inteligência artificial para o trabalho de Filipe Almeida, UC00598. Todos os dados são fictícios. Não houve recolha de respostas de pessoas reais.

## Experimentar

Abrir a página, manter o exemplo de 100 pessoas e comparar as três amostras com a população. Depois selecionar **Testar com 500 pessoas**: a margem calculada diminui, mas excluir utilizadores de telemóvel continua a enviesar a amostra por conveniência.

A margem apresentada é uma aproximação conservadora para amostragem aleatória simples sem reposição. O mesmo cálculo na conveniência é mostrado propositadamente como **inválido**. O erro observado é a diferença relativamente à população conhecida; não é a margem de erro.

## Como funciona

1. Python gera uma população fixa de 1000 utilizadores fictícios.
2. Escolhe uma amostra aleatória simples, uma estratificada por idade e uma por conveniência.
3. Compara percentagens, composição e erros observados.
4. Opcionalmente repete os sorteios 1000 vezes para mostrar a variação entre amostras.

O Python executa no navegador através do Pyodide 0.27.7, descarregado do jsDelivr. É necessário acesso à Internet na primeira utilização. Não existe base de dados nem envio das respostas simuladas para um servidor. O alojamento e o CDN podem receber os pedidos técnicos normais de acesso aos ficheiros.

## Executar localmente

Requer Python 3 para servir os ficheiros:

```powershell
py -m http.server 8765 --bind 127.0.0.1
```

Abrir `http://127.0.0.1:8765`. Abrir diretamente o HTML como ficheiro não permite carregar o worker de forma fiável.

## Verificar

```powershell
py -m unittest discover -s tests -v
```

O exemplo inicial reproduz os dados do trabalho: lentidão de 38,4% na população, 36% na aleatória simples, 36% na estratificada e 17% na conveniência. Os testes verificam também os CSV, a reprodução das 1000 repetições, entradas inválidas, amostras sem duplicados e as condições da margem.

`simulador.py` contém o motor da página; `CONTRACT.md` descreve a saída. `original.py` é o script original usado no trabalho. Executar esse original escreve os seus CSV e resultados na pasta onde o script está guardado; usar uma pasta separada para essa experiência.

## Fontes

- [INE — Perguntas frequentes](https://webinq.ine.pt/public/pages/faqPublic?id=QsHhr3fbAj1IWu9o5xudDsM0kHt_LvuXgPNibgNhHA8)
- [ALEA — O Inquérito Estatístico](https://homepage.ufp.pt/cmanso/ALEA/Dossier11.pdf)
- [António Duarte, IPB — Recolha de Dados](https://pages.unipb.pt/~aduarte/ecd/c020-collect.html)
- [DGE — Relatório de avaliação das AEC, 2013, p. 30](https://www.dge.mec.pt/sites/default/files/Basico/AEC/relatorio_final_aec_site.pdf)

As fontes sustentam os conceitos e métodos, não os resultados fictícios.
