import pandas as pd
import pytest

from jornada_cartao import audit, ingest, output, rules, state
from jornada_cartao.config import Config
from jornada_cartao.run import executar

ATIVO = dict(status_cartao="ATIVO", bloq_plastico="00 - DESBLOQUEADO", tipo_cartao="FISICO",
             funcionalidade="M", limite="5000", inadimplente="0", data_fotografia="2026-12-11")
F, P = "des_familia_normalizado", "des_produto_normalizado"


def cart(cpf, cid, **kw):
    return {"cpf_cnpj": cpf, "id_cartao": cid, **{**ATIVO, **kw}}


def pr(cpf, prod, p, fam="CARTAO"):
    return {"cpf_cnpj": cpf, F: fam, P: prod, "prob_cartao": str(p), "data_fotografia": "2026-12-12"}


def rodar(cartoes, props, churn, churn_cartao, inad, **kw):
    ca = lambda rows, cols: pd.DataFrame(rows, columns=cols)
    df = executar(
        pd.DataFrame(cartoes), pd.DataFrame(props),
        ca([{"cpf_cnpj": c, "flag_churn": "1", "data_fotografia": "2026-12-10"} for c in churn], ["cpf_cnpj", "flag_churn", "data_fotografia"]),
        pd.DataFrame(churn_cartao, columns=["id_cartao", "flag_churn_cartao", "flag_pre_churn_cartao"]),
        ca([{"cpf_cnpj": c, "prob_inadimplencia": str(p)} for c, p in inad], ["cpf_cnpj", "prob_inadimplencia"]),
        Config(), data_exec=pd.Timestamp("2026-12-12"), **kw)["df"]
    return df.assign(cpf_cnpj=df["cpf_cnpj"].str.lstrip("0")).set_index("cpf_cnpj")


@pytest.fixture
def cenarios():
    cartoes = [cart("1", "a1"), cart("2", "a2"), cart("3", "a3"), cart("4", "a4", status_cartao="CANCELADO"),
               cart("7", "a7"), cart("8", "a8"), cart("8", "a9"), cart("9", "b1", inadimplente="1"),
               cart("10", "c1"), cart("11", "d1")]
    props = [pr("1", "CARTAO_UPGRADE", .8), pr("1", "USO_CARTAO_CREDITO", .9), pr("2", "CARTAO_CREDITO", .2),
             pr("3", "CARTAO_CREDITO", .8), pr("4", "CARTAO_CREDITO", .9), pr("5", "CARTAO_CREDITO", .9),
             pr("6", "CARTAO_CREDITO", .9), pr("7", "SEGURO_VIDA", .9, "SEGURO"), pr("9", "CARTAO_CREDITO", .1),
             pr("12", "CARTAO_CREDITO", .9)]
    churn = ["1", "2", "4", "5", "6", "9", "10"]
    cc = [("a7", "1", "1"), ("a8", "1", "1"), ("a9", "0", "0"), ("a3", "0", "1"), ("c1", "1", "1")]
    return rodar(cartoes, props, churn, cc, [("4", .05), ("5", .40)])


def test_upgrade_vem_do_produto(cenarios):
    assert cenarios.loc["1", "jornada"] == "REATIVACAO" and cenarios.loc["1", "acao"] == "UPGRADE_CARTAO"


def test_majoracao_quando_produto_nao_e_upgrade(cenarios):
    assert cenarios.loc["2", "acao"] == "MAJORACAO_LIMITE" and cenarios.loc["2", "enviar_comercial"]


def test_ignorar_ativo_com_propensao(cenarios):
    assert cenarios.loc["3", "jornada"] == "IGNORAR_ATIVO" and not cenarios.loc["3", "enviar_comercial"]


