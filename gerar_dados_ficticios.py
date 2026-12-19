"""Gera tabelas FICTÍCIAS no formato das bases reais. Nenhum dado real.
Uso: python gerar_dados_ficticios.py [--n 20000] [--saida data/ficticio] [--saida-denodo data/ficticio_denodo]

data/ficticio/         5 CSVs no formato do pipeline (--fonte csv)
data/ficticio_denodo/  os 4 DataFrames de sql.py, mesmas colunas das consultas (--fonte denodo)"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

def gerar(n: int = 20000, seed: int = 7, hoje: pd.Timestamp | None = None) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    hoje = hoje or pd.Timestamp.today().normalize()
    cpf = pd.Series((np.arange(n, dtype=np.int64) * 7919 + 12345678901) % 99999999999).astype(str).str.zfill(11)
    cpf_fmt = cpf  # só dígitos, 11 posições (sem pontos nem traço)

    tem_cartao = rng.random(n) < 0.30
    qtd = np.where(tem_cartao, rng.choice([1, 2, 3], n, p=[.7, .22, .08]), 0)
    linhas = []
    for i in np.flatnonzero(qtd):
        for j in range(qtd[i]):
            ativo = rng.random() < 0.9
            linhas.append((cpf_fmt[i], f"C{i:06d}{j}", "ATIVO" if ativo else rng.choice(["CANCELADO", "BLOQUEADO"]),
                           "00 - DESBLOQUEADO" if ativo or rng.random() < .5 else "01 - BLOQUEADO",
                           rng.choice(["FISICO", "FISICO", "FISICO", "MULTIPLO"], p=[.5, .25, .15, .1]),
                           rng.choice(["M", "M", "M", "C"]),
                           float(np.round(rng.lognormal(8.3, .6), -2)), rng.random() < .05,
                           hoje - pd.Timedelta(days=1)))
    cartoes = pd.DataFrame(linhas, columns=["cpf_cnpj", "id_cartao", "status_cartao", "bloq_plastico",
                                            "tipo_cartao", "funcionalidade", "limite", "inadimplente",
                                            "data_fotografia"])
    dormente = rng.random(len(cartoes)) < 0.14
    churn_cartao = pd.DataFrame({
        "id_cartao": cartoes["id_cartao"], "flag_churn_cartao": dormente.astype(int),
        "flag_pre_churn_cartao": (dormente | (rng.random(len(cartoes)) < .10)).astype(int),
        "data_fotografia": hoje - pd.Timedelta(days=2)})
    churn_cartao = churn_cartao.sample(frac=0.98, random_state=1)  # alguns cartões sem registro

    em_churn = rng.random(n) < 0.08
    churn_assoc = pd.DataFrame({"cpf_cnpj": cpf_fmt[em_churn | (rng.random(n) < .30)]})
    churn_assoc["flag_churn"] = em_churn[churn_assoc.index].astype(int)
    churn_assoc["data_fotografia"] = hoje - pd.Timedelta(days=2)

    base = rng.random(n) < 0.94
    prob = np.clip(rng.beta(2.2, 3.5, n) + em_churn * .15, 0, 1)
    partes = []
    for fam, prod, f in [("CARTAO", "CARTAO_CREDITO", 1), ("CARTAO", "USO_CARTAO_CREDITO", .4),
                         ("CARTAO", "CARTAO_ADICIONAL", .25), ("CARTAO", "CARTAO_UPGRADE", .15),
                         ("SEGURO", "SEGURO_VIDA", .5), ("CONSORCIO", "CONSORCIO_AUTO", .3)]:
        m = base & (rng.random(n) < f)
        partes.append(pd.DataFrame({"cpf_cnpj": cpf_fmt[m], "des_familia_normalizado": fam,
                                    "des_produto_normalizado": prod,
                                    "prob_cartao": np.round(np.clip(prob[m] + rng.normal(0, .08, m.sum()), 0, 1), 3),
                                    "data_fotografia": hoje}))
    propensao = pd.concat(partes, ignore_index=True)

    quem = em_churn & ~tem_cartao | (rng.random(n) < .15)
    inad = pd.DataFrame({"cpf_cnpj": cpf_fmt[quem & (rng.random(n) < .96)]})
    inad["prob_inadimplencia"] = np.round(rng.beta(1.2, 9, len(inad)), 3)
    return {"cartoes": cartoes, "propensao": propensao, "churn_associado": churn_assoc,
            "churn_cartao": churn_cartao, "inadimplencia": inad}


def _preencher(col: str, n: int, rng: np.random.Generator, hoje: pd.Timestamp):
    """Valor fictício plausível para colunas que o pipeline não usa, pelo prefixo do nome."""
    if col.startswith("data_"):
        return (hoje - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    if col.startswith(("flg_", "mastercard_", "visa_")):
        return rng.integers(0, 2, n)
    if col.startswith(("qtd_", "total_qtd_", "cod_")):
        return rng.integers(0, 40, n)
    if col.startswith("num_slope"):
        return np.round(rng.normal(0, 1, n), 4)
    if col.startswith(("vlr_", "num_", "max_", "total_")):
        return np.round(rng.lognormal(7, 1, n), 2)
    if col.startswith(("tpo_", "porte_")):
        return rng.choice(["PF", "PJ"], n, p=[.9, .1])
    return rng.choice([f"{col.upper()}_A", f"{col.upper()}_B", f"{col.upper()}_C"], n)


def _montar(base: pd.DataFrame, colunas: list[str], rng, hoje) -> pd.DataFrame:
    df = pd.DataFrame({c: base[c] if c in base else _preencher(c, len(base), rng, hoje) for c in colunas})
    return df[colunas]


def gerar_denodo(t: dict[str, pd.DataFrame], seed: int = 7, hoje: pd.Timestamp | None = None) -> dict[str, pd.DataFrame]:
    """Converte as tabelas de gerar() para o formato das 4 consultas de sql.py (mesmas colunas)."""
    from sql import COLUNAS  # sql.py na raiz: a lista de colunas é a mesma das consultas
    rng = np.random.default_rng(seed + 1)
    hoje = hoje or pd.Timestamp.today().normalize()
    meses = [int((hoje - pd.DateOffset(months=m)).strftime("%Y%m")) for m in (2, 1, 0)]

    # histórico: cartão ativo aparece até o mês atual; cancelado/bloqueado sai antes
    c = t["cartoes"].merge(t["churn_cartao"].drop(columns="data_fotografia"), on="id_cartao", how="left")
    c[["flag_churn_cartao", "flag_pre_churn_cartao"]] = c[["flag_churn_cartao", "flag_pre_churn_cartao"]].fillna(0)
    ativo = (c["status_cartao"].eq("ATIVO") & c["bloq_plastico"].eq("00 - DESBLOQUEADO")
             & c["tipo_cartao"].eq("FISICO") & c["funcionalidade"].eq("M"))
    ultimo = np.where(ativo, 2, rng.integers(0, 2, len(c)))
    partes = []
    for i, am in enumerate(meses):
        m = c[ultimo >= i]
        fim = i == 2
        prob = np.where(m["flag_churn_cartao"].eq(1), rng.uniform(.75, .99, len(m)),
                        np.where(m["flag_pre_churn_cartao"].eq(1), rng.uniform(.5, .75, len(m)),
                                 rng.uniform(.01, .45, len(m))))
        partes.append(pd.DataFrame({
            "ano_mes": am, "num_cartao": m["id_cartao"].str[1:], "cpf_cnpj": m["cpf_cnpj"],
            "num_proba_churn": np.round(prob, 4),
            "flg_churn_binario": (m["flag_churn_cartao"].eq(1) & fim).astype(int).values,
            "des_faixa_churn": np.select([prob >= .75, prob >= .5], ["ALTA", "MEDIA"], "BAIXA"),
            "vlr_limite_total": m["limite"].values,
            "tpo_funcionalidade": np.where(m["funcionalidade"].eq("M"), "MULTIPLO", "CREDITO"),
            "des_produto": "CARTAO_CREDITO"}))
    hist = pd.concat(partes, ignore_index=True)

    ca = t["churn_associado"]
    score = np.where(ca["flag_churn"].eq(1), rng.uniform(.5, .98, len(ca)), rng.uniform(.01, .49, len(ca)))
    ca = ca.assign(ano_mes=meses[-1], score_prob_churn=np.round(score, 4),
                   des_categoria_prob_churn=np.where(score >= .5, "ALTA", "BAIXA"))

    p = t["propensao"]
    p = p[p["des_familia_normalizado"].eq("CARTAO")]  # a consulta filtra a família CARTAO
    p = p.assign(ano_mes=meses[-1], des_tipo_familia_normalizado=p["des_familia_normalizado"],
                 des_produto=p["des_produto_normalizado"], vlr_score_normalizado=p["prob_cartao"],
                 vlr_score_raw=np.round(p["prob_cartao"] * 1000, 1),
                 flg_propenso=(p["prob_cartao"] >= .5).astype(int),
                 data_execucao=p["data_fotografia"].dt.strftime("%Y-%m-%d"))

    i = t["inadimplencia"]
    i = i.assign(ano_mes=meses[-1], num_score_inadimplencia=i["prob_inadimplencia"],
                 des_score_inadimplencia=np.where(i["prob_inadimplencia"] > .15, "ALTO", "BAIXO"))

    bases = {"df_propensao_cartao": p, "df_churn_assoc": ca, "df_churn_cartoes_historico": hist,
             "df_propensao_inad_cartoes": i}
    return {nome: _montar(b.reset_index(drop=True), COLUNAS[nome], rng, hoje) for nome, b in bases.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--saida", default="data/ficticio")
    ap.add_argument("--saida-denodo", default="data/ficticio_denodo")
    a = ap.parse_args()
    tabelas = gerar(a.n)
    for pasta, conjunto in [(a.saida, tabelas), (a.saida_denodo, gerar_denodo(tabelas))]:
        Path(pasta).mkdir(parents=True, exist_ok=True)
        for nome, d in conjunto.items():
            d.to_csv(Path(pasta) / f"{nome}.csv", index=False, sep=";", encoding="utf-8-sig")
            print(f"{pasta}/{nome}: {len(d):,} linhas".replace(",", "."))
