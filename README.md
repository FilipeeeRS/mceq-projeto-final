# Consumo de energia de C, Rust, JavaScript e Python

Projeto Final de MCEQ 12576 (PUC-Campinas, 2º semestre de 2026).

**Vídeo da equipe (YouTube, não listado):** _[link a inserir]_

## Pergunta

Nos mesmos programas do Computer Language Benchmarks Game, a energia consumida difere entre C, Rust, JavaScript e Python?

- Modelo de blocos: energia = μ + τ(linguagem) + β(programa) + erro.
- H0: τ(C) = τ(Rust) = τ(JavaScript) = τ(Python), ou seja, dentro de cada programa nenhuma linguagem tende sistematicamente a gastar mais.
- H1 (bilateral): pelo menos um par de linguagens difere.
- Desenho **em blocos**: cada programa é um bloco e é medido nas quatro linguagens.
- VD: energia do processador inteiro (PKG) + memória (DRAM), em joules. O artigo original usa núcleos + DRAM; essa definição entra na validação e na análise de sensibilidade (E2).

O plano está em [`PROTOCOLO.md`](PROTOCOLO.md). O desenho e os testes foram escolhidos antes de rodar a análise (26/11/2026), mas o protocolo foi redigido logo depois da primeira execução e recebeu complementos datados; a cronologia completa está no próprio protocolo.

## Dados

- **Base:** Energy-Languages, do Green Software Lab (Universidade do Minho / INESC TEC): https://github.com/greensoftwarelab/Energy-Languages
- **Versão:** commit `1356528173d6bb07fb2512037c0ed8e2279ce440` (27/02/2022). Os CSVs de resultados foram adicionados em 28/08/2017 e não mudaram desde então: são as medições do artigo de 2017 (Intel Core i5-4460, Ubuntu 16.10).
- **Artigos de origem:** Pereira et al., SLE 2017 (doi:10.1145/3136014.3136031) e Science of Computer Programming 205, 2021 (doi:10.1016/j.scico.2021.102609)
- **Licença:** MIT
- **Data de acesso:** 26/11/2026
- **Leituras negativas:** 4 leituras (só em Python) são negativas. Somando o período do contador RAPL de 32 bits (2³² × 2⁻¹⁴ J = 262.144 J), elas ficam a no máximo 4% das outras execuções da mesma célula, o que indica estouro do contador. A maior execução válida gasta 15.055 J, então cada execução estoura no máximo uma vez e as leituras positivas não são afetadas por estouro. Outros erros do medidor descritos por van Kempen et al. (2025) não podem ser descartados com estes dados.
- **Validação:** com a definição de energia do artigo original (núcleos + DRAM), as medianas dos CSVs reproduzem os 12 valores da Tabela 3 de Pereira et al. (2017) com diferença máxima de 1,2% na energia e 4,1% no tempo (`resultados/validacao_tabela3_artigo.csv`). Isso confirma a procedência dos dados (são os do artigo), não a exatidão física da medição.
- **Arquivos usados:** `C/C.csv`, `Rust/Rust.csv`, `JavaScript/JavaScript.csv`, `Python/Python.csv`. Os CSVs não têm cabeçalho; pelo código do medidor (`RAPL/main.c`), as colunas são: programa; energia do processador (PKG, J); energia dos núcleos (J); GPU (J); memória (DRAM, J); tempo (ms).

O script clona a base em `dados/brutos/` (fora do controle de versão) e fixa o commit, então qualquer pessoa obtém os mesmos dados brutos.

## Como reexecutar

**Opção principal: notebook (`analise.ipynb`).** Abra no Google Colab (ou Jupyter) e rode *Executar tudo*. Ele é autossuficiente: baixa a base no commit fixo e apresenta a análise passo a passo, no roteiro das aulas:

1. Dados brutos e limpeza (regras R1 e R2)
2. Hipóteses, desenho em blocos e protocolo
3. Descrição antes de comparar: média, DP, CV, quartis, IQR e outliers (1,5·IQR); boxplot, histogramas e gráfico por programa
4. Pressupostos: Shapiro-Wilk, Q-Q dos resíduos e s_max < 2·s_min
5. Teste principal (Friedman + W de Kendall) e alternativo (ANOVA em blocos + η² parcial)
6. Pós-teste (Wilcoxon + Holm, r bisserial, razão de energia com IC 95%) e sensibilidade (teste dos sinais)
7. Relato na unidade original, análise exploratória e ameaças à validade

