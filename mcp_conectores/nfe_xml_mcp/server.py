"""Conector MCP de teste: leitura de XMLs de NF-e (modelo 55) de uma pasta local.

Somente leitura. Não acessa internet, não altera nem apaga arquivos.

Uso:
    python server.py                      # usa a pasta definida em NFE_XML_PASTA
    NFE_XML_PASTA="C:/XMLs" python server.py
"""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Optional

from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

NS = {"n": "http://www.portalfiscal.inf.br/nfe"}
PASTA_PADRAO = os.environ.get(
    "NFE_XML_PASTA", str(Path(__file__).parent / "exemplos")
)

try:  # SDK MCP 2.x
    from mcp.server.mcpserver import MCPServer as _Servidor
except ImportError:  # SDK MCP 1.x
    from mcp.server.fastmcp import FastMCP as _Servidor

mcp = _Servidor("nfe_xml_mcp")

LEITURA = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


# ---------------------------------------------------------------- leitura XML


def _txt(el: Optional[ET.Element], caminho: str, padrao: str = "") -> str:
    if el is None:
        return padrao
    achado = el.find(caminho, NS)
    return achado.text.strip() if achado is not None and achado.text else padrao


def _num(el: Optional[ET.Element], caminho: str) -> float:
    try:
        return float(_txt(el, caminho, "0").replace(",", "."))
    except ValueError:
        return 0.0


def _ler_nfe(arquivo: Path) -> dict:
    raiz = ET.parse(arquivo).getroot()
    inf = raiz.find(".//n:infNFe", NS)
    if inf is None:
        raise ValueError("não contém <infNFe> (não parece uma NF-e)")

    ide, emit, dest = (inf.find(f"n:{t}", NS) for t in ("ide", "emit", "dest"))
    tot = inf.find("n:total/n:ICMSTot", NS)
    itens = []
    for det in inf.findall("n:det", NS):
        prod = det.find("n:prod", NS)
        itens.append(
            {
                "item": det.get("nItem"),
                "codigo": _txt(prod, "n:cProd"),
                "descricao": _txt(prod, "n:xProd"),
                "ncm": _txt(prod, "n:NCM"),
                "cfop": _txt(prod, "n:CFOP"),
                "quantidade": _num(prod, "n:qCom"),
                "valor": _num(prod, "n:vProd"),
            }
        )

    return {
        "arquivo": arquivo.name,
        "chave": (inf.get("Id") or "").removeprefix("NFe"),
        "numero": _txt(ide, "n:nNF"),
        "serie": _txt(ide, "n:serie"),
        "emissao": _txt(ide, "n:dhEmi")[:10],
        "tipo": "Saída" if _txt(ide, "n:tpNF") == "1" else "Entrada",
        "natureza": _txt(ide, "n:natOp"),
        "emitente_cnpj": _txt(emit, "n:CNPJ") or _txt(emit, "n:CPF"),
        "emitente_nome": _txt(emit, "n:xNome"),
        "destinatario_doc": _txt(dest, "n:CNPJ") or _txt(dest, "n:CPF"),
        "destinatario_nome": _txt(dest, "n:xNome"),
        "valor_produtos": _num(tot, "n:vProd"),
        "valor_icms": _num(tot, "n:vICMS"),
        "valor_ipi": _num(tot, "n:vIPI"),
        "valor_total": _num(tot, "n:vNF"),
        "itens": itens,
    }


def _carregar(pasta: Optional[str]) -> tuple[list[dict], list[str]]:
    base = Path(pasta or PASTA_PADRAO).expanduser()
    if not base.is_dir():
        raise FileNotFoundError(
            f"Pasta '{base}' não encontrada. Informe o caminho completo da pasta "
            "com os XMLs, ou defina a variável NFE_XML_PASTA."
        )
    notas, erros = [], []
    for arq in sorted(base.rglob("*.xml")):
        try:
            notas.append(_ler_nfe(arq))
        except Exception as exc:  # arquivo inválido não derruba a consulta
            erros.append(f"{arq.name}: {exc}")
    return notas, erros


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _doc(d: str) -> str:
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    return d


# ---------------------------------------------------------------- entradas


