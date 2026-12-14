"""
Funções de dados do painel executivo de jornadas de cartão.

Sem dependência de Streamlit: dá para testar e reutilizar em qualquer lugar.
Entrada: o DataFrame final do pipeline (uma linha por associado).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

JORNADAS = ["REATIVACAO", "OFERTA", "BUSCAR_NOVA_OFERTA", "IGNORAR_ATIVO", "SEM_ACAO"]
ROTULOS = {
    "REATIVACAO": "Reativação",
    "OFERTA": "Oferta",
    "BUSCAR_NOVA_OFERTA": "Nova oferta (rótulo)",
    "IGNORAR_ATIVO": "Ignorar (ativo)",
    "SEM_ACAO": "Sem ação",
}
CORES = {
    "REATIVACAO": "#0F6E56",
    "OFERTA": "#1D9E75",
    "BUSCAR_NOVA_OFERTA": "#BA7517",
    "IGNORAR_ATIVO": "#888780",
    "SEM_ACAO": "#B4B2A9",
}
ROTULOS_MOTIVO = {
    "CHURN_ASSOCIADO": "Churn do associado",
    "CHURN_CARTAO": "Churn de cartão",
    "AMBOS": "Ambos",
}
ROTULOS_ACAO = {"UPGRADE_CARTAO": "Upgrade de cartão", "MAJORACAO_LIMITE": "Majoração de limite"}
ROTULOS_OFERTA = {
    "ELEGIVEL": "Elegível",
    "BLOQUEADO_RISCO": "Bloqueada por risco",
    "SEM_SCORE_INAD": "Sem score de inadimplência",
}

OBRIGATORIAS = ["cpf_cnpj", "jornada", "enviar_comercial"]
TEXTO = ["acao", "motivo_reativacao", "status_oferta", "motivo_bloqueio"]
BOOLEANAS = ["enviar_comercial", "tem_cartao_ativo", "em_churn_associado", "em_churn_cartao",
             "em_pre_churn_cartao", "inadimplente_atual", "tem_propensao",
             "presente_cartoes", "presente_propensao", "presente_churn_assoc"]
DATAS = ["data_ref_cartoes", "data_ref_propensao", "data_ref_churn", "data_execucao"]


# ───────────────────────── preparo ─────────────────────────
def normalizar(df: pd.DataFrame) -> pd.DataFrame:
    """Garante colunas e tipos mínimos. Colunas opcionais ausentes são ignoradas."""
    faltando = [c for c in OBRIGATORIAS if c not in df.columns]
    if faltando:
        raise ValueError(f"Colunas obrigatórias ausentes: {faltando}")
    df = df.copy()
    df["cpf_cnpj"] = df["cpf_cnpj"].astype(str).str.replace(r"\D", "", regex=True)
    for c in TEXTO:
        df[c] = df[c].fillna("").astype(str) if c in df.columns else ""
    for c in BOOLEANAS:
        if c in df.columns:
            df[c] = df[c].map(lambda v: str(v).strip().lower() in ("true", "1", "1.0", "sim"))
    for c in DATAS:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def mascarar_documento(s: pd.Series) -> pd.Series:
    """CPF: ***.456.789-** ; CNPJ: só os 4 últimos dígitos."""
    def m(d: str) -> str:
        d = str(d)
        if len(d) == 11:
            return f"***.{d[3:6]}.{d[6:9]}-**"
        return "*" * max(len(d) - 4, 0) + d[-4:]
    return s.map(m)


# ───────────────────────── indicadores ─────────────────────────
def kpis(df: pd.DataFrame) -> dict:
    j = df["jornada"]
    enviar = df["enviar_comercial"]
    reativ = j.eq("REATIVACAO")
    oferta = j.eq("OFERTA")
    bloq_reativ = reativ & ~enviar
    bloq_oferta = oferta & ~enviar
    return {
        "total": len(df),
        "enviar": int(enviar.sum()),
        "reativacao": int(reativ.sum()),
        "reativacao_enviar": int((reativ & enviar).sum()),
        "oferta": int(oferta.sum()),
        "oferta_elegivel": int((oferta & enviar).sum()),
        "bloqueados": int(bloq_reativ.sum() + bloq_oferta.sum()),
        "nova_oferta": int(j.eq("BUSCAR_NOVA_OFERTA").sum()),
        "ignorar": int(j.eq("IGNORAR_ATIVO").sum()),
        "sem_acao": int(j.eq("SEM_ACAO").sum()),
    }


def contagem(df: pd.DataFrame, coluna: str, rotulos: dict, ordem: list | None = None) -> pd.DataFrame:
    """Contagem por categoria (ignora vazios), com rótulo e percentual."""
    s = df.loc[df[coluna].astype(str) != "", coluna]
    vc = s.value_counts()
    ordem = ordem or list(rotulos)
    d = pd.DataFrame({"codigo": ordem})
    d["qtd"] = d["codigo"].map(vc).fillna(0).astype(int)
    d["rotulo"] = d["codigo"].map(rotulos).fillna(d["codigo"])
    tot = d["qtd"].sum()
    d["pct"] = d["qtd"] / tot if tot else 0.0
    return d


def por_jornada(df: pd.DataFrame) -> pd.DataFrame:
    d = contagem(df.assign(_j=df["jornada"]), "_j", ROTULOS, JORNADAS)
    d["cor"] = d["codigo"].map(CORES)
    d["pct"] = d["qtd"] / max(len(df), 1)
    return d


def funil(df: pd.DataFrame) -> pd.DataFrame:
    acionavel = df["jornada"].isin(["REATIVACAO", "OFERTA"]).sum()
    return pd.DataFrame({
        "etapa": ["Associados analisados", "Com jornada acionável", "Enviáveis ao comercial"],
        "qtd": [len(df), int(acionavel), int(df["enviar_comercial"].sum())],
    })


def bloqueios(df: pd.DataFrame) -> pd.DataFrame:
    """Motivos pelos quais um associado acionável NÃO vai ao comercial."""
    r = df[df["jornada"].eq("REATIVACAO") & df["motivo_bloqueio"].ne("")]
    o = df[df["jornada"].eq("OFERTA") & df["status_oferta"].isin(["BLOQUEADO_RISCO", "SEM_SCORE_INAD"])]
    linhas = {
        "Majoração bloqueada: inadimplente atual": len(r),
        "Oferta bloqueada por risco": int((o["status_oferta"] == "BLOQUEADO_RISCO").sum()),
        "Oferta sem score de inadimplência": int((o["status_oferta"] == "SEM_SCORE_INAD").sum()),
    }
    return pd.DataFrame({"rotulo": list(linhas), "qtd": list(linhas.values())})


def reconciliacao(df: pd.DataFrame) -> dict:
    soma = int(df["jornada"].isin(JORNADAS).sum())
    return {"total": len(df), "soma_jornadas": soma, "ok": soma == len(df),
            "duplicados": int(df["cpf_cnpj"].duplicated().sum())}


def frescor(df: pd.DataFrame) -> pd.DataFrame:
    """Data de cada fotografia e defasagem em dias em relação à execução."""
    if "data_execucao" not in df.columns or df["data_execucao"].isna().all():
        return pd.DataFrame(columns=["Base", "Data da fotografia", "Defasagem (dias)"])
    ref = df["data_execucao"].max()
    nomes = {"data_ref_cartoes": "Cartões", "data_ref_propensao": "Propensões",
             "data_ref_churn": "Churn"}
    linhas = []
    for col, nome in nomes.items():
        if col in df.columns and df[col].notna().any():
            d = df[col].max()
            linhas.append({"Base": nome, "Data da fotografia": d.date(),
                           "Defasagem (dias)": int((ref - d).days)})
    return pd.DataFrame(linhas)


def lista_comercial(df: pd.DataFrame) -> pd.DataFrame:
    d = df[df["enviar_comercial"]].copy()
    if "prioridade" in d.columns:
        d = d.sort_values(["jornada", "prioridade"])
    else:
        d = d.sort_values(["jornada"])
    return d


def amostra_conferencia(df: pd.DataFrame, jornada: str, n: int = 20, seed: int = 1) -> pd.DataFrame:
    d = df[df["jornada"] == jornada]
    return d.sample(min(n, len(d)), random_state=seed) if len(d) else d


# ───────────────────────── dados de demonstração ─────────────────────────
def gerar_demo(n: int = 20000, seed: int = 7) -> pd.DataFrame:
    """DataFrame sintético no mesmo formato da saída do pipeline (apenas para demonstração)."""
    rng = np.random.default_rng(seed)
    hoje = pd.Timestamp.today().normalize()
    cpf = ((np.arange(n, dtype=np.int64) * 7919 + 12345678901) % 99999999999).astype(str)
    cpf = pd.Series(cpf).str.zfill(11)

    ativo = rng.random(n) < 0.26
    churn_a = rng.random(n) < 0.07
    churn_c = ativo & (rng.random(n) < 0.14)
    pre = ativo & ~churn_c & (rng.random(n) < 0.12)
    prob_cartao = rng.beta(2.5, 4, n)
    pres_cart = ativo | (rng.random(n) < 0.35)
    pres_churn = churn_a | (rng.random(n) < 0.5)
    pres_prop = (rng.random(n) < 0.93) | ~(pres_cart | pres_churn)
    prob_cartao = np.where(pres_prop, prob_cartao, np.nan)
    tem_prop = np.nan_to_num(prob_cartao, nan=0.0) >= 0.5
    prob_up = rng.beta(2, 4, n)
    inad_atual = ativo & (rng.random(n) < 0.05)
    pd_ = rng.beta(1.2, 10, n)
    limite = np.where(ativo, np.round(rng.lognormal(8.3, 0.6, n), -2), 0.0)

    j = np.select(
        [ativo & (churn_a | churn_c), ~ativo & churn_a & tem_prop,
         ~ativo & ~churn_a & tem_prop, ativo & tem_prop],
        ["REATIVACAO", "OFERTA", "BUSCAR_NOVA_OFERTA", "IGNORAR_ATIVO"], default="SEM_ACAO")

    df = pd.DataFrame({
        "cpf_cnpj": cpf, "jornada": j,
        "tem_cartao_ativo": ativo, "qtd_cartoes_ativos": np.where(ativo, rng.integers(1, 3, n), 0),
        "limite_ativo_total": limite, "em_churn_associado": churn_a, "em_churn_cartao": churn_c,
        "em_pre_churn_cartao": pre, "inadimplente_atual": inad_atual, "tem_propensao": tem_prop,
        "presente_cartoes": pres_cart, "presente_propensao": pres_prop, "presente_churn_assoc": pres_churn,
        "prob_cartao": prob_cartao.round(3), "prob_upgrade": prob_up.round(3),
        "prob_inadimplencia": pd_.round(3),
    })
    oferta = df["jornada"].eq("OFERTA")
    sem_score = oferta & (rng.random(n) < 0.04)
    df.loc[~oferta | sem_score, "prob_inadimplencia"] = np.nan

    df["motivo_reativacao"] = np.select(
        [df.jornada.eq("REATIVACAO") & churn_a & churn_c, df.jornada.eq("REATIVACAO") & churn_a,
         df.jornada.eq("REATIVACAO") & churn_c],
        ["AMBOS", "CHURN_ASSOCIADO", "CHURN_CARTAO"], default="")
    reativ = df.jornada.eq("REATIVACAO")
    df["acao"] = np.select(
        [reativ & (prob_up >= 0.5), reativ, oferta],
        ["UPGRADE_CARTAO", "MAJORACAO_LIMITE", "OFERTA_CARTAO"], default="")
    df["motivo_bloqueio"] = np.where(df.acao.eq("MAJORACAO_LIMITE") & inad_atual, "INADIMPLENTE_ATUAL", "")
    p = df["prob_inadimplencia"]
    df["status_oferta"] = np.select(
        [oferta & p.isna(), oferta & (p > 0.15), oferta],
        ["SEM_SCORE_INAD", "BLOQUEADO_RISCO", "ELEGIVEL"], default="")
    df["enviar_comercial"] = (reativ & df.motivo_bloqueio.eq("")) | (oferta & df.status_oferta.eq("ELEGIVEL"))

    score = np.where(reativ, df.limite_ativo_total * (1 + df.prob_upgrade), df.prob_cartao)
    df["prioridade"] = (pd.Series(score, index=df.index).where(df.enviar_comercial)
                        .groupby(df.jornada).rank(ascending=False, method="first"))
    df["data_ref_cartoes"] = hoje - pd.Timedelta(days=1)
    df["data_ref_propensao"] = hoje
    df["data_ref_churn"] = hoje - pd.Timedelta(days=2)
    df["data_execucao"] = hoje
    df["versao_regra"] = "v1"
    return df


# ───────────────────────── indicadores gerenciais ─────────────────────────
def ipp(df: pd.DataFrame, denominador: int | None = None, conversao: float = 0.10) -> dict:
    """IPP = índice de penetração do produto (cartão): associados com cartão ativo / denominador.
    O denominador padrão é a base analisada; informe o oficial para o número ficar comparável.
    O IPP potencial é uma SIMULAÇÃO: cartões ativos + ofertados x conversão assumida."""
    den = int(denominador or len(df)) or 1
    ativos = int(df["tem_cartao_ativo"].sum())
    ofertados = int((df["jornada"].eq("OFERTA") & df["enviar_comercial"]).sum())
    em_risco = int(df["jornada"].eq("REATIVACAO").sum())
    nova = int(df["jornada"].eq("BUSCAR_NOVA_OFERTA").sum())
    atual = ativos / den
    potencial = (ativos + ofertados * conversao) / den
    return {"den": den, "ativos": ativos, "ofertados": ofertados, "em_risco": em_risco,
            "atual": atual, "potencial": potencial,
            "ganho_pp": (potencial - atual) * 100, "risco_pp": em_risco / den * 100,
            "nova_oferta": nova, "ganho_nova_pp": nova * conversao / den * 100}


def indicadores(df: pd.DataFrame) -> dict:
    k = kpis(df)
    acionavel = k["reativacao"] + k["oferta"]
    d = {"acionavel": acionavel, "enviar": k["enviar"], "nao_enviar": acionavel - k["enviar"],
         "aproveitamento": k["enviar"] / acionavel if acionavel else 0.0}
    reativ = df[df["jornada"].eq("REATIVACAO")]
    of = df[df["jornada"].eq("OFERTA")]
    d["limite_risco"] = float(reativ["limite_ativo_total"].sum()) if "limite_ativo_total" in df.columns else 0.0
    if "prob_inadimplencia" in df.columns:
        d["pd_media_ofertados"] = float(of.loc[of["enviar_comercial"], "prob_inadimplencia"].mean())
        d["pd_media_bloqueados"] = float(of.loc[~of["enviar_comercial"], "prob_inadimplencia"].mean())
    return d


def foram_nao_foram(df: pd.DataFrame) -> pd.DataFrame:
    linhas = []
    for j in ["REATIVACAO", "OFERTA"]:
        s = df[df["jornada"].eq(j)]
        linhas.append({"rotulo": ROTULOS[j], "status": "Foram", "qtd": int(s["enviar_comercial"].sum())})
        linhas.append({"rotulo": ROTULOS[j], "status": "Não foram", "qtd": int((~s["enviar_comercial"]).sum())})
    return pd.DataFrame(linhas)


def acoes_enviadas(df: pd.DataFrame) -> pd.DataFrame:
    m = {"UPGRADE_CARTAO": "Reativação: upgrade", "MAJORACAO_LIMITE": "Reativação: majoração",
         "OFERTA_CARTAO": "Oferta de cartão"}
    return contagem(df[df["enviar_comercial"]], "acao", m, list(m))


def limite_por_acao(df: pd.DataFrame) -> pd.DataFrame:
    r = df[df["jornada"].eq("REATIVACAO")]
    g = r.groupby("acao").agg(qtd=("cpf_cnpj", "size"), limite_total=("limite_ativo_total", "sum"),
                              limite_medio=("limite_ativo_total", "mean")).reset_index()
    g["acao"] = g["acao"].map(ROTULOS_ACAO).fillna(g["acao"])
    return g


# ───────────────────────── jornada: dados por etapa ─────────────────────────
def fontes(df: pd.DataFrame) -> pd.DataFrame:
    """Associados presentes em cada fonte. qtd = None quando a coluna de presença não existe."""
    def conta(col, derivada=None):
        if col in df.columns:
            return int(df[col].sum())
        if derivada is not None:
            return int(derivada.sum())
        return None
    deriv_prop = df["prob_cartao"].notna() if "prob_cartao" in df.columns else None
    linhas = [("Cartões", conta("presente_cartoes")),
              ("Propensões", conta("presente_propensao", deriv_prop)),
              ("Churn do associado", conta("presente_churn_assoc"))]
    d = pd.DataFrame(linhas, columns=["rotulo", "qtd"])
    d["pct"] = d["qtd"] / max(len(df), 1)
    return d


def motivadores(df: pd.DataFrame) -> pd.DataFrame:
    itens = [("Tem cartão ativo", "tem_cartao_ativo"), ("Em churn do associado", "em_churn_associado"),
             ("Em churn de cartão (90d)", "em_churn_cartao"), ("Em pré-churn de cartão (30d)", "em_pre_churn_cartao"),
             ("Com propensão a cartão", "tem_propensao"), ("Inadimplente atual", "inadimplente_atual")]
    linhas = [(r, int(df[c].sum())) for r, c in itens if c in df.columns]
    d = pd.DataFrame(linhas, columns=["rotulo", "qtd"])
    d["pct"] = d["qtd"] / max(len(df), 1)
    return d


def combinacoes(df: pd.DataFrame, top: int = 8) -> pd.DataFrame:
    cols = ["tem_cartao_ativo", "em_churn_associado", "em_churn_cartao", "tem_propensao"]
    g = df.groupby(cols + ["jornada"]).size().reset_index(name="qtd")

    def rot(r):
        p = ["Cartão ativo" if r["tem_cartao_ativo"] else "Sem cartão"]
        if r["em_churn_associado"]:
            p.append("churn assoc.")
        if r["em_churn_cartao"]:
            p.append("churn cartão")
        if r["tem_propensao"]:
            p.append("propensão")
        return " + ".join(p)
    g["rotulo"] = g.apply(rot, axis=1)
    g = g[g["jornada"] != "SEM_ACAO"].sort_values("qtd", ascending=False).head(top)
    g["cor"] = g["jornada"].map(CORES)
    return g[["rotulo", "jornada", "qtd", "cor"]].reset_index(drop=True)


def hist_pd(df: pd.DataFrame) -> pd.DataFrame:
    """Distribuição da probabilidade de inadimplência das ofertas, por status de elegibilidade."""
    of = df[df["jornada"].eq("OFERTA") & df["prob_inadimplencia"].notna()].copy()
    edges = [0, .05, .10, .15, .20, .30, .50, 1.0001]
    labels = ["0-5%", "5-10%", "10-15%", "15-20%", "20-30%", "30-50%", "50%+"]
    of["faixa"] = pd.cut(of["prob_inadimplencia"], edges, labels=labels, right=False).astype(str)
    of["status"] = of["status_oferta"].map(ROTULOS_OFERTA)
    g = of.groupby(["faixa", "status"]).size().reset_index(name="qtd")
    return g


def etapas(df: pd.DataFrame) -> list[dict]:
    """Resumo de cada etapa da jornada. Etapas sem dados ficam como indeterminadas."""
    k, i = kpis(df), indicadores(df)
    return [
        {"nome": "Levantamento da base", "resumo": f"{k['total']:,} associados".replace(",", "."), "ok": True},
        {"nome": "Classificação", "resumo": f"{i['acionavel']:,} acionáveis".replace(",", "."), "ok": True},
        {"nome": "Enriquecimento", "resumo": f"{i['nao_enviar']:,} bloqueados".replace(",", "."), "ok": True},
        {"nome": "Saída e validação", "resumo": f"{i['enviar']:,} elegíveis".replace(",", "."), "ok": True},
        {"nome": "Comercial", "resumo": "Indeterminado", "ok": False},
        {"nome": "WhatsApp", "resumo": "Indeterminado", "ok": False},
    ]
