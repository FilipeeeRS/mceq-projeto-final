"""
MCEQ 12576 - Projeto Final
Consumo de energia de C, JavaScript, Python e Rust nos mesmos programas.

Base: Energy-Languages (Pereira et al., 2017; 2021), repositório público
https://github.com/greensoftwarelab/Energy-Languages, licença MIT,
commit fixo 1356528173d6bb07fb2512037c0ed8e2279ce440 (27/02/2022).

Uso (Colab ou local):
    pip install -r requirements.txt
    python analise.py

O script clona o repositório da base em dados/brutos/ (se ainda não existir)
e gera:
    dados/limpos/execucoes_validas.csv     uma linha por execução válida
    dados/limpos/matriz_energia.csv        mediana por programa (bloco) x linguagem
    resultados/tabela_descritiva.csv
    resultados/pares_wilcoxon_holm.csv     inclui IC 95% da razão de energia (t sobre o log da razão)
    resultados/resultados.json
    figuras/fig1_energia_por_programa.png  (e .pdf)
"""
from __future__ import annotations

import json
import subprocess
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

# ---------------------------------------------------------------------------
# Parâmetros fixados no protocolo (antes da análise)
# ---------------------------------------------------------------------------
REPO_URL = "https://github.com/greensoftwarelab/Energy-Languages.git"
COMMIT = "1356528173d6bb07fb2512037c0ed8e2279ce440"   # hash completo do commit fixo
LINGUAGENS = ["C", "Rust", "JavaScript", "Python"]          # ordem fixa (também das cores)
ARQUIVOS = {"C": "C/C.csv", "Rust": "Rust/Rust.csv",
            "JavaScript": "JavaScript/JavaScript.csv", "Python": "Python/Python.csv"}
COLUNAS = ["programa", "pkg_j", "core_j", "gpu_j", "dram_j", "tempo_ms"]  # ver RAPL/main.c
ALPHA = 0.05
SEED = 2026                 # semente da permutação do Friedman
N_PERM = 100_000            # permutações dentro dos blocos
PERIODO_RAPL_J = 2**32 * 2**-14   # contador de 32 bits, unidade 2^-14 J (= 262.144 J)

ROOT = Path(__file__).resolve().parent
DIR_BRUTOS = ROOT / "dados" / "brutos" / "Energy-Languages"
DIR_LIMPOS = ROOT / "dados" / "limpos"
DIR_RES = ROOT / "resultados"
DIR_FIG = ROOT / "figuras"
for d in (DIR_LIMPOS, DIR_RES, DIR_FIG):
    d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# 1. Dados brutos
# ---------------------------------------------------------------------------
def baixar_base() -> None:
    if not DIR_BRUTOS.exists():
        DIR_BRUTOS.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", REPO_URL, str(DIR_BRUTOS)], check=True)
    subprocess.run(["git", "-C", str(DIR_BRUTOS), "checkout", "-q", COMMIT], check=True)


def carregar() -> pd.DataFrame:
    partes = []
    for ling in LINGUAGENS:
        df = pd.read_csv(DIR_BRUTOS / ARQUIVOS[ling], sep=";", header=None, names=COLUNAS,
                         float_precision="round_trip")  # leitura exata dos decimais
        df["programa"] = df["programa"].str.strip()
        df["linguagem"] = ling
        partes.append(df)
    bruto = pd.concat(partes, ignore_index=True)
    num = bruto[COLUNAS[1:]]
    assert num.notna().all().all(), "há valores ausentes ou não numéricos nos CSVs"
    assert np.isfinite(num.to_numpy()).all(), "há valores infinitos nos CSVs"
    # VD: energia total medida = processador inteiro (PKG) + memória (DRAM), em joules.
    # Atenção: o artigo original (Pereira et al., 2017) usa núcleos (core) + DRAM;
    # essa definição é usada aqui só na validação e na análise de sensibilidade (E2).
    bruto["energia_j"] = bruto["pkg_j"] + bruto["dram_j"]
    bruto["energia_artigo_j"] = bruto["core_j"] + bruto["dram_j"]
    return bruto