def test_oferta_por_risco(cenarios):
    assert cenarios.loc["4", "status_oferta"] == "ELEGIVEL" and cenarios.loc["4", "enviar_comercial"]
    assert cenarios.loc["5", "status_oferta"] == "BLOQUEADO_RISCO"
    assert cenarios.loc["6", "status_oferta"] == "SEM_SCORE_INAD" and not cenarios.loc["6", "enviar_comercial"]


def test_outra_familia_ignorada_e_churn_de_cartao_isolado(cenarios):
    assert cenarios.loc["7", "jornada"] == "REATIVACAO" and cenarios.loc["7", "motivo_reativacao"] == "CHURN_CARTAO"


def test_dois_cartoes_um_transacionando_nao_e_churn_de_cartao(cenarios):
    assert cenarios.loc["8", "jornada"] == "SEM_ACAO" and not cenarios.loc["8", "em_churn_cartao"]


def test_majoracao_bloqueada_para_inadimplente(cenarios):
    assert cenarios.loc["9", "motivo_bloqueio"] == "INADIMPLENTE_ATUAL" and not cenarios.loc["9", "enviar_comercial"]


def test_ambos_tem_prioridade(cenarios):
    assert cenarios.loc["10", "motivo_reativacao"] == "AMBOS"
    r = cenarios[cenarios.jornada == "REATIVACAO"].dropna(subset=["prioridade"])
    assert r.loc["10", "prioridade"] == 1


def test_pre_churn_nao_gera_jornada(cenarios):
    assert cenarios.loc["3", "em_pre_churn_cartao"] and cenarios.loc["3", "jornada"] != "REATIVACAO"


def test_nova_oferta_nunca_envia(cenarios):
    assert cenarios.loc["12", "jornada"] == "BUSCAR_NOVA_OFERTA"
    assert not cenarios[cenarios.jornada == "BUSCAR_NOVA_OFERTA"]["enviar_comercial"].any()


def test_funil_fecha_e_chave_unica(cenarios):
    f = audit.funil(cenarios.reset_index().assign(cpf_cnpj=lambda d: d.cpf_cnpj.str.zfill(11)))
    assert sum(f["por_jornada"].values()) == f["total"]


def test_chaves_com_formatos_diferentes():
    s = ingest.normalizar_chave(pd.Series(["123.456.789-01", "12345678901", "1234567890", "12.345.678/0001-95"]))
    assert s.tolist() == ["12345678901", "12345678901", "01234567890", "12345678000195"]


def test_supressao_por_historico():
    cartoes = [cart("1", "a1")]
    props = [pr("1", "CARTAO_CREDITO", .9)]
    hist = pd.DataFrame({"cpf_cnpj": ["00000000001"], "jornada": ["REATIVACAO"], "data_execucao": ["2026-12-05"]})
    df = rodar(cartoes, props, ["1"], [("a1", "0", "0")], [], historico=hist)
    assert df.loc["1", "motivo_bloqueio"] == "SUPRESSAO_RECENTE" and not df.loc["1", "enviar_comercial"]


def test_coluna_obrigatoria_ausente_interrompe():
    with pytest.raises(ValueError):
        ingest.validar(pd.DataFrame({"x": ["1"]}), "teste", Config(), ["y"])


def test_controle_reprodutivel():
    from jornada_cartao.output import aplicar_controle
    cfg = Config(); cfg.controle_ativo = True
    d = pd.DataFrame({"enviar_comercial": [True] * 200})
    assert aplicar_controle(d.copy(), cfg)["grupo"].equals(aplicar_controle(d.copy(), cfg)["grupo"])


