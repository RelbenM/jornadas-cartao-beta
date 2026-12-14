"""Gera tabelas FICTÍCIAS no formato das bases reais. Nenhum dado real.
Uso: python gerar_dados_ficticios.py [--n 20000] [--saida data/ficticio]"""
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--saida", default="data/ficticio")
    a = ap.parse_args()
    Path(a.saida).mkdir(parents=True, exist_ok=True)
    for nome, d in gerar(a.n).items():
        d.to_csv(Path(a.saida) / f"{nome}.csv", index=False, sep=";", encoding="utf-8-sig")
        print(f"{nome}: {len(d):,} linhas".replace(",", "."))
