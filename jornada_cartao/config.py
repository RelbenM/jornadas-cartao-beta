"""Configuração central. Todo valor de negócio vive aqui (ou em config.yaml)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml


@dataclass
class Config:
    chave: str = "cpf_cnpj"
    col_cartao_id: str = "id_cartao"
    versao_regra: str = "beta-1"

    # cartão ativo: todas as igualdades precisam valer
    filtros_ativo: dict = field(default_factory=lambda: {
        "status_cartao": "ATIVO", "bloq_plastico": "00 - DESBLOQUEADO",
        "tipo_cartao": "FISICO", "funcionalidade": "M"})
    col_limite: str = "limite"
    col_inadimplente: str = "inadimplente"
    col_data_cartoes: str = "data_fotografia"

    # propensão: uma linha por associado x produto
    col_familia: str = "des_familia_normalizado"
    col_produto: str = "des_produto_normalizado"
    familia_cartao: str = "CARTAO"
    col_prop_cartao: str | None = "prob_cartao"
    corte_prop_cartao: float = 0.5   # score de propensão (decimal, 0-1): só atua em quem tem score > corte
    produtos_upgrade: tuple = ("CARTAO_UPGRADE",)
    produtos_oferta: tuple | None = None
    col_data_propensao: str = "data_fotografia"

    # churn
    col_churn: str = "flag_churn"
    col_churn_cartao: str = "flag_churn_cartao"
    col_pre_churn_cartao: str = "flag_pre_churn_cartao"
    col_data_churn: str = "data_fotografia"

    # inadimplência (modelo extra, só oferta)
    col_pd: str = "prob_inadimplencia"
    corte_pd: float = 0.15

    # fonte Denodo (--fonte denodo): a base não traz status/bloqueio/tipo do plástico;
    # cartão ativo = presente no mês mais recente do histórico (acrescente "funcionalidade" se quiser filtrar)
    filtros_ativo_denodo: dict = field(default_factory=lambda: {"status_cartao": "ATIVO"})
    col_score_propensao_denodo: str = "vlr_score_normalizado"  # coluna de score de propensão (decimal)
    corte_churn_assoc: float = 0.5       # score_prob_churn >= corte => associado em churn
    corte_pre_churn_cartao: float = 0.5  # num_proba_churn >= corte => pré-churn de cartão (informativo)

    # operação
    dias_supressao: int = 30
    defasagem_max_dias: int = 3
    controle_ativo: bool = False
    controle_pct: float = 0.10
    semente: int = 42
    amostra_por_jornada: int = 20


def carregar_config(caminho: str | Path | None = None) -> Config:
    cfg = Config()
    if caminho and Path(caminho).exists():
        dados = yaml.safe_load(Path(caminho).read_text(encoding="utf-8")) or {}
        validos = {f.name for f in fields(Config)}
        desconhecidos = set(dados) - validos
        if desconhecidos:
            raise ValueError(f"Chaves desconhecidas no config: {sorted(desconhecidos)}")
        for k, v in dados.items():
            setattr(cfg, k, tuple(v) if isinstance(v, list) else v)
    return cfg
