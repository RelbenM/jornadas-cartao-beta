"""Ponto de entrada das jornadas de cartão.

    python main.py --testar          # só testa a conexão com o Denodo e as 4 consultas
    python main.py                   # consulta o Denodo (sql.py) e roda o pipeline -> saida_real/
    python main.py --sem-consultar   # reaproveita a última extração em output/ -> saida_real/
    python main.py --ficticio        # sem Denodo: dados fictícios no mesmo formato -> saida/

saida_real/ e output/ contêm CPF/CNPJ reais e estão no .gitignore.
Depois: streamlit run painel/painel_jornadas.py  (origem "Saída do Denodo (real)")
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from jornada_cartao import run


def main(argv=None):
    ap = argparse.ArgumentParser(description="Jornadas de cartão")
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument("--testar", action="store_true", help="testa conexão e consultas, sem rodar o pipeline")
    modo.add_argument("--ficticio", action="store_true", help="usa dados fictícios no formato Denodo")
    modo.add_argument("--sem-consultar", action="store_true", help="usa a última extração em output/")
    ap.add_argument("--saida", default=None, help="padrão: saida_real (Denodo) ou saida (fictício)")
    ap.add_argument("--historico-envios", default=None)
    a = ap.parse_args(argv)

    if a.testar:
        import sql
        return 0 if sql.testar() else 1

    if a.ficticio:
        entrada = Path("data/ficticio_denodo")
        if not (entrada / "df_propensao_cartao.csv").exists():
            import subprocess
            subprocess.run([sys.executable, "gerar_dados_ficticios.py"], check=True)
        args = ["--fonte", "denodo", "--entrada", str(entrada), "--saida", a.saida or "saida"]
    else:
        args = ["--fonte", "denodo", "--entrada", "output", "--saida", a.saida or "saida_real"]
        if not a.sem_consultar:
            args.append("--consultar-denodo")
    if a.historico_envios:
        args += ["--historico-envios", a.historico_envios]
    run.main(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
