"""Componentes visuais compartilhados pelas páginas do painel."""
import altair as alt
import pandas as pd
import streamlit as st

import painel_dados as pdx

TEAL, AMBER, GRAY = "#0F6E56", "#BA7517", "#B4B2A9"

CSS = """
<style>
/* Cores translúcidas e texto herdado: funcionam no tema claro e no escuro. */
div[data-testid="stMetric"] { background:rgba(128,128,128,0.08); border:1px solid rgba(128,128,128,0.25); border-radius:10px; padding:14px 16px; }
div[data-testid="stMetricValue"] { font-size:1.9rem; }
.bloco-titulo { font-size:1.05rem; font-weight:600; margin:0.5rem 0 0.2rem 0; }
.secao { font-size:1.2rem; font-weight:700; margin:1.2rem 0 0.1rem 0; }
.card-ind { border:1px dashed rgba(128,128,128,0.45); border-radius:10px; padding:14px 16px; background:rgba(128,128,128,0.04); min-height:104px; }
.card-ind .t { opacity:0.75; font-size:0.85rem; }
.card-ind .v { opacity:0.55; font-size:1.35rem; font-weight:600; margin-top:0.35rem; }
.card-ind .n { opacity:0.55; font-size:0.75rem; margin-top:0.2rem; }
.etapa { border-radius:10px; padding:10px 12px; min-height:92px; border:1px solid #1D9E75; background:rgba(29,158,117,0.12); }
.etapa.ind { border:1px dashed rgba(128,128,128,0.45); background:rgba(128,128,128,0.04); }
.etapa .num { font-size:0.72rem; color:#1D9E75; font-weight:600; }
.etapa .nome { font-size:0.95rem; font-weight:600; }
.etapa .res { font-size:0.85rem; color:#1D9E75; margin-top:0.25rem; }
.etapa.ind .num, .etapa.ind .nome, .etapa.ind .res { color:inherit; opacity:0.55; }
</style>
"""


def n(v) -> str:
    return f"{int(v):,}".replace(",", ".")


def pct(v: float, casas: int = 1) -> str:
    return f"{v * 100:.{casas}f}%".replace(".", ",")


def pp(v: float) -> str:
    return f"{v:.2f}".replace(".", ",") + " p.p."


def brl_mi(v: float) -> str:
    return "R$ " + f"{v / 1e6:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + " mi"


def mostrar_grafico(chart):
    try:
        st.altair_chart(chart, width="stretch")
    except Exception:
        st.altair_chart(chart, use_container_width=True)


def mostrar_tabela(d: pd.DataFrame):
    try:
        st.dataframe(d, hide_index=True, width="stretch")
    except Exception:
        st.dataframe(d, hide_index=True, use_container_width=True)


def barras(d: pd.DataFrame, y: str, x: str = "qtd", cor: str | None = None, altura: int = 200):
    base = alt.Chart(d).encode(
        y=alt.Y(f"{y}:N", sort=None, title=None, axis=alt.Axis(labelLimit=260, labelFontSize=12)),
        x=alt.X(f"{x}:Q", title=None, axis=None),
        tooltip=[alt.Tooltip(f"{y}:N", title="Categoria"), alt.Tooltip(f"{x}:Q", title="Associados", format=",.0f")],
    )
    if cor:
        b = base.mark_bar(cornerRadiusEnd=4).encode(color=alt.Color(f"{cor}:N", scale=None, legend=None))
    else:
        b = base.mark_bar(cornerRadiusEnd=4, color=TEAL)
    t = base.mark_text(align="left", dx=5, fontSize=12).encode(text=alt.Text(f"{x}:Q", format=",.0f"))
    return (b + t).properties(height=altura)


def empilhadas(d: pd.DataFrame, y: str, status: str, dominio: list, cores: list, altura: int = 180):
    return alt.Chart(d).mark_bar(cornerRadiusEnd=3).encode(
        y=alt.Y(f"{y}:N", sort=None, title=None, axis=alt.Axis(labelFontSize=12)),
        x=alt.X("qtd:Q", title=None),
        color=alt.Color(f"{status}:N", scale=alt.Scale(domain=dominio, range=cores),
                        legend=alt.Legend(title=None, orient="bottom")),
        tooltip=[alt.Tooltip(f"{y}:N", title="Jornada"), alt.Tooltip(f"{status}:N", title="Situação"),
                 alt.Tooltip("qtd:Q", title="Associados", format=",.0f")],
    ).properties(height=altura)


def colunas_hist(d: pd.DataFrame, ordem: list, dominio: list, cores: list, altura: int = 220):
    return alt.Chart(d).mark_bar().encode(
        x=alt.X("faixa:N", sort=ordem, title="Probabilidade de inadimplência"),
        y=alt.Y("qtd:Q", title="Ofertas"),
        color=alt.Color("status:N", scale=alt.Scale(domain=dominio, range=cores),
                        legend=alt.Legend(title=None, orient="bottom")),
        tooltip=["faixa", "status", alt.Tooltip("qtd:Q", format=",.0f")],
    ).properties(height=altura)


def titulo(texto: str):
    st.markdown(f'<div class="bloco-titulo">{texto}</div>', unsafe_allow_html=True)


def secao(texto: str):
    st.markdown(f'<div class="secao">{texto}</div>', unsafe_allow_html=True)


def card_indeterminado(coluna, rotulo: str, nota: str = "aguardando dados"):
    coluna.markdown(
        f'<div class="card-ind"><div class="t">{rotulo}</div><div class="v">Indeterminado</div>'
        f'<div class="n">{nota}</div></div>', unsafe_allow_html=True)


def stepper(etapas: list[dict]):
    cols = st.columns(len(etapas))
    for i, (c, e) in enumerate(zip(cols, etapas), start=1):
        cls = "etapa" if e["ok"] else "etapa ind"
        c.markdown(f'<div class="{cls}"><div class="num">ETAPA {i}</div><div class="nome">{e["nome"]}</div>'
                   f'<div class="res">{e["resumo"]}</div></div>', unsafe_allow_html=True)


def cabecalho(texto: str, df: pd.DataFrame, demo: bool):
    d = df["data_execucao"].max() if "data_execucao" in df.columns else None
    data = d.strftime("%d/%m/%Y") if pd.notna(d) else "data não informada"
    st.title(texto)
    st.caption(f"Execução de {data} · {n(len(df))} associados analisados" + (" · **dados de demonstração**" if demo else ""))


def documento(d: pd.DataFrame, mascarar: bool) -> pd.DataFrame:
    d = d.copy()
    if mascarar:
        d["cpf_cnpj"] = pdx.mascarar_documento(d["cpf_cnpj"])
    return d
