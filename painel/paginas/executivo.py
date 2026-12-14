"""Página 1: painel executivo com indicadores gerenciais."""
import pandas as pd
import streamlit as st

import painel_dados as pdx
import painel_ui as ui

df = st.session_state["df"]
k = pdx.kpis(df)
ind = pdx.indicadores(df)
ip = pdx.ipp(df, st.session_state["denominador"], st.session_state["conversao"])

ui.cabecalho("Painel executivo · Jornadas de cartão", df, st.session_state["demo"])

# ── Penetração do produto
ui.secao("Penetração do produto (IPP)")
c = st.columns(3)
c[0].metric("IPP atual", ui.pct(ip["atual"]))
c[0].caption(f"{ui.n(ip['ativos'])} com cartão ativo, de {ui.n(ip['den'])} associados")
c[1].metric("IPP potencial com as ofertas", ui.pct(ip["potencial"]))
c[1].caption(f"+{ui.pp(ip['ganho_pp'])} se {ui.pct(st.session_state['conversao'], 0)} dos ofertados contratarem (simulação)")
c[1].caption(f"A Nova oferta (rótulo), se ofertada, somaria +{ui.pp(ip['ganho_nova_pp'])} (mesma premissa)")
c[2].metric("Penetração em risco", ui.pp(ip["risco_pp"]))
c[2].caption(f"{ui.n(ip['em_risco'])} cartões ativos em churn (reativação)")

# ── Público e ofertas
ui.secao("Público e ofertas")
c = st.columns(5)
c[0].metric("Público acionável", ui.n(ind["acionavel"]))
c[0].caption("reativação + oferta")
c[1].metric("Pessoas ofertadas", ui.n(ind["enviar"]))
c[1].caption(f"{ui.pct(ind['aproveitamento'])} do público acionável")
c[2].metric("Não ofertadas", ui.n(ind["nao_enviar"]))
c[2].caption("bloqueadas por risco, inadimplência ou sem score")
c[3].metric("Limite sob risco", ui.brl_mi(ind["limite_risco"]))
c[3].caption("limite ativo dos associados em reativação")
if "pd_media_ofertados" in ind:
    c[4].metric("Risco médio das ofertas", ui.pct(ind["pd_media_ofertados"]))
    c[4].caption(f"prob. de inadimplência; bloqueadas: {ui.pct(ind['pd_media_bloqueados'])}")

# ── Resultado comercial (sem dados ainda)
ui.secao("Resultado comercial")
st.caption("Dependem do retorno do comercial e do WhatsApp, ainda não integrados.")
c = st.columns(4)
ui.card_indeterminado(c[0], "Contatados", "retorno do comercial")
ui.card_indeterminado(c[1], "Contratações", "retorno do comercial")
ui.card_indeterminado(c[2], "Conversão", "contratações / contatados")
ui.card_indeterminado(c[3], "Cartões reativados", "retorno do comercial")

# ── Quem foi e quem não foi
ui.secao("Quem foi e quem não foi")
e, d = st.columns(2)
with e:
    ui.titulo("Público acionável: foram x não foram")
    ui.mostrar_grafico(ui.empilhadas(pdx.foram_nao_foram(df), "rotulo", "status",
                                     ["Foram", "Não foram"], [ui.TEAL, ui.AMBER], 170))
with d:
    ui.titulo("O que foi ao comercial")
    ui.mostrar_grafico(ui.barras(pdx.acoes_enviadas(df), "rotulo", altura=170))

e, d = st.columns(2)
with e:
    ui.titulo("Por que não foram")
    ui.mostrar_grafico(ui.barras(pdx.bloqueios(df), "rotulo", altura=150))
with d:
    ui.titulo("Limite ativo em reativação, por ação")
    lim = pdx.limite_por_acao(df).rename(columns={"acao": "Ação", "qtd": "Associados"})
    lim["Limite total"] = lim["limite_total"].map(ui.brl_mi)
    lim["Limite médio"] = lim["limite_medio"].map(lambda v: "R$ " + f"{v:,.0f}".replace(",", "."))
    ui.mostrar_tabela(lim[["Ação", "Associados", "Limite total", "Limite médio"]])

# ── Pontos de atenção
ui.secao("Pontos de atenção")
if k["bloqueados"]:
    st.warning(f"**{ui.n(k['bloqueados'])}** associados do público acionável não vão ao comercial "
               f"({ui.pct(1 - ind['aproveitamento'])}). Veja os motivos acima.")
st.info(f"**{ui.n(k['nova_oferta'])}** associados têm propensão a cartão, não têm cartão ativo e não estão em churn. "
        "Ficam como *Nova oferta* (rótulo) até a rotina de outras afinidades existir.")