O notebook já vem executado, com todas as saídas e gráficos visíveis no GitHub.

**Opção alternativa: script.** `python analise.py` gera os mesmos números e figuras, mais o relatório `resultados/relatorio_estatistico.md`. Os dois foram conferidos e dão resultados idênticos.

```bash
pip install -r requirements.txt        # ou requirements-lock.txt, com as versões exatas usadas
python analise.py
```

Leva menos de um minuto. A única etapa aleatória é a permutação do Friedman, com semente fixa (2026), então os números saem sempre iguais. Versões usadas na execução publicada: Python 3.13.18, pandas 3.0.5, numpy 2.5.3, scipy 1.18.1, matplotlib 3.11.2 (`requirements-lock.txt`). A equipe também reexecutou o notebook em outro computador (VS Code, Python 3.11.5, pandas 3.1.1, numpy 2.4.6, scipy 1.17.1, matplotlib 3.11.2) e obteve os mesmos números.

## Resultados

Energia total (processador + memória), mediana das execuções válidas, em joules:

| Programa | C | Rust | JavaScript | Python |
|---|---|---|---|---|
| binary-trees | 51,1 | 60,9 | 528,9 | 2.225,2 |
| fannkuch-redux | 274,0 | 299,2 | 736,1 | 15.448,0 |
| fasta | 35,6 | 34,8 | 113,8 | 1.750,9 |
| k-nucleotide | 117,0 | 95,7 | 1.446,0 | 1.973,7 |
| mandelbrot | 45,1 | 51,2 | 307,2 | 9.397,4 |
| n-body | 84,9 | 70,0 | 142,6 | 13.131,9 |
| regex-redux | 32,6 | 62,4 | 46,2 | 232,2 |
| reverse-complement | 8,8 | 9,7 | 51,5 | 46,9 |
| spectral-norm | 24,9 | 30,6 | 98,5 | 7.719,5 |

- **Limpeza:** 500 execuções brutas; a R1 excluiu 2 leituras inválidas (Python, n-body e mandelbrot); a R2 excluiu pidigits (sem JavaScript) e thread-ring (só em C). Restaram 448 execuções em 9 programas.
- **Descrição (Aula 05):** a média fica bem acima da mediana em todas as linguagens e o CV passa de 100%: a energia é muito assimétrica, porque os programas variam em ordens de grandeza. Por isso a comparação é feita dentro de cada bloco e em escala log.
- **Pressupostos (Aula 08):** a energia bruta não é normal (Shapiro-Wilk p < 0,05 em C, Rust e JavaScript). Na ANOVA sobre log10, não se rejeitou a normalidade dos resíduos (W = 0,974, p = 0,536), mas a homocedasticidade falha (s_max/s_min = 2,98 > 2). Isso justifica o Friedman como teste principal.
- **Teste confirmatório:** Friedman χ²(3) = 21,93, p < 0,001; W de Kendall = 0,81 (concordância forte entre os programas). Postos médios: C 1,33; Rust 1,78; JavaScript 3,00; Python 3,89. O p por permutação dos postos dentro dos blocos (100.000 permutações, semente 2026) é 0,00001, o que confirma a aproximação qui-quadrado.
- **Teste alternativo:** ANOVA em blocos sobre log10(energia), F(3; 24) = 39,52, p < 0,001, η² parcial = 0,83. Aponta na mesma direção do Friedman, mas é só uma comparação complementar, porque a homocedasticidade foi violada.
- **Pós-teste (Wilcoxon + Holm):** todos os pares diferem (p ajustado = 0,023, r bisserial ≥ 0,96 em módulo), exceto **C × Rust**, sem diferença significativa (p = 0,43; Rust gasta menos em 3 dos 9 programas). Isso não prova equivalência: o IC da razão vai de 0,9 a 1,3. Os ICs são individuais (não simultâneos).
- **Na unidade original (média geométrica, IC 95%):** Rust gasta 1,1 vez a energia de C (0,9 a 1,3); JavaScript, 4,2 vezes (2,3 a 7,5); Python, 45 vezes (15 a 136).
- **E1 (análise exploratória):** energia e tempo têm associação monotônica forte (Spearman ρ = 0,99 nas 36 células; valor descritivo, porque as células se agrupam em 9 blocos). A potência mediana varia cerca de 2,2 vezes (22 W em JavaScript a 50 W em Python), bem menos que a energia (até 45 vezes). É compatível com a energia acompanhar o tempo de execução, mas correlação não prova causa.

