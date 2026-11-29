# Relatório estatístico (gerado por analise.py)

Roteiro em 6 passos da Aula 08. Valores de energia em joules (J); cada valor é a mediana das execuções válidas de um programa (bloco).

## Passo 1 e 2: tratamentos e desenho

- k = 4 tratamentos (C, Rust, JavaScript, Python) em n = 9 blocos (programas). Cada programa recebe as quatro linguagens: **desenho em blocos**.
- H0: Med(C) = Med(Rust) = Med(JavaScript) = Med(Python).  H1 (bilateral): pelo menos um par difere.  α = 0,05.

## Passo 3: protocolo

- Teste principal: **Friedman** (blocos, não exige normalidade). Teste alternativo: **ANOVA em blocos sobre log10(energia)**. Pós-teste: Wilcoxon pareado com correção de Holm.

## Descrever antes de comparar (Aula 05)

| Linguagem | n | Média | DP | CV (%) | Mín | Q1 | Mediana | Q3 | Máx | IQR | Outliers (1,5·IQR) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C | 9 | 74,9 | 81,5 | 108,8 | 8,8 | 32,6 | 45,1 | 84,9 | 274,0 | 52,3 | 1 (fannkuch-redux) |
| Rust | 9 | 79,4 | 86,1 | 108,5 | 9,7 | 34,8 | 60,9 | 70,0 | 299,2 | 35,3 | 1 (fannkuch-redux) |
| JavaScript | 9 | 385,6 | 463,2 | 120,1 | 46,2 | 98,5 | 142,6 | 528,9 | 1.446,0 | 430,4 | 1 (k-nucleotide) |
| Python | 9 | 5.769,5 | 5.824,2 | 100,9 | 46,9 | 1.750,9 | 2.225,2 | 9.397,4 | 15.448,0 | 7.646,5 | 0 |

A média fica bem acima da mediana em todas as linguagens e o CV passa de 100%: a distribuição é assimétrica à direita, porque o tamanho dos programas varia em ordens de grandeza. Por isso a comparação é feita **dentro de cada bloco** e em escala log. Ver `figuras/fig2_boxplot_linguagens.png` e `figuras/fig3_diagnostico.png`.

## Passo 4: pressupostos e teste principal

| Pressuposto | Como verificar | Resultado |
|---|---|---|
| Independência | Pressuposto | pressuposto (não demonstrado): blocos e execuções tratados como independentes; mesma máquina e mesma base |
| Normalidade da energia bruta | Shapiro-Wilk por linguagem | C: p = 0,004, Rust: p < 0,001, JavaScript: p = 0,009, Python: p = 0,106 |
| Normalidade dos resíduos (ANOVA log) | Shapiro-Wilk nos 36 resíduos | W = 0,974, p = 0,536: normalidade não rejeitada |
| Homocedasticidade (resíduos) | s_max < 2 × s_min | razão = 2,98: violada |

**Teste principal (Friedman):** χ²(3) = 21,93, p < 0,001 ⇒ rejeita-se H0. W de Kendall = 0,81 (concordância forte entre os programas). Postos médios: C 1,33; Rust 1,78; JavaScript 3,00; Python 3,89. Por permutação dos postos dentro dos blocos (100.000 permutações, semente 2026): p = 0,000010 (confirma a aproximação qui-quadrado).

**Teste alternativo (ANOVA em blocos, log10):**

| Fonte | SQ | gl | QM | F | p |
|---|---|---|---|---|---|
| Linguagem (tratamento) | 16,006 | 3 | 5,335 | 39,52 | p < 0,001 |
| Programa (bloco) | 7,472 | 8 | 0,934 | 6,92 | p < 0,001 |
| Erro | 3,240 | 24 | 0,135 |  |  |
| Total | 26,719 | 35 |  |  |  |

F(3; 24) = 39,52, p < 0,001; η² parcial = 0,83. Os dois testes concordam. Como a ANOVA tem pressuposto violado (homocedasticidade), ela serve só como confirmação; a decisão vem do Friedman, que não depende desses pressupostos.

## Passo 5: pós-teste (Wilcoxon pareado + Holm)

| Par (A × B) | p original | p Holm | Difere? | r bisserial | Razão B/A (média geom.) | IC 95% da razão |
|---|---|---|---|---|---|---|
| C x Rust | 0,4258 | 0,4258 | não | -0,33 (médio) | 1,11 | [0,91; 1,34] |
| C x JavaScript | 0,0039 | 0,0234 | sim | -1,00 (grande) | 4,20 | [2,34; 7,54] |
| C x Python | 0,0039 | 0,0234 | sim | -1,00 (grande) | 45,07 | [14,90; 136,31] |
| Rust x JavaScript | 0,0078 | 0,0234 | sim | -0,96 (grande) | 3,79 | [1,93; 7,47] |
| Rust x Python | 0,0039 | 0,0234 | sim | -1,00 (grande) | 40,70 | [12,55; 132,02] |
| JavaScript x Python | 0,0078 | 0,0234 | sim | -0,96 (grande) | 10,72 | [2,99; 38,41] |

## Passo 6: relato na unidade original

- Decisão (Friedman): rejeita-se H0; ANOVA em blocos aponta na mesma direção. Pares sem diferença significativa após Holm: C x Rust (não significa equivalência).
- Para resolver o mesmo programa, JavaScript gasta em média 4,2 vezes e Python 45,1 vezes a energia de C.
- Análise exploratória (fora do teste confirmatório): energia × tempo, Spearman ρ = 0,99 (n = 36 células em 9 blocos; valor descritivo, não prova causa).

Limpeza: 500 execuções brutas, 2 leituras inválidas excluídas (R1), programas excluídos pela R2: pidigits, thread-ring; 448 execuções válidas.