class FiltroNotas(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    pasta: Optional[str] = Field(
        None, description="Pasta com os XMLs. Vazio = pasta padrão do conector."
    )
    cnpj: Optional[str] = Field(
        None,
        description="Filtra por CNPJ/CPF do emitente OU destinatário (só números ou formatado).",
    )
    data_inicio: Optional[str] = Field(None, description="AAAA-MM-DD, inclusive.")
    data_fim: Optional[str] = Field(None, description="AAAA-MM-DD, inclusive.")
    formato: str = Field("markdown", description="'markdown' ou 'json'.")
    limite: int = Field(50, ge=1, le=500)
    deslocamento: int = Field(0, ge=0)


def _filtrar(p: FiltroNotas) -> tuple[list[dict], list[str]]:
    notas, erros = _carregar(p.pasta)
    alvo = "".join(c for c in (p.cnpj or "") if c.isdigit())
    if alvo:
        notas = [n for n in notas if alvo in (n["emitente_cnpj"], n["destinatario_doc"])]
    if p.data_inicio:
        notas = [n for n in notas if n["emissao"] >= p.data_inicio]
    if p.data_fim:
        notas = [n for n in notas if n["emissao"] <= p.data_fim]
    return notas, erros


# ---------------------------------------------------------------- ferramentas


@mcp.tool(name="nfe_listar_notas", annotations=LEITURA)
def nfe_listar_notas(params: FiltroNotas) -> str:
    """Lista as NF-e encontradas nos XMLs da pasta (número, data, emitente,
    destinatário, tipo e valor total), com filtro por CNPJ e período."""
    try:
        notas, erros = _filtrar(params)
    except FileNotFoundError as exc:
        return f"Erro: {exc}"

    total = len(notas)
    pagina = notas[params.deslocamento : params.deslocamento + params.limite]
    tem_mais = params.deslocamento + len(pagina) < total

    if params.formato == "json":
        return json.dumps(
            {
                "total": total,
                "tem_mais": tem_mais,
                "proximo_deslocamento": params.deslocamento + len(pagina) if tem_mais else None,
                "notas": [{k: v for k, v in n.items() if k != "itens"} for n in pagina],
                "arquivos_com_erro": erros,
            },
            ensure_ascii=False,
            indent=2,
        )

    if not pagina:
        return "Nenhuma NF-e encontrada com esses filtros."
    linhas = [
        f"**{total} nota(s)** encontradas" + (f" (mostrando {len(pagina)})" if tem_mais else ""),
        "",
        "| Nº | Emissão | Tipo | Emitente | Destinatário | Valor |",
        "|---|---|---|---|---|---|",
    ]
    for n in pagina:
        linhas.append(
            f"| {n['numero']}/{n['serie']} | {n['emissao']} | {n['tipo']} | "
            f"{n['emitente_nome']} | {n['destinatario_nome']} | {_brl(n['valor_total'])} |"
        )
    if tem_mais:
        linhas.append(f"\nHá mais notas: use deslocamento={params.deslocamento + len(pagina)}.")
    if erros:
        linhas.append("\nArquivos ignorados: " + "; ".join(erros))
    return "\n".join(linhas)


class ConsultaNota(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    numero_ou_chave: str = Field(..., description="Número da nota (ex.: 1523) ou chave de 44 dígitos.")
    pasta: Optional[str] = Field(None, description="Pasta com os XMLs.")


@mcp.tool(name="nfe_detalhar_nota", annotations=LEITURA)
def nfe_detalhar_nota(params: ConsultaNota) -> str:
    """Mostra os dados completos de uma NF-e (partes, totais e itens com NCM e CFOP)."""
    try:
        notas, _ = _carregar(params.pasta)
    except FileNotFoundError as exc:
        return f"Erro: {exc}"
    alvo = params.numero_ou_chave.replace(" ", "")
    achadas = [n for n in notas if alvo in (n["numero"], n["chave"])]
    if not achadas:
        return f"Nota '{alvo}' não encontrada. Use nfe_listar_notas para ver as disponíveis."

    saida = []
    for n in achadas:
        saida += [
            f"## NF-e {n['numero']} série {n['serie']} — {n['tipo']}",
            f"- Chave: `{n['chave']}`",
            f"- Emissão: {n['emissao']} · Natureza: {n['natureza']}",
            f"- Emitente: {n['emitente_nome']} ({_doc(n['emitente_cnpj'])})",
            f"- Destinatário: {n['destinatario_nome']} ({_doc(n['destinatario_doc'])})",
            f"- Produtos: {_brl(n['valor_produtos'])} · ICMS: {_brl(n['valor_icms'])} · "
            f"IPI: {_brl(n['valor_ipi'])} · **Total: {_brl(n['valor_total'])}**",
            "",
            "| Item | Descrição | NCM | CFOP | Qtd | Valor |",
            "|---|---|---|---|---|---|",
        ]
        for i in n["itens"]:
            saida.append(
                f"| {i['item']} | {i['descricao']} | {i['ncm']} | {i['cfop']} | "
                f"{i['quantidade']:g} | {_brl(i['valor'])} |"
            )
        saida.append("")
    return "\n".join(saida)


@mcp.tool(name="nfe_resumo_por_cfop", annotations=LEITURA)
def nfe_resumo_por_cfop(params: FiltroNotas) -> str:
    """Soma o valor dos itens por CFOP (útil para conferir apuração e escrituração),
    com os mesmos filtros de CNPJ e período de nfe_listar_notas."""
    try:
        notas, _ = _filtrar(params)
    except FileNotFoundError as exc:
        return f"Erro: {exc}"
    soma: dict[str, float] = defaultdict(float)
    qtd: dict[str, int] = defaultdict(int)
    for n in notas:
        for i in n["itens"]:
            soma[i["cfop"]] += i["valor"]
            qtd[i["cfop"]] += 1

    if params.formato == "json":
        return json.dumps(
            {c: {"itens": qtd[c], "valor": round(soma[c], 2)} for c in sorted(soma)},
            ensure_ascii=False,
            indent=2,
        )
    if not soma:
        return "Nenhum item encontrado com esses filtros."
    linhas = ["| CFOP | Itens | Valor |", "|---|---|---|"]
    linhas += [f"| {c} | {qtd[c]} | {_brl(soma[c])} |" for c in sorted(soma)]
    linhas.append(f"| **Total** | {sum(qtd.values())} | **{_brl(sum(soma.values()))}** |")
    return f"Resumo de {len(notas)} nota(s):\n\n" + "\n".join(linhas)


if __name__ == "__main__":
    mcp.run()