# ───────────────────────── fonte Denodo (sql.py) com dados fictícios no mesmo formato
def test_denodo_ficticio_reproduz_funil_da_fonte_csv():
    from gerar_dados_ficticios import gerar, gerar_denodo
    from jornada_cartao import fonte_denodo
    from sql import COLUNAS
    hoje = pd.Timestamp("2026-12-12")
    t = gerar(3000, hoje=hoje)
    brutos = gerar_denodo(t, hoje=hoje)
    assert {n: list(d.columns) for n, d in brutos.items()} == COLUNAS  # mesmas colunas das consultas
    texto = lambda d: d.astype(str)
    entradas, cfg = fonte_denodo.converter({n: texto(d) for n, d in brutos.items()}, Config())
    r_den = executar(*(entradas[n] for n in ["cartoes", "propensao", "churn_associado", "churn_cartao",
                                             "inadimplencia"]), cfg, data_exec=hoje)
    r_csv = executar(*(texto(t[n]) for n in ["cartoes", "propensao", "churn_associado", "churn_cartao",
                                             "inadimplencia"]), Config(), data_exec=hoje)
    assert r_den["funil"]["por_jornada"] == r_csv["funil"]["por_jornada"]


def test_denodo_aceita_colunas_sem_underscore_e_score_0_100():
    from jornada_cartao import fonte_denodo
    df = pd.DataFrame({"CPFCNPJ": ["1"], "scoreprobchurn": ["87,5"], "dataatualizacao": ["2026-12-10"]})
    a = fonte_denodo.padronizar(df, fonte_denodo.COLS_CHURN_ASSOC, "t")
    assert list(a.columns) == fonte_denodo.COLS_CHURN_ASSOC
    assert fonte_denodo._prob(a["score_prob_churn"], "t").iloc[0] == pytest.approx(.875)


def test_score_de_propensao_so_atua_acima_de_050():
    cartoes = [cart("1", "a1"), cart("2", "a2")]
    props = [pr("1", "CARTAO_UPGRADE", .3), pr("1", "CARTAO_CREDITO", .7),   # upgrade com score baixo
             pr("2", "CARTAO_UPGRADE", .51), pr("3", "CARTAO_CREDITO", .5)]  # 3: exatamente 0,50 não atua
    df = rodar(cartoes, props, ["1", "2", "3"], [("a1", "0", "0"), ("a2", "0", "0")], [("3", .01)])
    assert df.loc["1", "acao"] == "MAJORACAO_LIMITE" and df.loc["1", "qtd_produtos_acima_corte"] == 1
    assert df.loc["2", "acao"] == "UPGRADE_CARTAO"
    assert not df.loc["3", "tem_propensao"] and df.loc["3", "jornada"] == "SEM_ACAO"


def test_caminho_sql_ponta_a_ponta_com_banco_simulado():
    """Simula o Denodo com SQLite (tabelas com nomes SEM underscore): sql.extrair deve cair na
    versão compacta das consultas e o pipeline deve rodar sobre o resultado."""
    import sqlite3
    import sql
    from gerar_dados_ficticios import gerar, gerar_denodo
    from jornada_cartao import fonte_denodo
    hoje = pd.Timestamp("2026-12-12")
    brutos = gerar_denodo(gerar(2000, hoje=hoje), hoje=hoje)
    conn = sqlite3.connect(":memory:")
    for nome, (tabela, _, _) in sql._ARGS.items():
        d = brutos[nome].rename(columns=lambda c: c.replace("_", ""))
        if nome == "df_churn_cartoes_historico":
            d = d.assign(filtroanomesinicial=sql.ANOMES_INICIAL, filtroanomesfinal=sql.ANOMES_FINAL)
        d.to_sql(tabela.replace("_", ""), conn, index=False)
    extraidos = sql.extrair(conn=conn, salvar=False)
    assert {n: len(d) for n, d in extraidos.items()} == {n: len(d) for n, d in brutos.items()}
    entradas, cfg = fonte_denodo.converter(extraidos, Config())
    r = executar(*(entradas[n] for n in ["cartoes", "propensao", "churn_associado", "churn_cartao",
                                         "inadimplencia"]), cfg, data_exec=hoje)
    assert r["funil"]["total"] > 0 and r["funil"]["por_jornada"]["REATIVACAO"] > 0
