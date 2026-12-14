"""Página 2: jornada, uma aba por etapa (da base até o WhatsApp)."""
import pandas as pd
import streamlit as st

import painel_dados as pdx
import painel_ui as ui

df = st.session_state["df"]
mascarar = st.session_state["mascarar"]
k = pdx.kpis(df)
ind = pdx.indicadores(df)

ui.cabecalho("Jornada · da base ao WhatsApp", df, st.session_state["demo"])
ui.stepper(pdx.etapas(df))
st.write("")

abas = st.tabs(["1 · Levantamento da base", "2 · Classificação", "3 · Enriquecimento",
                "4 · Saída e validação", "5 · Comercial", "6 · WhatsApp"])

# ───────── 1. levantamento da base
with abas[0]:
    rec = pdx.reconciliacao(df)
    if rec["ok"] and rec["duplicados"] == 0:
        st.success(f"Reconciliação ok: {ui.n(rec['soma_jornadas'])} de {ui.n(rec['total'])} associados em exatamente uma jornada, sem documento duplicado.")
    else:
        st.error(f"Atenção: soma das jornadas {ui.n(rec['soma_jornadas'])} de {ui.n(rec['total'])}; duplicados: {ui.n(rec['duplicados'])}.")

    e, d = st.columns(2)
    with e:
        ui.titulo("Associados presentes em cada fonte")
        fo = pdx.fontes(df)
        ui.mostrar_grafico(ui.barras(fo.dropna(subset=["qtd"]), "rotulo", altura=140))
        if fo["qtd"].isna().any():
            st.caption("Sem a coluna de presença para: " + ", ".join(fo.loc[fo["qtd"].isna(), "rotulo"]) + ".")
        st.caption("O universo é a união das fontes: um associado pode estar em uma só.")
    with d:
        ui.titulo("Data das fotografias")
        fr = pdx.frescor(df)
        if fr.empty:
            st.caption("O arquivo não traz as datas das fotografias.")
        else:
            ui.mostrar_tabela(fr)
            if (fr["Defasagem (dias)"] > 3).any():
                st.warning("Há base com mais de 3 dias de defasagem em relação à execução.")
            else:
                st.caption("Todas as fotografias estão dentro de 3 dias da execução.")

# ───────── 2. classificação
with abas[1]:
    e, d = st.columns(2)
    with e:
        ui.titulo("Motivadores: quantos associados têm cada sinal")
        ui.mostrar_grafico(ui.barras(pdx.motivadores(df), "rotulo", altura=220))
    with d:
        ui.titulo("Associados por jornada")
        ui.mostrar_grafico(ui.barras(pdx.por_jornada(df), "rotulo", cor="cor", altura=220))
    ui.titulo("Combinações que definem a jornada (exceto sem ação)")
    ui.mostrar_grafico(ui.barras(pdx.combinacoes(df), "rotulo", cor="cor", altura=260))
    with st.expander("Regras de precedência"):
        st.markdown(
            """
| Cartão ativo | Churn associado | Churn cartão | Propensão | Jornada |
|---|---|---|---|---|
| sim | sim | qualquer | qualquer | Reativação |
| sim | não | sim | qualquer | Reativação |
| não | sim | n/a | sim | Oferta |
| não | não | n/a | sim | Nova oferta (rótulo) |
| sim | não | não | sim | Ignorar |
            """)

# ───────── 3. enriquecimento
with abas[2]:
    e, d = st.columns(2)
    with e:
        st.markdown("**Reativação (sem score de inadimplência)**")
        re_ = df[df["jornada"] == "REATIVACAO"]
        ui.titulo("Motivo")
        ui.mostrar_grafico(ui.barras(pdx.contagem(re_, "motivo_reativacao", pdx.ROTULOS_MOTIVO), "rotulo", altura=130))
        ui.titulo("Ação definida")
        ui.mostrar_grafico(ui.barras(pdx.contagem(re_, "acao", pdx.ROTULOS_ACAO,
                                                  ["UPGRADE_CARTAO", "MAJORACAO_LIMITE"]), "rotulo", altura=110))
        bloq = int(re_["motivo_bloqueio"].ne("").sum())
        st.metric("Majoração bloqueada por inadimplência atual", ui.n(bloq))
    with d:
        st.markdown("**Oferta (com probabilidade de inadimplência)**")
        ui.titulo("Distribuição do risco das ofertas")
        h = pdx.hist_pd(df)
        ordem = ["0-5%", "5-10%", "10-15%", "15-20%", "20-30%", "30-50%", "50%+"]
        ui.mostrar_grafico(ui.colunas_hist(h, ordem, ["Elegível", "Bloqueada por risco"], [ui.TEAL, ui.AMBER]))
        ui.titulo("Status da oferta")
        ui.mostrar_grafico(ui.barras(pdx.contagem(df, "status_oferta", pdx.ROTULOS_OFERTA), "rotulo", altura=130))

