"""Teste: sobe o conector e chama as ferramentas como o Claude faria."""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVIDOR = Path(__file__).parent / "server.py"


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=[str(SERVIDOR)])
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        ferramentas = (await s.list_tools()).tools
        print("Ferramentas:", ", ".join(t.name for t in ferramentas), "\n")

        chamadas = [
            ("nfe_listar_notas", {}),
            ("nfe_listar_notas", {"cnpj": "44.555.666/0001-99"}),
            ("nfe_detalhar_nota", {"numero_ou_chave": "5507"}),
            ("nfe_resumo_por_cfop", {"data_inicio": "2026-10-01", "data_fim": "2026-10-31"}),
            ("nfe_listar_notas", {"pasta": "/pasta/que/nao/existe"}),
        ]
        for nome, args in chamadas:
            res = await s.call_tool(nome, {"params": args})
            print(f"=== {nome} {args}\n{res.content[0].text}\n")


asyncio.run(main())
