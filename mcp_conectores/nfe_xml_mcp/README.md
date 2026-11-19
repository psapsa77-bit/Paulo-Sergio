# Conector MCP de teste: XMLs de NF-e

Primeiro conector de teste, feito com a skill oficial `mcp-builder` (instalada em
`.claude/skills/mcp-builder`). Ele deixa o Claude consultar os **XMLs de NF-e de uma
pasta do seu computador**, sem API, sem internet e sem senha.

**Somente leitura**: ele nunca altera, move nem apaga arquivos.

## Ferramentas

| Ferramenta | O que faz |
|---|---|
| `nfe_listar_notas` | Lista as notas (número, data, entrada/saída, emitente, destinatário, valor). Filtra por CNPJ/CPF e período. |
| `nfe_detalhar_nota` | Mostra uma nota completa pelo número ou pela chave: partes, totais, itens com NCM e CFOP. |
| `nfe_resumo_por_cfop` | Soma os itens por CFOP no período ou CNPJ escolhido. |

Arquivos que não são NF-e são ignorados e aparecem como aviso, sem travar a consulta.

> Atenção: nas notas de **entrada emitidas por terceiros**, o CFOP do XML é o do
> fornecedor (ex.: 6102), não o CFOP de entrada da escrituração (ex.: 2102).

## Como instalar no Windows (Claude Desktop)

1. Instale o Python 3.10 ou mais novo (marque "Add Python to PATH").
2. No Prompt de Comando: `pip install mcp`
3. No Claude Desktop: **Configurações > Desenvolvedor > Editar configuração**. Isso abre
   o `claude_desktop_config.json`. Acrescente o trecho abaixo, ajustando os dois caminhos:

```json
{
  "mcpServers": {
    "nfe_xml": {
      "command": "python",
      "args": ["C:\\caminho\\Paulo-Sergio\\mcp_conectores\\nfe_xml_mcp\\server.py"],
      "env": { "NFE_XML_PASTA": "C:\\XMLs\\Clientes" }
    }
  }
}
```

4. Feche e abra o Claude Desktop. Peça, por exemplo:
   *"Liste as notas de outubro do CNPJ 44.555.666/0001-99"* ou
   *"Faça o resumo por CFOP das saídas de outubro"*.

Sem `NFE_XML_PASTA`, ele usa a pasta `exemplos/`, que tem 3 notas **fictícias** para teste.
Também dá para informar outra pasta na própria pergunta.

## Testar sem o Claude

```
python testar.py
```

O script sobe o conector e chama todas as ferramentas, como o Claude faria.
