"""Auditoria: funil de reconciliação, cobertura, defasagem e amostras para conferir no CRM."""
from __future__ import annotations

import pandas as pd

from .config import Config

JORNADAS = ["REATIVACAO", "OFERTA", "BUSCAR_NOVA_OFERTA", "IGNORAR_ATIVO", "SEM_ACAO"]


def funil(df: pd.DataFrame) -> dict:
    por = df["jornada"].value_counts().reindex(JORNADAS, fill_value=0)
    if int(por.sum()) != len(df):
        raise AssertionError(f"Funil não fecha: soma {int(por.sum())} != total {len(df)}")
    if df["cpf_cnpj"].duplicated().any():
        raise AssertionError("Há associados duplicados no DataFrame final")
    bloq = df[df["jornada"].isin(["REATIVACAO", "OFERTA"]) & ~df["enviar_comercial"]]
    motivo = bloq["motivo_bloqueio"].where(bloq["motivo_bloqueio"].ne(""), bloq["status_oferta"])
    return {"total": len(df), "por_jornada": por.to_dict(), "enviar": int(df["enviar_comercial"].sum()),
            "bloqueados": int(len(bloq)), "motivos": motivo.value_counts().to_dict()}


def defasagens(datas: dict[str, pd.Timestamp], ref: pd.Timestamp, cfg: Config) -> list[str]:
    avisos = []
    for nome, d in datas.items():
        if pd.notna(d) and (ref - d).days > cfg.defasagem_max_dias:
            avisos.append(f"{nome}: fotografia de {d:%d/%m/%Y} ({(ref - d).days} dias de defasagem)")
    return avisos


def amostras(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    partes = [df[df["jornada"] == j].sample(min(cfg.amostra_por_jornada, int((df["jornada"] == j).sum())),
                                            random_state=cfg.semente) for j in JORNADAS if (df["jornada"] == j).any()]
    return pd.concat(partes) if partes else df.head(0)


def relatorio(df: pd.DataFrame, volumes: dict, datas: dict, avisos: list[str], cobertura: dict,
              data_exec: pd.Timestamp, cfg: Config) -> str:
    f = funil(df)
    L = [f"# Relatório de execução", "", f"Execução {data_exec:%d/%m/%Y} | regra {cfg.versao_regra}", "",
         "## Bases", "", "| Base | Linhas |", "|---|---|"]
    L += [f"| {k} | {v:,} |".replace(",", ".") for k, v in volumes.items()]
    L += ["", "## Fotografias", "", "| Base | Data |", "|---|---|"]
    L += [f"| {k} | {v:%d/%m/%Y} |" for k, v in datas.items() if pd.notna(v)]
    L += [""] + [f"- ALERTA: {a}" for a in avisos]
    L += ["", "## Cobertura", ""] + [f"- {k}: {v}" for k, v in cobertura.items()]
    L += ["", "## Funil de reconciliação", "", f"Total de associados: {f['total']:,}".replace(",", "."), "",
          "| Jornada | Associados |", "|---|---|"]
    L += [f"| {j} | {n:,} |".replace(",", ".") for j, n in f["por_jornada"].items()]
    L += ["", f"- Enviar ao comercial: {f['enviar']}", f"- Bloqueados: {f['bloqueados']}"]
    L += [f"  - {m}: {n}" for m, n in f["motivos"].items()]
    L += ["", f"Reconciliação: soma das jornadas = total ({f['total']}), ok.", ""]
    return "\n".join(L)
