# Roteiro do vídeo (máx. 10 min)

Regras: YouTube como **não listado**, link dentro do artigo, cada membro apresenta uma parte identificada. Publicar até 29/11 e testar o link numa janela anônima em 30/11.

Equipe de 2: William apresenta os blocos 1, 3 e 5; Filipe apresenta os blocos 2 e 4 (cerca de 5 min cada).

| Bloco | Quem | Tempo | O que mostrar | O que dizer |
|---|---|---|---|---|
| 1. Problema e pergunta | William | 1 min | Título do artigo; a tabela de ranking do artigo de Pereira et al. | Data centers gastam muita energia e um estudo famoso ranqueou linguagens por consumo. Pergunta: com os dados brutos e um teste estatístico, a energia difere entre C, Rust, JavaScript e Python? H0: não difere. H1: pelo menos uma difere. |
| 2. Base e método | Filipe | 2,5 min | Repositório Energy-Languages no GitHub; um CSV bruto; trecho de limpeza do `analise.py` | Quem mediu (Universidade do Minho), como (sensor RAPL do processador, 10 execuções por programa), licença MIT. Regras R1 (leituras negativas, que são estouro do contador: somando 262.144 J, batem com as outras execuções) e R2 (só programas nas 4 linguagens): 9 programas. Por que blocos: cada programa tem um tamanho diferente, então comparamos as linguagens dentro do mesmo programa. Por que Friedman: são 4 tratamentos em blocos e a energia varia em ordens de grandeza. |
| 3. Resultado principal | William | 3 min | Figura 1 e Tabela 1 | Friedman p < 0,001 e W = 0,81: os programas concordam muito na ordem. Pós-teste com Holm: todos os pares diferem, menos C × Rust, que não teve diferença significativa (o que não prova que gastem igual). Com o teste dos sinais, que não supõe simetria, Rust × JavaScript e JavaScript × Python deixam de ser significativos. Na prática, Python gasta cerca de 45 vezes a energia de C e JavaScript cerca de 4 vezes. |
| 4. Energia ou tempo? e ameaças | Filipe | 2 min | Resultado da E1 (ρ = 0,99) | Energia e tempo andam juntos (ρ = 0,99), o que é compatível com a explicação de van Kempen et al. (a energia acompanha o tempo), mas correlação não prova causa. Ameaças: uma só máquina, programas otimizados ao máximo (não código do dia a dia), 9 blocos dão pouco poder para C × Rust, mede-se a implementação (CPython, Node.js), não a linguagem, e a independência entre blocos é assumida. |
| 5. Conclusão | William | 1 min | Seção 6 | Resposta curta e próximo passo: repetir em outra máquina, com código típico e controlando o número de núcleos usados. |
| Folga | | 0,5 min | | Transições. |

Antes de gravar, todos devem saber explicar: o que é um bloco e por que o programa é o bloco; por que Friedman e não ANOVA; o que é o W de Kendall; por que a correção de Holm; o que o teste dos sinais acrescenta; por que C × Rust não deu diferença.