# ---------------------------------------------------------------------------
# 2. Limpeza (regras do protocolo)
# ---------------------------------------------------------------------------
def limpar(bruto: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    log = {"execucoes_brutas": int(len(bruto)),
           "brutas_por_linguagem": bruto.groupby("linguagem").size().to_dict()}

    # R1: excluir execuções com leitura inválida do RAPL (energia ou tempo <= 0;
    #     acontece quando o contador do processador estoura durante a execução)
    invalida = (bruto["pkg_j"] <= 0) | (bruto["dram_j"] < 0) | (bruto["tempo_ms"] <= 0)
    log["R1_excluidas"] = bruto.loc[invalida, ["linguagem", "programa"]].value_counts().reset_index().to_dict(orient="records")
    log["R1_execucoes_excluidas"] = int(invalida.sum())
    df = bruto[~invalida].copy()

    # R2: manter só programas medidos nas quatro linguagens (blocos completos)
    cobertura = df.groupby("programa")["linguagem"].nunique()
    completos = sorted(cobertura[cobertura == len(LINGUAGENS)].index)
    log["R2_programas_excluidos"] = sorted(set(df["programa"]) - set(completos))
    df = df[df["programa"].isin(completos)]
    log["programas_blocos"] = completos
    log["execucoes_validas"] = int(len(df))
    log["execucoes_por_celula_min_max"] = [int(df.groupby(["programa", "linguagem"]).size().min()),
                                          int(df.groupby(["programa", "linguagem"]).size().max())]
    df.to_csv(DIR_LIMPOS / "execucoes_validas.csv", index=False)

    # Valor de cada célula (programa x linguagem) = mediana das execuções válidas
    matriz = df.pivot_table(index="programa", columns="linguagem", values="energia_j", aggfunc="median")[LINGUAGENS]
    matriz.to_csv(DIR_LIMPOS / "matriz_energia.csv")   # precisão total; arredondar só na apresentação
    print("\nLimpeza:", json.dumps(log, indent=2, ensure_ascii=False))
    return df, matriz, log


# ---------------------------------------------------------------------------
# 3. Estatística
# ---------------------------------------------------------------------------
def r_bisserial(x, y) -> float:
    """Efeito do Wilcoxon pareado (Kerby, 2014), como no apêndice da Aula 08."""
    d = np.asarray(x) - np.asarray(y)
    r = stats.rankdata(np.abs(d))
    zeros = r[d == 0].sum() / 2
    mais = r[d > 0].sum() + zeros
    menos = r[d < 0].sum() + zeros
    return float((mais - menos) / (mais + menos))


def w_kendall(chi2: float, n: int, k: int) -> float:
    """Efeito do Friedman, como no apêndice da Aula 08."""
    return float(chi2 / (n * (k - 1)))


def magnitude_r(r: float) -> str:
    a = abs(r)
    return "desprezível" if a < 0.1 else "pequeno" if a < 0.3 else "médio" if a < 0.5 else "grande"


def holm(pvals: list[float]) -> list[float]:
    m = len(pvals)
    ordem = np.argsort(pvals)
    ajust = np.empty(m)
    acumulado = 0.0
    for i, j in enumerate(ordem):
        acumulado = max(acumulado, min(1.0, (m - i) * pvals[j]))
        ajust[j] = acumulado
    return ajust.tolist()


def descritiva(df: pd.DataFrame, matriz: pd.DataFrame) -> pd.DataFrame:
    cel = df.groupby(["linguagem", "programa"])["energia_j"]
    cv = (cel.std() / cel.mean() * 100).groupby("linguagem").median()
    tempo = df.groupby(["linguagem", "programa"])["tempo_ms"].median().groupby("linguagem").median() / 1000
    t = pd.DataFrame({
        "n_programas": matriz.notna().sum(),
        "Q1_J": matriz.quantile(0.25),
        "mediana_J": matriz.median(),
        "Q3_J": matriz.quantile(0.75),
        "posto_medio": matriz.rank(axis=1).mean(),
        "vezes_C_media_geom": np.exp(np.log(matriz.div(matriz["C"], axis=0)).mean()),
        "tempo_mediano_s": tempo,
        "cv_mediano_pct": cv,
    }).loc[LINGUAGENS]
    return t.round(3)


def teste_principal(matriz: pd.DataFrame) -> dict:
    n, k = matriz.shape
    fr = stats.friedmanchisquare(*[matriz[c] for c in LINGUAGENS])
    return {"teste": "Friedman (blocos = programas)", "n_blocos": int(n), "k": int(k),
            "qui2": float(fr.statistic), "gl": int(k - 1), "p_valor": float(fr.pvalue),
            "alpha": ALPHA, "rejeita_H0": bool(fr.pvalue < ALPHA),
            "W_kendall": w_kendall(fr.statistic, n, k),
            "postos_medios": matriz.rank(axis=1).mean().round(3).to_dict()}


def pos_teste(matriz: pd.DataFrame) -> pd.DataFrame:
    linhas = []
    for a, b in combinations(LINGUAGENS, 2):
        w = stats.wilcoxon(matriz[a], matriz[b], alternative="two-sided", method="exact")
        lr = np.log(matriz[b] / matriz[a])                 # log da razão em cada bloco
        razao = float(np.exp(lr.mean()))
        meia = stats.t.ppf(0.975, len(lr) - 1) * lr.std(ddof=1) / np.sqrt(len(lr))
        ic = [float(np.exp(lr.mean() - meia)), float(np.exp(lr.mean() + meia))]
        linhas.append({"par": f"{a} x {b}", "W": float(w.statistic), "p_original": float(w.pvalue),
                       "r_bisserial": r_bisserial(matriz[a], matriz[b]),
                       "programas_em_que_A_gasta_menos": int((matriz[a] < matriz[b]).sum()),
                       "razao_B_sobre_A_media_geom": razao,
                       "IC95_razao": ic})
    t = pd.DataFrame(linhas)
    t["p_holm"] = holm(t["p_original"].tolist())
    t["diferem"] = t["p_holm"] < ALPHA
    t["magnitude"] = t["r_bisserial"].map(magnitude_r)
    return t


def exploratoria_tempo(df: pd.DataFrame) -> dict:
    """E1: a linguagem mais rápida é a que gasta menos energia? (fora do teste confirmatório)"""
    cel = df.groupby(["linguagem", "programa"])[["energia_j", "tempo_ms"]].median()
    rho = stats.spearmanr(cel["energia_j"], cel["tempo_ms"])
    pot = (cel["energia_j"] / (cel["tempo_ms"] / 1000)).groupby("linguagem").median()  # mediana, por linguagem, de (mediana de energia / mediana de tempo) de cada programa
    return {"teste": "Correlação de Spearman entre energia e tempo (exploratória)",
            "n_celulas": int(len(cel)), "rho": float(rho.statistic),
            "nota": "valor descritivo: as 36 células se agrupam em 9 blocos, então o p-valor convencional não é relatado",
            "potencia_mediana_W_por_linguagem": pot.round(2).to_dict()}


# Tabela 3 de Pereira et al. (2017): energia (J) = núcleos + DRAM, e tempo (ms)
TABELA3 = {("binary-trees", "C"): (39.80, 1125), ("binary-trees", "Rust"): (49.07, 1263),
           ("binary-trees", "JavaScript"): (312.14, 21349), ("binary-trees", "Python"): (1793.46, 45003),
           ("fannkuch-redux", "C"): (215.92, 6076), ("fannkuch-redux", "Rust"): (238.30, 6628),
           ("fannkuch-redux", "JavaScript"): (413.90, 33663), ("fannkuch-redux", "Python"): (12784.09, 279544),
           ("fasta", "C"): (27.64, 973), ("fasta", "Rust"): (26.15, 931),
           ("fasta", "JavaScript"): (64.84, 5098), ("fasta", "Python"): (1061.41, 74111)}


def validacao_tabela3(df: pd.DataFrame) -> pd.DataFrame:
    """Confere os dados brutos contra os valores publicados no artigo original."""
    ok = df[df["core_j"] > 0]
    linhas = []
    for (prog, ling), (e_pub, t_pub) in TABELA3.items():
        c = ok[(ok["programa"] == prog) & (ok["linguagem"] == ling)]
        e, t = c["energia_artigo_j"].median(), c["tempo_ms"].median()
        linhas.append({"programa": prog, "linguagem": ling, "energia_publicada_J": e_pub,
                       "energia_csv_J": round(e, 2), "dif_energia_pct": round(100 * (e - e_pub) / e_pub, 2),
                       "tempo_publicado_ms": t_pub, "tempo_csv_ms": round(t, 1),
                       "dif_tempo_pct": round(100 * (t - t_pub) / t_pub, 2)})
    return pd.DataFrame(linhas)


def exploratoria_sensibilidade(df: pd.DataFrame) -> dict:
    """E2: repete o Friedman e o pós-teste com a VD do artigo original (núcleos + DRAM)."""
    ok = df[df["core_j"] > 0]
    m = ok.pivot_table(index="programa", columns="linguagem", values="energia_artigo_j", aggfunc="median")[LINGUAGENS]
    fr = stats.friedmanchisquare(*[m[c] for c in LINGUAGENS])
    pares = pos_teste(m)
    return {"teste": "Sensibilidade: Friedman + Wilcoxon/Holm com núcleos + DRAM (exploratória)",
            "execucoes_excluidas_core_negativo": int((df["core_j"] <= 0).sum()),
            "qui2": float(fr.statistic), "p_valor": float(fr.pvalue),
            "W_kendall": w_kendall(fr.statistic, *m.shape),
            "postos_medios": m.rank(axis=1).mean().round(3).to_dict(),
            "pares": pares[["par", "p_holm", "diferem", "razao_B_sobre_A_media_geom"]].to_dict(orient="records")}


def friedman_permutacao(matriz: pd.DataFrame) -> dict:
    """p-valor do Friedman por permutação dentro dos blocos (sob H0, as linguagens são intercambiáveis em cada programa)."""
    postos = matriz.rank(axis=1).to_numpy()
    n, k = postos.shape
    def qui2(R):  # R: (..., n, k) postos
        Rj = R.sum(axis=-2)
        return 12 / (n * k * (k + 1)) * (Rj ** 2).sum(axis=-1) - 3 * n * (k + 1)
    obs = float(qui2(postos))
    rng = np.random.default_rng(SEED)
    perm = rng.permuted(np.broadcast_to(postos, (N_PERM, n, k)), axis=2)
    cont = int((qui2(perm) >= obs - 1e-12).sum())
    return {"metodo": "permutação dos postos dentro de cada bloco", "n_permutacoes": N_PERM, "semente": SEED,
            "qui2_observado": obs, "p_valor": (cont + 1) / (N_PERM + 1),
            "formula_p": "(número de permutações com qui2 >= observado + 1) / (N + 1)"}


def sensibilidade_sinais(matriz: pd.DataFrame) -> pd.DataFrame:
    """E3: teste dos sinais por par (não supõe simetria das diferenças), com Holm."""
    linhas = []
    for a, b in combinations(LINGUAGENS, 2):
        d = (matriz[a] - matriz[b]).to_numpy()
        nz = d[d != 0]
        t = stats.binomtest(int((nz > 0).sum()), int(nz.size), 0.5, alternative="two-sided")
        linhas.append({"par": f"{a} x {b}", "n_sem_empate": int(nz.size), "a_gasta_mais": int((nz > 0).sum()),
                       "p_original": float(t.pvalue)})
    out = pd.DataFrame(linhas)
    out["p_holm"] = holm(out["p_original"].tolist())
    out["diferem"] = out["p_holm"] < ALPHA
    return out


def checagem_estouro(bruto: pd.DataFrame) -> dict:
    """Leituras negativas = estouro do contador de 32 bits? Soma o período e compara com a célula."""
    linhas = []
    for _, r in bruto[(bruto["pkg_j"] < 0) | (bruto["core_j"] < 0)].iterrows():
        cel = bruto[(bruto["programa"] == r["programa"]) & (bruto["linguagem"] == r["linguagem"])
                    & (bruto["pkg_j"] > 0) & (bruto["core_j"] > 0)]
        for c in ("pkg_j", "core_j"):
            if r[c] < 0:
                corr = r[c] + PERIODO_RAPL_J
                linhas.append({"linguagem": r["linguagem"], "programa": r["programa"], "contador": c,
                               "lido_J": float(r[c]), "corrigido_J": float(corr),
                               "mediana_celula_J": float(cel[c].median()),
                               "dif_pct": float(100 * (corr / cel[c].median() - 1))})
    validas = bruto[bruto["pkg_j"] > 0]
    return {"periodo_contador_J": PERIODO_RAPL_J, "leituras": linhas,
            "max_energia_execucao_valida_J": float(validas["pkg_j"].max()),
            "conclusao": "como nenhuma execução válida chega perto do período, cada execução estoura no máximo uma vez, "
                         "e um estouro único sempre produz leitura negativa; as leituras positivas não são afetadas por estouro. "
                         "Outros erros do medidor (bits reservados, aritmética) não podem ser descartados com estes dados."}


def razoes_por_programa(matriz: pd.DataFrame) -> pd.DataFrame:
    """Distribuição das razões individuais em relação a C (base dos ICs)."""
    return pd.DataFrame({l: matriz[l] / matriz["C"] for l in LINGUAGENS if l != "C"})


# ---------------------------------------------------------------------------
# 4. Figura: cada programa (bloco) no eixo x, energia em escala log
# ---------------------------------------------------------------------------
CORES = {"C": "#257de0", "Rust": "#f47230", "JavaScript": "#00b894", "Python": "#f2a600"}
MARCAS = {"C": "o", "Rust": "s", "JavaScript": "^", "Python": "D"}


def figura(matriz: pd.DataFrame) -> None:
    plt.rcParams.update({"font.family": "serif", "font.size": 8})
    ordem = matriz["C"].sort_values().index          # programas ordenados pela energia em C
    m = matriz.loc[ordem]
    x = np.arange(len(m))
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    deslocamento = dict(zip(LINGUAGENS, np.linspace(-0.24, 0.24, len(LINGUAGENS))))  # evita sobreposição
    for ling in LINGUAGENS:
        ax.plot(x + deslocamento[ling], m[ling], linestyle="none", marker=MARCAS[ling], markersize=4.5,
                markerfacecolor=CORES[ling], markeredgecolor="white", markeredgewidth=0.8,
                label=ling, zorder=3)
    ax.set_yscale("log")
    ax.set_ylabel("Energia (J, escala log)")
    ax.set_xticks(x)
    ax.set_xticklabels(ordem, rotation=40, ha="right", fontsize=7)
    ax.grid(axis="y", which="major", color="0.88", linewidth=0.6, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(ncol=4, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0),
              handletextpad=0.2, columnspacing=0.9, fontsize=7.5)
    fig.tight_layout()
    fig.savefig(DIR_FIG / "fig1_energia_por_programa.png", dpi=300)
    fig.savefig(DIR_FIG / "fig1_energia_por_programa.pdf")
    plt.close(fig)


# ---------------------------------------------------------------------------
# 5. Apresentação estatística no padrão das Aulas 04 a 08
#    (descrever antes de comparar -> pressupostos -> teste principal e
#     alternativo -> pós-teste -> relato)
# ---------------------------------------------------------------------------
def descritiva_classica(matriz: pd.DataFrame) -> pd.DataFrame:
    """Aula 05: tendência central, dispersão e outliers pela regra 1,5 x IQR (valores por bloco, em J)."""
    linhas = {}
    for ling in LINGUAGENS:
        v = matriz[ling]
        q1, q3 = v.quantile(0.25), v.quantile(0.75)
        iqr = q3 - q1
        fora = v[(v < q1 - 1.5 * iqr) | (v > q3 + 1.5 * iqr)]
        linhas[ling] = {"n": int(v.size), "media_J": v.mean(), "dp_J": v.std(ddof=1),
                        "cv_pct": 100 * v.std(ddof=1) / v.mean(),
                        "min_J": v.min(), "Q1_J": q1, "mediana_J": v.median(), "Q3_J": q3,
                        "max_J": v.max(), "IQR_J": iqr, "n_outliers_1.5IQR": int(fora.size),
                        "outliers": ", ".join(fora.index)}
    return pd.DataFrame(linhas).T


def anova_blocos_log(matriz: pd.DataFrame) -> tuple[dict, pd.DataFrame, np.ndarray]:
    """Teste alternativo do protocolo: ANOVA em blocos (DBC, sem interação) sobre log10(energia)."""
    y = np.log10(matriz[LINGUAGENS].to_numpy())
    n, k = y.shape
    g = y.mean()
    med_trat, med_bloco = y.mean(axis=0), y.mean(axis=1)
    sq_trat = n * ((med_trat - g) ** 2).sum()
    sq_bloco = k * ((med_bloco - g) ** 2).sum()
    sq_total = ((y - g) ** 2).sum()
    sq_erro = sq_total - sq_trat - sq_bloco
    gl_t, gl_b, gl_e = k - 1, n - 1, (k - 1) * (n - 1)
    qm_t, qm_b, qm_e = sq_trat / gl_t, sq_bloco / gl_b, sq_erro / gl_e
    f_t, f_b = qm_t / qm_e, qm_b / qm_e
    p_t, p_b = stats.f.sf(f_t, gl_t, gl_e), stats.f.sf(f_b, gl_b, gl_e)
    tabela = pd.DataFrame({
        "fonte": ["Linguagem (tratamento)", "Programa (bloco)", "Erro", "Total"],
        "SQ": [sq_trat, sq_bloco, sq_erro, sq_total],
        "gl": [gl_t, gl_b, gl_e, n * k - 1],
        "QM": [qm_t, qm_b, qm_e, np.nan],
        "F": [f_t, f_b, np.nan, np.nan],
        "p_valor": [p_t, p_b, np.nan, np.nan]})
    residuos = y - med_bloco[:, None] - med_trat[None, :] + g
    res = {"teste": "ANOVA em blocos sobre log10(energia) (alternativo)",
           "F": float(f_t), "gl": [int(gl_t), int(gl_e)], "p_valor": float(p_t),
           "rejeita_H0": bool(p_t < ALPHA),
           "eta2_parcial": float(sq_trat / (sq_trat + sq_erro)),
           "F_blocos": float(f_b), "p_blocos": float(p_b)}
    return res, tabela, residuos


def pressupostos(matriz: pd.DataFrame, residuos: np.ndarray) -> dict:
    """Aula 08: normalidade (Shapiro-Wilk) e homocedasticidade (s_max < 2 x s_min)."""
    sw_bruto = {l: float(stats.shapiro(matriz[l]).pvalue) for l in LINGUAGENS}
    sw_res = stats.shapiro(residuos.ravel())
    dp_res = dict(zip(LINGUAGENS, residuos.std(axis=0, ddof=1)))
    razao = max(dp_res.values()) / min(dp_res.values())
    return {"independencia": "pressuposto (não demonstrado): blocos e execuções tratados como independentes; mesma máquina e mesma base",
            "shapiro_energia_bruta_p": sw_bruto,
            "normalidade_bruta_rejeitada_em": [l for l, pv in sw_bruto.items() if pv < ALPHA],
            "shapiro_residuos_anova_log": {"W": float(sw_res.statistic), "p_valor": float(sw_res.pvalue)},
            "normalidade_nao_rejeitada": bool(sw_res.pvalue >= ALPHA),
            "dp_residuos_por_linguagem": {l: float(v) for l, v in dp_res.items()},
            "razao_smax_smin": float(razao),
            "homocedasticidade_ok": bool(razao < 2)}


def figura_boxplot(matriz: pd.DataFrame) -> None:
    """Figura 2: boxplot por linguagem (Aula 04: compare grupos com boxplot)."""
    plt.rcParams.update({"font.family": "serif", "font.size": 8})
    fig, ax = plt.subplots(figsize=(3.4, 2.3))
    bp = ax.boxplot([matriz[l] for l in LINGUAGENS], widths=0.5, patch_artist=True,
                    medianprops={"color": "black", "linewidth": 1.4},
                    flierprops={"marker": "o", "markersize": 3.5, "markerfacecolor": "white",
                                "markeredgecolor": "0.3"})
    for caixa, ling in zip(bp["boxes"], LINGUAGENS):
        caixa.set_facecolor(CORES[ling])
        caixa.set_alpha(0.85)
    ax.set_yscale("log")
    ax.set_xticks(range(1, len(LINGUAGENS) + 1))
    ax.set_xticklabels(LINGUAGENS)
    ax.set_ylabel("Energia (J, escala log)")
    ax.grid(axis="y", color="0.88", linewidth=0.6, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(DIR_FIG / "fig2_boxplot_linguagens.png", dpi=300)
    fig.savefig(DIR_FIG / "fig2_boxplot_linguagens.pdf")
    plt.close(fig)


def figura_diagnostico(matriz: pd.DataFrame, residuos: np.ndarray) -> None:
    """Figura 3 (só no repositório): histograma por linguagem (Aula 04) e Q-Q dos resíduos (Aula 08)."""
    plt.rcParams.update({"font.family": "serif", "font.size": 8})
    fig = plt.figure(figsize=(7.0, 3.6))
    gs = fig.add_gridspec(2, 3, width_ratios=[1, 1, 1.25])
    bins = np.logspace(np.log10(matriz.min().min()) - 0.05, np.log10(matriz.max().max()) + 0.05, 10)
    for idx, ling in enumerate(LINGUAGENS):
        ax = fig.add_subplot(gs[idx // 2, idx % 2])
        ax.hist(matriz[ling], bins=bins, color=CORES[ling], edgecolor="white", linewidth=1)
        ax.set_xscale("log")
        ax.set_title(ling, fontsize=8)
        ax.set_ylim(0, 5.5)
        ax.set_yticks([0, 2, 4])
        if idx % 2 == 0:
            ax.set_ylabel("Programas")
        if idx >= 2:
            ax.set_xlabel("Energia (J, log)")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    ax = fig.add_subplot(gs[:, 2])
    (osm, osr), (incl, inter, _) = stats.probplot(residuos.ravel(), dist="norm")
    ax.plot(osm, osr, "o", markersize=3.5, color="#257de0")
    ax.plot(osm, incl * osm + inter, color="0.3", linewidth=1)
    ax.set_xlabel("Quantis teóricos (normal)")
    ax.set_ylabel("Resíduos (log10 J)")
    ax.set_title("Q-Q dos resíduos da ANOVA em blocos", fontsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(DIR_FIG / "fig3_diagnostico.png", dpi=300)
    plt.close(fig)


def fmt_p(p: float) -> str:
    return "p < 0,001" if p < 0.001 else f"p = {p:.3f}".replace(".", ",")


def num(x: float, d: int = 2) -> str:
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def relatorio(log, desc_cl, press, principal, anova, tab_anova, pares, e1) -> str:
    L = []
    L.append("# Relatório estatístico (gerado por analise.py)\n")
    L.append("Roteiro em 6 passos da Aula 08. Valores de energia em joules (J); cada valor é a mediana das execuções válidas de um programa (bloco).\n")
    L.append("## Passo 1 e 2: tratamentos e desenho\n")
    L.append(f"- k = {principal['k']} tratamentos (C, Rust, JavaScript, Python) em n = {principal['n_blocos']} blocos (programas). Cada programa recebe as quatro linguagens: **desenho em blocos**.")
    L.append("- H0: Med(C) = Med(Rust) = Med(JavaScript) = Med(Python).  H1 (bilateral): pelo menos um par difere.  α = 0,05.\n")
    L.append("## Passo 3: protocolo\n")
    L.append("- Teste principal: **Friedman** (blocos, não exige normalidade). Teste alternativo: **ANOVA em blocos sobre log10(energia)**. Pós-teste: Wilcoxon pareado com correção de Holm.\n")
    L.append("## Descrever antes de comparar (Aula 05)\n")
    t = desc_cl.copy()
    cols = ["n", "media_J", "dp_J", "cv_pct", "min_J", "Q1_J", "mediana_J", "Q3_J", "max_J", "IQR_J", "n_outliers_1.5IQR"]
    L.append("| Linguagem | n | Média | DP | CV (%) | Mín | Q1 | Mediana | Q3 | Máx | IQR | Outliers (1,5·IQR) |")
    L.append("|---|" + "---|" * len(cols))
    for ling, r in t.iterrows():
        L.append(f"| {ling} | {int(r['n'])} | " + " | ".join(num(float(r[c]), 1) for c in cols[1:-1]) +
                 f" | {int(r['n_outliers_1.5IQR'])}{' (' + r['outliers'] + ')' if r['outliers'] else ''} |")
    L.append("\nA média fica bem acima da mediana em todas as linguagens e o CV passa de 100%: a distribuição é assimétrica à direita, porque o tamanho dos programas varia em ordens de grandeza. Por isso a comparação é feita **dentro de cada bloco** e em escala log. Ver `figuras/fig2_boxplot_linguagens.png` e `figuras/fig3_diagnostico.png`.\n")
    L.append("## Passo 4: pressupostos e teste principal\n")
    L.append("| Pressuposto | Como verificar | Resultado |")
    L.append("|---|---|---|")
    L.append(f"| Independência | Pressuposto | {press['independencia']} |")
    bruto = ", ".join(f"{l}: {fmt_p(p)}" for l, p in press["shapiro_energia_bruta_p"].items())
    L.append(f"| Normalidade da energia bruta | Shapiro-Wilk por linguagem | {bruto} |")
    sr = press["shapiro_residuos_anova_log"]
    L.append(f"| Normalidade dos resíduos (ANOVA log) | Shapiro-Wilk nos 36 resíduos | W = {num(sr['W'], 3)}, {fmt_p(sr['p_valor'])}: {'normalidade não rejeitada' if press['normalidade_nao_rejeitada'] else 'normalidade rejeitada'} |")
    L.append(f"| Homocedasticidade (resíduos) | s_max < 2 × s_min | razão = {num(press['razao_smax_smin'])}: {'atendida' if press['homocedasticidade_ok'] else 'violada'} |")
    L.append("")
    L.append(f"**Teste principal (Friedman):** χ²({principal['gl']}) = {num(principal['qui2'])}, {fmt_p(principal['p_valor'])} ⇒ "
             f"{'rejeita-se H0' if principal['rejeita_H0'] else 'não se rejeita H0'}. W de Kendall = {num(principal['W_kendall'])} (concordância forte entre os programas). "
             "Postos médios: " + "; ".join(f"{l} {num(v)}" for l, v in principal["postos_medios"].items()) + ". "
             + (f"Por permutação dos postos dentro dos blocos (" + f"{N_PERM:,}".replace(",", ".") + f" permutações, semente {SEED}): " + f"p = {principal['p_permutacao']:.6f}".replace(".", ",") + " (confirma a aproximação qui-quadrado)." if "p_permutacao" in principal else "") + "\n")
    L.append("**Teste alternativo (ANOVA em blocos, log10):**\n")
    L.append("| Fonte | SQ | gl | QM | F | p |")
    L.append("|---|---|---|---|---|---|")
    for _, r in tab_anova.iterrows():
        L.append(f"| {r['fonte']} | {num(r['SQ'], 3)} | {int(r['gl'])} | {'' if pd.isna(r['QM']) else num(r['QM'], 3)} | "
                 f"{'' if pd.isna(r['F']) else num(r['F'])} | {'' if pd.isna(r['p_valor']) else fmt_p(r['p_valor'])} |")
    L.append(f"\nF({anova['gl'][0]}; {anova['gl'][1]}) = {num(anova['F'])}, {fmt_p(anova['p_valor'])}; η² parcial = {num(anova['eta2_parcial'])}. "
             f"{'Os dois testes concordam.' if anova['rejeita_H0'] == principal['rejeita_H0'] else 'Os testes discordam; vale o principal (protocolo).'}"
             f"{'' if press['homocedasticidade_ok'] and press['normalidade_nao_rejeitada'] else ' Como a ANOVA tem pressuposto violado (' + ('homocedasticidade' if not press['homocedasticidade_ok'] else 'normalidade') + '), ela serve só como confirmação; a decisão vem do Friedman, que não depende desses pressupostos.'}\n")
    L.append("## Passo 5: pós-teste (Wilcoxon pareado + Holm)\n")
    L.append("| Par (A × B) | p original | p Holm | Difere? | r bisserial | Razão B/A (média geom.) | IC 95% da razão |")
    L.append("|---|---|---|---|---|---|---|")
    for _, r in pares.iterrows():
        ic = r["IC95_razao"]
        L.append(f"| {r['par']} | {num(r['p_original'], 4)} | {num(r['p_holm'], 4)} | {'sim' if r['diferem'] else 'não'} | "
                 f"{num(r['r_bisserial'])} ({r['magnitude']}) | {num(r['razao_B_sobre_A_media_geom'])} | [{num(ic[0])}; {num(ic[1])}] |")
    L.append("")
    L.append("## Passo 6: relato na unidade original\n")
    nao_dif = [r["par"] for _, r in pares.iterrows() if not r["diferem"]]
    concordam = anova["rejeita_H0"] == principal["rejeita_H0"]
    L.append(f"- Decisão (Friedman): {'rejeita-se H0' if principal['rejeita_H0'] else 'não se rejeita H0'}; "
             f"ANOVA em blocos {'aponta na mesma direção' if concordam else 'discorda'}. "
             + (f"Pares sem diferença significativa após Holm: {', '.join(nao_dif)} (não significa equivalência)." if nao_dif
                else "Todos os pares diferem após Holm."))
    rz = {r["par"]: r for _, r in pares.iterrows()}
    L.append(f"- Para resolver o mesmo programa, JavaScript gasta em média {num(rz['C x JavaScript']['razao_B_sobre_A_media_geom'], 1)} vezes e Python "
             f"{num(rz['C x Python']['razao_B_sobre_A_media_geom'], 1)} vezes a energia de C.")
    L.append(f"- Análise exploratória (fora do teste confirmatório): energia × tempo, Spearman ρ = {num(e1['rho'])} (n = {e1['n_celulas']} células em 9 blocos; valor descritivo, não prova causa).")
    L.append(f"\nLimpeza: {log['execucoes_brutas']} execuções brutas, {log['R1_execucoes_excluidas']} leituras inválidas excluídas (R1), programas excluídos pela R2: {', '.join(log['R2_programas_excluidos'])}; {log['execucoes_validas']} execuções válidas.")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
def main() -> None:
    baixar_base()
    global df_bruto_global
    df_bruto_global = carregar()
    df, matriz, log = limpar(df_bruto_global)

    desc = descritiva(df, matriz)
    desc.to_csv(DIR_RES / "tabela_descritiva.csv")
    print("\nMatriz de energia (J), mediana por programa:\n", matriz.round(1).to_string())
    print("\nDescritiva:\n", desc.to_string())

    principal = teste_principal(matriz)
    print("\nTeste principal:", json.dumps(principal, indent=2, ensure_ascii=False))

    perm = friedman_permutacao(matriz)
    print(f"\nFriedman por permutação: p = {perm['p_valor']:.6f} ({N_PERM} permutações, semente {SEED})")
    principal["p_permutacao"] = perm["p_valor"]
    pares = pos_teste(matriz)
    pares.to_csv(DIR_RES / "pares_wilcoxon_holm.csv", index=False)
    print("\nPós-teste (Wilcoxon + Holm):\n", pares.round(4).to_string())

    e1 = exploratoria_tempo(df)
    print("\n", json.dumps(e1, indent=2, ensure_ascii=False))
    validacao = validacao_tabela3(df)
    validacao.to_csv(DIR_RES / "validacao_tabela3_artigo.csv", index=False)
    print("\nValidação contra a Tabela 3 de Pereira et al. (2017):\n", validacao.to_string(index=False))
    e2 = exploratoria_sensibilidade(df)
    sinais = sensibilidade_sinais(matriz)
    sinais.to_csv(DIR_RES / "sensibilidade_teste_sinais.csv", index=False)
    print("\nE3 - teste dos sinais + Holm:\n", sinais.to_string(index=False))
    estouro = checagem_estouro(df_bruto_global)
    print("\nChecagem de estouro do RAPL:", json.dumps(estouro, indent=2, ensure_ascii=False))
    razoes_por_programa(matriz).to_csv(DIR_RES / "razoes_por_programa.csv")
    print("\n", json.dumps(e2, indent=2, ensure_ascii=False, default=str))

    figura(matriz)

    # Apresentação estatística completa (Aulas 04 a 08)
    desc_cl = descritiva_classica(matriz)
    desc_cl.to_csv(DIR_RES / "descritiva_classica.csv")
    anova, tab_anova, residuos = anova_blocos_log(matriz)
    tab_anova.to_csv(DIR_RES / "anova_blocos_log.csv", index=False)
    press = pressupostos(matriz, residuos)
    print("\nPressupostos:", json.dumps(press, indent=2, ensure_ascii=False))
    print("\nANOVA em blocos (log10):\n", tab_anova.round(4).to_string())
    figura_boxplot(matriz)
    figura_diagnostico(matriz, residuos)
    rel = relatorio(log, desc_cl, press, principal, anova, tab_anova, pares, e1)
    (DIR_RES / "relatorio_estatistico.md").write_text(rel, encoding="utf-8")

    import platform, scipy, matplotlib as mpl
    versoes = {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__,
               "scipy": scipy.__version__, "matplotlib": mpl.__version__}
    out = {"base": f"{REPO_URL}@{COMMIT}", "versoes": versoes, "limpeza": log,
           "matriz_energia_J": matriz.to_dict(),
           "descritiva": desc.reset_index(names="linguagem").to_dict(orient="records"),
           "principal": principal,
           "principal_permutacao": perm,
           "checagem_estouro_rapl": estouro,
           "pos_teste": pares.to_dict(orient="records"),
           "teste_alternativo": anova,
           "pressupostos": press,
           "descritiva_classica": desc_cl.reset_index(names="linguagem").to_dict(orient="records"),
           "exploratorias": [e1, e2, {"teste": "E3: teste dos sinais + Holm (sensibilidade do pós-teste)",
                                       "pares": sinais.to_dict(orient="records")}],
           "validacao_tabela3": {"max_dif_energia_pct": float(validacao["dif_energia_pct"].abs().max()),
                                 "max_dif_tempo_pct": float(validacao["dif_tempo_pct"].abs().max())},
           "total_testes_de_hipotese": 1 + 1 + len(pares) + 1 + len(e2["pares"]) + len(sinais),
           "nota_testes": "E1 é descritiva (sem p); a permutação é outro cálculo do p do mesmo Friedman; 5 Shapiro-Wilk são diagnósticos"}
    (DIR_RES / "resultados.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("\nArquivos salvos em dados/limpos/, resultados/ e figuras/.")


if __name__ == "__main__":
    main()
