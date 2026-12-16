"""Documento do posto lido por foto — limpeza do que a leitura automática devolve (14/12/2026).

Por que existe: em 12/2026 postos passaram a entregar NOTA FISCAL (DANFE simplificado da NF-e ou NFC-e) no lugar do
cupom fiscal; outros postos continuam com cupom. A nota fiscal traz números que o cupom não tinha e que enganam a
leitura: chave de acesso (44 dígitos), protocolo de autorização, "KM: 1" impresso só para preencher o campo, valor
de tributos e de ICMS. Aqui ficam as travas que NÃO dependem do modelo de IA acertar: o que é claramente errado é
descartado e a tela avisa o colaborador, que informa o dado certo.

Funções puras (sem banco, sem rede) — a bateria testa direto.
"""
import re

TIPOS_DOCUMENTO = {"cupom": "Cupom fiscal", "nfce": "Nota fiscal de consumidor (NFC-e)", "nfe": "Nota fiscal (DANFE)"}


def _numero(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^0-9,\.\-]", "", str(v))
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def limpar_leitura(extr: dict) -> list:
    """Corrige `extr` no lugar e devolve a lista de avisos para a tela (texto pronto, em português)."""
    avisos = []
    if not isinstance(extr, dict):
        return avisos

    tipo = str(extr.get("tipo_documento") or "").strip().lower().replace("-", "").replace(" ", "")
    extr["tipo_documento"] = tipo if tipo in TIPOS_DOCUMENTO else None

    # 1) número do documento: chave de acesso (44 dígitos) e protocolo (15) não são o número da nota
    num = str(extr.get("cupom") or "").strip()
    if num:
        digitos = re.sub(r"\D", "", num)
        if len(digitos) >= 15:
            extr["cupom"] = None
            avisos.append("O número lido parece a chave de acesso ou o protocolo, não o número da nota. "
                          "Digite o número que vem depois de \"NF:\" ou \"Nº\".")
        else:
            m = re.match(r"^\s*(?:NF-?E?|NFC-?E|N[ºo°]\.?|NUMERO|NÚMERO|CUPOM|COO)\s*[:.]?\s*(.+)$", num, re.I)
            extr["cupom"] = (m.group(1).strip() if m else num) or None

    # 2) leitura de um dígito ("KM: 1", "KM: 0") é preenchimento do posto, não leitura do equipamento
    descartou = False
    for it in (extr.get("itens") or []):
        if isinstance(it, dict):
            v = _numero(it.get("leitura"))
            if v is not None and v < 10:
                it["leitura"] = None
                it["tipo_leitura"] = None
                descartou = True
    painel = extr.get("leitura_painel")
    if isinstance(painel, dict):
        v = _numero(painel.get("valor"))
        if v is not None and v < 10:
            painel["valor"] = None
            descartou = True
    if descartou:
        avisos.append("A nota traz uma leitura de um dígito só (ex.: \"KM: 1\"), que o posto imprime para preencher o campo. "
                      "Ela foi ignorada: informe o horímetro ou o KM do equipamento.")

    # 3) litros × preço precisa fechar com o valor — senão algum dos três veio de outra linha (tributos, ICMS)
    litros, preco, valor = _numero(extr.get("litros")), _numero(extr.get("preco_litro")), _numero(extr.get("valor_total"))
    if litros and preco and valor and abs(litros * preco - valor) > max(valor * 0.02, 1.0):
        avisos.append(f"Litros × preço ({litros * preco:.2f}) não fecha com o valor lido ({valor:.2f}). "
                      "Confira litros, preço e valor: a nota fiscal também traz valores de tributos.")

    # 4) nota com mais de um produto: só o combustível entra no abastecimento
    outros = [str(x).strip() for x in (extr.get("outros_itens") or []) if str(x or "").strip()]
    extr["outros_itens"] = outros
    if outros:
        avisos.append("A nota tem outros produtos além do combustível (" + ", ".join(outros[:4])
                      + "). Só o combustível foi lido; os demais não entram neste lançamento.")
    return avisos
