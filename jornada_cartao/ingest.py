"""Ingestão e qualidade. Para trocar CSV por SQL, só estas funções mudam."""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from .config import Config

log = logging.getLogger("jornada_cartao")


def normalizar_chave(s: pd.Series) -> pd.Series:
    """Só dígitos; até 11 -> CPF (11), acima -> CNPJ (14). Vazio vira NA."""
    d = s.astype("string").str.replace(r"\D", "", regex=True)
    d = d.where(d.str.len() > 0)
    return d.where(d.str.len() > 11, d.str.zfill(11)).where(d.str.len() <= 11, d.str.zfill(14))


def carregar_csv(caminho: str | Path) -> pd.DataFrame:
    return pd.read_csv(caminho, sep=None, engine="python", dtype=str, encoding="utf-8-sig")


def validar(df: pd.DataFrame, nome: str, cfg: Config, obrigatorias: list[str],
            chave: str | None = None, unica: bool = False, vazia_ok: bool = False) -> pd.DataFrame:
    chave = chave or cfg.chave
    faltando = [c for c in {chave, *obrigatorias} if c not in df.columns]
    if faltando:
        raise ValueError(f"[{nome}] colunas ausentes: {sorted(faltando)}")
    if df.empty and not vazia_ok:
        raise ValueError(f"[{nome}] base vazia")
    df = df.copy()
    if chave == cfg.chave:
        df[chave] = normalizar_chave(df[chave])
    nulos = int(df[chave].isna().sum())
    if len(df) and nulos / len(df) > 0.05:
        raise ValueError(f"[{nome}] {nulos} chaves nulas ({nulos/len(df):.0%}): abortando")
    if nulos:
        log.warning("[%s] %d linhas sem chave removidas", nome, nulos)
        df = df.dropna(subset=[chave])
    if unica and df.duplicated(chave).any():
        log.warning("[%s] %d chaves duplicadas; mantendo a última", nome, int(df.duplicated(chave).sum()))
        df = df.drop_duplicates(chave, keep="last")
    return df


def tipar(df: pd.DataFrame, numericas: list[str] = (), booleanas: list[str] = (),
          datas: list[str] = ()) -> pd.DataFrame:
    df = df.copy()
    for c in numericas:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c].str.replace(",", ".", regex=False), errors="coerce")
    for c in booleanas:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip().str.lower().isin(["1", "1.0", "true", "sim", "s"])
    for c in datas:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def salvar_snapshot(df: pd.DataFrame, pasta: str | Path, nome: str, data: str) -> Path:
    """Propensão e churn não têm histórico: guarda uma partição por data (dt=AAAA-MM-DD)."""
    p = Path(pasta) / nome / f"dt={data}"
    p.mkdir(parents=True, exist_ok=True)
    f = p / "dados.csv"
    df.to_csv(f, index=False, sep=";", encoding="utf-8-sig")
    return f
