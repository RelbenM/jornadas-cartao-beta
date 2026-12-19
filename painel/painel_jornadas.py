"""
Painel de jornadas de cartão (reativação e oferta). Ponto de entrada.

Rodar:   streamlit run painel_jornadas.py
Páginas: Painel executivo (indicadores) e Jornada (uma aba por etapa).
"""
import io
from pathlib import Path

import pandas as pd
import streamlit as st

import painel_dados as pdx
import painel_ui as ui

st.set_page_config(page_title="Jornadas de cartão", page_icon="💳", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def carregar_arquivo(conteudo: bytes, nome: str) -> pd.DataFrame:
    if nome.lower().endswith(".parquet"):
        df = pd.read_parquet(io.BytesIO(conteudo))
    else:
        df = pd.read_csv(io.BytesIO(conteudo), dtype={"cpf_cnpj": str}, sep=None, engine="python")
    return pdx.normalizar(df)


SAIDA_BETA = Path(__file__).resolve().parent.parent / "saida" / "jornadas_completo.csv"
SAIDA_REAL = Path(__file__).resolve().parent.parent / "saida_real" / "jornadas_completo.csv"


@st.cache_data(show_spinner=False)
def carregar_saida(caminho: str, mtime: float) -> pd.DataFrame:
    """Lê a saída do pipeline. mtime invalida o cache quando o arquivo muda."""
    return pdx.normalizar(pd.read_csv(caminho, sep=";", dtype={"cpf_cnpj": str}, encoding="utf-8-sig"))


@st.cache_data(show_spinner=False)
def carregar_demo() -> pd.DataFrame:
    return pdx.normalizar(pdx.gerar_demo())


with st.sidebar:
    st.header("Fonte dos dados")
    fonte = st.radio("Origem", ["Saída do Denodo (real)", "Saída do pipeline (beta)", "Dados de demonstração", "Enviar arquivo"],
                     index=0 if SAIDA_REAL.exists() else 1, label_visibility="collapsed")
    arquivo = None
    if fonte == "Enviar arquivo":
        arquivo = st.file_uploader("DataFrame final do pipeline (CSV ou parquet)", type=["csv", "parquet"])
    mascarar = st.checkbox("Mascarar CPF/CNPJ na tela", value=False)

demo = fonte == "Dados de demonstração"
if fonte == "Saída do Denodo (real)":
    if not SAIDA_REAL.exists():
        st.error("Rode primeiro: python main.py (consulta o Denodo e gera saida_real/jornadas_completo.csv).")
        st.stop()
    df = carregar_saida(str(SAIDA_REAL), SAIDA_REAL.stat().st_mtime)
    st.sidebar.caption("Dados reais do Denodo: contém CPF/CNPJ. Considere mascarar ao compartilhar a tela.")
elif fonte == "Saída do pipeline (beta)":
    if not SAIDA_BETA.exists():
        st.error("Rode primeiro: python main.py --ficticio (gera saida/jornadas_completo.csv).")
        st.stop()
    df = carregar_saida(str(SAIDA_BETA), SAIDA_BETA.stat().st_mtime)
    st.sidebar.caption("Beta: tabelas fictícias, sem dados reais.")
elif demo:
    df = carregar_demo()
elif arquivo is None:
    st.info("Envie o DataFrame final do pipeline para ver o painel.")
    st.stop()
else:
    try:
        df = carregar_arquivo(arquivo.getvalue(), arquivo.name)
    except ValueError as e:
        st.error(str(e))
        st.stop()

with st.sidebar:
    st.header("Premissas do IPP")
    denominador = st.number_input("Associados na base (denominador)", min_value=1, value=len(df), step=1000,
                                  help="Use o denominador oficial do IPP para o número ficar comparável.")
    conversao = st.slider("Conversão assumida nas ofertas (simulação)", 0, 50, 10, format="%d%%")

st.session_state["df"] = df
st.session_state["demo"] = demo
st.session_state["mascarar"] = mascarar
st.session_state["denominador"] = int(denominador)
st.session_state["conversao"] = conversao / 100

pagina = st.navigation([
    st.Page("paginas/executivo.py", title="Painel executivo", icon="📊", default=True),
    st.Page("paginas/jornada.py", title="Jornada", icon="🧭"),
])
pagina.run()
