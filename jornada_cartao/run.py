"""Orquestração e CLI.  python -m jornada_cartao.run --entrada data/ficticio --saida saida"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from . import audit, enrich, ingest, output, rules, state
from .config import Config, carregar_config

log = logging.getLogger("jornada_cartao")


def executar(cartoes, propensao, churn_assoc, churn_cartao, inad, cfg: Config,
             historico: pd.DataFrame | None = None, data_exec: pd.Timestamp | None = None) -> dict:
    data_exec = data_exec or pd.Timestamp.today().normalize()
    vol = {"cartões": len(cartoes), "propensão": len(propensao), "churn do associado": len(churn_assoc),
           "churn de cartão": len(churn_cartao), "inadimplência": len(inad)}

    cartoes = ingest.validar(cartoes, "cartoes", cfg, [cfg.col_cartao_id, *cfg.filtros_ativo, cfg.col_limite])
    cartoes = ingest.tipar(cartoes, [cfg.col_limite], [cfg.col_inadimplente], [cfg.col_data_cartoes])
    propensao = ingest.validar(propensao, "propensao", cfg, [cfg.col_familia, cfg.col_produto])
    propensao = ingest.tipar(propensao, [cfg.col_prop_cartao] if cfg.col_prop_cartao else [], [], [cfg.col_data_propensao])
    churn_assoc = ingest.validar(churn_assoc, "churn_associado", cfg, [cfg.col_churn], unica=True)
    churn_assoc = ingest.tipar(churn_assoc, [], [cfg.col_churn], [cfg.col_data_churn])
    churn_cartao = ingest.validar(churn_cartao, "churn_cartao", cfg,
                                  [cfg.col_churn_cartao, cfg.col_pre_churn_cartao],
                                  chave=cfg.col_cartao_id, unica=True)
    churn_cartao = ingest.tipar(churn_cartao, [], [cfg.col_churn_cartao, cfg.col_pre_churn_cartao])
    inad = ingest.validar(inad, "inadimplencia", cfg, [cfg.col_pd], unica=True, vazia_ok=True)  # vazia: toda oferta fica SEM_SCORE_INAD
    inad = ingest.tipar(inad, [cfg.col_pd])

    estado = state.resumir_cartoes(cartoes, churn_cartao, cfg)
    prop = rules.preparar_propensao(propensao, cfg)
    df = rules.classificar(estado, prop, churn_assoc, cfg)
    df = enrich.enriquecer_reativacao(df, cfg)
    df = enrich.enriquecer_oferta(df, inad, cfg)
    df = output.decidir_envio(df)
    df = output.aplicar_supressao(df, historico, data_exec, cfg)
    df = output.calcular_prioridade(df)
    df = output.aplicar_controle(df, cfg)

    datas = {"cartões": cartoes[cfg.col_data_cartoes].max() if cfg.col_data_cartoes in cartoes else pd.NaT,
             "propensão": propensao[cfg.col_data_propensao].max() if cfg.col_data_propensao in propensao else pd.NaT,
             "churn": churn_assoc[cfg.col_data_churn].max() if cfg.col_data_churn in churn_assoc else pd.NaT}
    df["data_ref_cartoes"], df["data_ref_propensao"], df["data_ref_churn"] = (
        datas["cartões"], datas["propensão"], datas["churn"])
    df["data_execucao"], df["versao_regra"] = data_exec, cfg.versao_regra
    for c in ["acao", "motivo_reativacao", "status_oferta", "motivo_bloqueio"]:
        df[c] = df[c].fillna("")

    ativos_sem_churn_cartao = int((~churn_cartao[cfg.col_churn_cartao].isna()).sum())
    cobertura = {
        "associados na propensão também no churn do associado":
            f"{df.loc[df.presente_propensao, 'presente_churn_assoc'].mean():.1%}",
        "associados com cartão também na propensão":
            f"{df.loc[df.presente_cartoes, 'presente_propensao'].mean():.1%}",
        "cartões com registro de churn de cartão": f"{ativos_sem_churn_cartao:,}".replace(",", "."),
    }
    avisos = audit.defasagens(datas, data_exec, cfg)
    return {"df": df, "relatorio": audit.relatorio(df, vol, datas, avisos, cobertura, data_exec, cfg),
            "amostras": audit.amostras(df, cfg), "avisos": avisos, "funil": audit.funil(df)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pipeline de jornadas de cartão (beta)")
    ap.add_argument("--fonte", choices=["csv", "denodo"], default="csv",
                    help="csv: 5 CSVs no formato do pipeline; denodo: 4 DataFrames de sql.py")
    ap.add_argument("--entrada", default=None,
                    help="padrão: data/ficticio (csv) ou output (denodo)")
    ap.add_argument("--consultar-denodo", action="store_true",
                    help="com --fonte denodo: executa as consultas de sql.py e grava em --entrada")
    ap.add_argument("--saida", default="saida")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--historico-envios", default=None)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = carregar_config(a.config)
    e = Path(a.entrada or ("output" if a.fonte == "denodo" else "data/ficticio"))
    if a.fonte == "denodo":
        from . import fonte_denodo
        if a.consultar_denodo:
            import sql  # sql.py na raiz do projeto
            brutos = sql.extrair(e)
        else:
            brutos = fonte_denodo.ler_pasta(e)
        entradas, cfg = fonte_denodo.converter(brutos, cfg)
    else:
        entradas = {n: ingest.carregar_csv(e / f"{n}.csv")
                    for n in ["cartoes", "propensao", "churn_associado", "churn_cartao", "inadimplencia"]}
    hist = pd.read_csv(a.historico_envios, sep=None, engine="python", dtype=str) if a.historico_envios and Path(a.historico_envios).exists() else None
    r = executar(entradas["cartoes"], entradas["propensao"], entradas["churn_associado"],
                 entradas["churn_cartao"], entradas["inadimplencia"], cfg, hist)
    arqs = output.exportar(r["df"], a.saida)
    (Path(a.saida) / "relatorio.md").write_text(r["relatorio"], encoding="utf-8")
    r["amostras"].to_csv(Path(a.saida) / "amostras_conferencia.csv", index=False, sep=";", encoding="utf-8-sig")
    log.info("Funil: %s", r["funil"]["por_jornada"])
    log.info("Enviar ao comercial: %d | arquivos em %s", r["funil"]["enviar"], a.saida)
    return r


if __name__ == "__main__":
    main()