# ───────── 4. saída e validação
with abas[3]:
    st.info("Validação manual contra o CRM: pendente. Depois dela, a próxima rotina será construída.")
    e, d = st.columns(2)
    with e:
        ui.titulo("Foram x não foram")
        ui.mostrar_grafico(ui.empilhadas(pdx.foram_nao_foram(df), "rotulo", "status",
                                         ["Foram", "Não foram"], [ui.TEAL, ui.AMBER], 160))
    with d:
        ui.titulo("Por que não foram")
        ui.mostrar_grafico(ui.barras(pdx.bloqueios(df), "rotulo", altura=140))

    ui.titulo("Amostra para conferir no CRM")
    a1, a2 = st.columns([2, 1])
    jor = a1.selectbox("Jornada", pdx.JORNADAS, format_func=lambda x: pdx.ROTULOS[x])
    seed = a2.number_input("Semente do sorteio", min_value=0, value=1, step=1)
    am = pdx.amostra_conferencia(df, jor, 20, int(seed))
    cols = [c for c in ["cpf_cnpj", "jornada", "tem_cartao_ativo", "em_churn_associado", "em_churn_cartao",
                        "em_pre_churn_cartao", "tem_propensao", "prob_cartao", "prob_upgrade",
                        "prob_inadimplencia", "inadimplente_atual", "acao", "status_oferta",
                        "motivo_bloqueio", "enviar_comercial"] if c in am.columns]
    ui.mostrar_tabela(ui.documento(am[cols], mascarar))

    ui.titulo("Lista para o comercial")
    lista = pdx.lista_comercial(df)
    st.caption(f"{ui.n(len(lista))} associados, ordenados por prioridade dentro de cada jornada.")
    cols = [c for c in ["cpf_cnpj", "jornada", "acao", "motivo_reativacao", "prioridade", "limite_ativo_total",
                        "prob_cartao", "prob_upgrade", "prob_inadimplencia"] if c in lista.columns]
    ui.mostrar_tabela(ui.documento(lista[cols], mascarar).head(500))
    data_exec = df["data_execucao"].max() if "data_execucao" in df.columns else pd.NaT
    st.download_button(
        "Baixar lista completa (CSV, com documento completo)",
        data=lista.to_csv(index=False, sep=";").encode("utf-8-sig"),
        file_name=f"lista_comercial_{data_exec:%Y%m%d}.csv" if pd.notna(data_exec) else "lista_comercial.csv",
        mime="text/csv")

# ───────── 5. comercial
with abas[4]:
    st.warning("Etapa indeterminada: ainda não há retorno do sistema do comercial.")
    c = st.columns(4)
    ui.card_indeterminado(c[0], "Lançados no sistema", "retorno do comercial")
    ui.card_indeterminado(c[1], "Atendidos / ligações feitas", "retorno do comercial")
    ui.card_indeterminado(c[2], "Contratações", "retorno do comercial")
    ui.card_indeterminado(c[3], "Motivos de recusa", "retorno do comercial")
    st.caption(f"Entrada desta etapa: {ui.n(ind['enviar'])} associados elegíveis.")

# ───────── 6. whatsapp
with abas[5]:
    st.warning("Etapa indeterminada: validação e envio por WhatsApp (API com template) estão fora do escopo atual.")
    c = st.columns(3)
    ui.card_indeterminado(c[0], "Mensagens enviadas", "WhatsApp")
    ui.card_indeterminado(c[1], "Entregues", "WhatsApp")
    ui.card_indeterminado(c[2], "Lidas", "WhatsApp")
    c = st.columns(3)
    ui.card_indeterminado(c[0], "Respondidas", "WhatsApp")
    ui.card_indeterminado(c[1], "Contratações", "WhatsApp")
    ui.card_indeterminado(c[2], "Conversão", "contratações / enviadas")