- **E2 (sensibilidade, exploratória):** com a definição de energia do artigo original (núcleos + DRAM), a conclusão não muda: Friedman χ²(3) = 23,13, p < 0,001, W = 0,86; C × Rust de novo sem diferença (p de Holm = 0,65).
- **E3 (sensibilidade do pós-teste):** o Wilcoxon supõe diferenças simétricas; o teste dos sinais não. Com ele, C × JavaScript, C × Python e Rust × Python continuam significativos (p de Holm = 0,023), mas Rust × JavaScript e JavaScript × Python deixam de ser (p de Holm = 0,117; a ordem se inverte em 1 dos 9 programas). Essas duas diferenças dependem do pressuposto de simetria (`resultados/sensibilidade_teste_sinais.csv`).
- **Independência:** blocos e execuções são tratados como independentes (mesma máquina, mesma base). É um pressuposto, não algo demonstrado.
- **Total:** 21 testes de hipótese (8 do plano, 7 da E2 e 6 da E3), além de 5 Shapiro-Wilk de diagnóstico. A permutação é outro cálculo do p do mesmo Friedman, e a E1 é descritiva.

**Leitura:** a energia difere muito entre as linguagens, com Python e JavaScript bem acima de C e Rust, mas a ordem é praticamente a ordem do tempo de execução. O resultado vale para essas implementações, nessa máquina, nas condições de 2017 e nesses programas.

## O que o script gera

| Arquivo | Conteúdo |
|---|---|
| `dados/limpos/execucoes_validas.csv` | Uma linha por execução válida, depois das regras R1 e R2 |
| `dados/limpos/matriz_energia.csv` | Mediana da energia por programa (bloco) e linguagem |
| `resultados/tabela_descritiva.csv` | Quartis, posto médio, razão sobre C, tempo mediano e variação entre execuções |
| `resultados/sensibilidade_teste_sinais.csv` | E3: teste dos sinais + Holm nos 6 pares |
| `resultados/razoes_por_programa.csv` | Razão de energia sobre C em cada programa (base dos ICs) |
| `resultados/validacao_tabela3_artigo.csv` | Comparação das medianas com a Tabela 3 de Pereira et al. (2017) |
| `resultados/pares_wilcoxon_holm.csv` | Os 6 pares do pós-teste, com p original, p de Holm, r bisserial e razão de energia com IC 95% |
| `resultados/relatorio_estatistico.md` | **Relatório completo no roteiro de 6 passos da Aula 08** (descritiva, pressupostos, teste principal e alternativo, pós-teste, relato) |
| `resultados/descritiva_classica.csv` | Média, DP, CV, mínimo, quartis, máximo, IQR e outliers (1,5·IQR) por linguagem |
| `resultados/anova_blocos_log.csv` | Tabela da ANOVA em blocos (teste alternativo) |
| `resultados/resultados.json` | Tudo acima, mais o teste de Friedman e a análise exploratória |
| `execucao.log` | Saída completa da execução |
| `figuras/fig1_energia_por_programa.png` / `.pdf` | Energia por programa e linguagem (escala log) |
| `figuras/fig2_boxplot_linguagens.png` / `.pdf` | Boxplot da energia por linguagem (escala log) |
| `figuras/fig3_diagnostico.png` | Histograma por linguagem e Q-Q dos resíduos da ANOVA |

## Estrutura

```
analise.py          script equivalente (dados brutos -> números, figuras e relatório)
analise.ipynb       notebook autossuficiente, passo a passo (principal)
PROTOCOLO.md        protocolo de 1 página
ROTEIRO_VIDEO.md    divisão do vídeo entre os membros
requirements.txt     faixas de versão
requirements-lock.txt versões exatas da execução publicada
dados/limpos/       gerado pelo script
resultados/         gerado pelo script
figuras/            gerado pelo script
```