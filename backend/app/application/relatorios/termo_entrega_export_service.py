"""
Exportação do Recibo de Entrega de Materiais para .docx, no layout do
modelo usado pela equipe ("Recibo de entrega_material"): título do
projeto, polo, data/hora, declaração de quem levou o material, tabela de
itens e só duas assinaturas: quem entregou e quem recebeu no polo.

Sai em duas vias (uma por página), igual ao modelo: uma fica com o polo,
a outra volta assinada pro almoxarifado.

O documento é montado direto no código (sem arquivo-modelo), então a
tabela cresce com a quantidade de itens, sem limite fixo de linhas.
"""
import io
from dataclasses import dataclass
from datetime import date

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.shared import Cm, Pt

from app.application.relatorios.cabecalho_convenio import aplicar_cabecalho_docx

LINHA_ASSINATURA = "_" * 38
LACUNA_NOME = "_" * 34
LACUNA_CPF = "_" * 16


@dataclass
class ItemEntrega:
    descricao: str
    quantidade: str


def _paragrafo(doc, texto: str = "", *, negrito: bool = False, tamanho: int = 11,
               alinhamento=WD_ALIGN_PARAGRAPH.LEFT, espaco_depois: int = 6):
    p = doc.add_paragraph()
    p.alignment = alinhamento
    p.paragraph_format.space_after = Pt(espaco_depois)
    if texto:
        run = p.add_run(texto)
        run.bold = negrito
        run.font.size = Pt(tamanho)
    return p


def _celula_texto(celula, linhas: list[tuple[str, bool]]) -> None:
    """Preenche uma célula com várias linhas centralizadas (texto, negrito)."""
    celula.paragraphs[0].text = ""
    for idx, (texto, negrito) in enumerate(linhas):
        p = celula.paragraphs[0] if idx == 0 else celula.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(texto)
        run.bold = negrito
        run.font.size = Pt(10)


def _via(doc, numero_via: int, *, nome_projeto: str, polo_nome: str, data_entrega: date | None,
         entregue_por: str, recebido_por: str, entregue_por_cpf: str, recebido_por_cpf: str,
         itens: list[ItemEntrega]) -> None:
    centro = WD_ALIGN_PARAGRAPH.CENTER
    _paragrafo(doc, "RECIBO DE ENTREGA DE MATERIAIS DO PROJETO", negrito=True, tamanho=13, alinhamento=centro, espaco_depois=0)
    _paragrafo(doc, nome_projeto.upper(), negrito=True, tamanho=13, alinhamento=centro, espaco_depois=0)
    _paragrafo(doc, polo_nome.upper(), negrito=True, tamanho=12, alinhamento=centro, espaco_depois=0)
    _paragrafo(doc, f"(Via {numero_via})", tamanho=10, alinhamento=centro, espaco_depois=14)

    data_txt = data_entrega.strftime("%d/%m/%Y") if data_entrega else "____/____/________"
    _paragrafo(doc, f"DATA: {data_txt}          Hora: ____:____h", negrito=True, espaco_depois=10)

    quem_entregou = entregue_por.upper() if entregue_por else LACUNA_NOME
    declaracao = _paragrafo(doc, espaco_depois=12)
    declaracao.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    declaracao.add_run("Eu, ")
    declaracao.add_run(quem_entregou).bold = True
    declaracao.add_run(
        f", CPF nº {entregue_por_cpf or LACUNA_CPF}, realizei a entrega do material especificado abaixo, "
        f"referente ao Projeto {nome_projeto}, no polo {polo_nome}."
    )
    for run in declaracao.runs:
        run.font.size = Pt(11)

    tabela = doc.add_table(rows=1, cols=3)
    tabela.style = "Table Grid"
    tabela.alignment = WD_TABLE_ALIGNMENT.CENTER
    cabecalhos = ("MATERIAL", "QT. FORNECIDA", "SITUAÇÃO")
    for celula, titulo in zip(tabela.rows[0].cells, cabecalhos):
        _celula_texto(celula, [(titulo, True)])
    for item in itens or [ItemEntrega("", "")]:
        linha = tabela.add_row().cells
        linha[0].text = item.descricao
        linha[1].text = item.quantidade
        linha[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    larguras = (Cm(9.5), Cm(3.5), Cm(4))
    for row in tabela.rows:
        for celula, largura in zip(row.cells, larguras):
            celula.width = largura

    _paragrafo(doc, espaco_depois=36)

    # Só duas assinaturas: quem entregou e quem recebeu no polo.
    assinaturas = doc.add_table(rows=1, cols=2)
    assinaturas.alignment = WD_TABLE_ALIGNMENT.CENTER
    esquerda, direita = assinaturas.rows[0].cells
    _celula_texto(esquerda, [
        (LINHA_ASSINATURA, False),
        (entregue_por or "Nome:" + LACUNA_NOME[:24], False),
        ("Responsável pela entrega", True),
        (f"CPF: {entregue_por_cpf or LACUNA_CPF}", False),
    ])
    _celula_texto(direita, [
        (LINHA_ASSINATURA, False),
        (recebido_por or "Nome:" + LACUNA_NOME[:24], False),
        ("Responsável pelo recebimento", True),
        (f"CPF: {recebido_por_cpf or LACUNA_CPF}", False),
    ])


def exportar_termo_entrega(
    *,
    polo_nome: str,
    coordenador_nome: str,
    itens: list[ItemEntrega],
    entregue_por: str = "",
    entregue_por_cpf: str = "",
    recebido_por_cpf: str = "",
    data_entrega: date | None = None,
    nome_projeto: str | None = None,
    cabecalho_convenio: str | None = None,
) -> io.BytesIO:
    """`coordenador_nome` é quem recebeu no polo (nasce com o responsável do
    polo e é trocado por `recebido_por` na confirmação do recebimento)."""
    doc = docx.Document()
    secao = doc.sections[0]
    secao.page_height, secao.page_width = Cm(29.7), Cm(21)
    secao.left_margin = secao.right_margin = Cm(2)
    secao.top_margin = secao.bottom_margin = Cm(2)
    estilo = doc.styles["Normal"]
    estilo.font.name = "Arial"
    estilo.font.size = Pt(11)

    dados = dict(
        nome_projeto=nome_projeto or "Conexão Esporte",
        polo_nome=polo_nome,
        data_entrega=data_entrega,
        entregue_por=(entregue_por or "").strip(),
        recebido_por=(coordenador_nome or "").strip(),
        entregue_por_cpf=(entregue_por_cpf or "").strip(),
        recebido_por_cpf=(recebido_por_cpf or "").strip(),
        itens=itens,
    )
    _via(doc, 1, **dados)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    _via(doc, 2, **dados)

    aplicar_cabecalho_docx(doc, cabecalho_convenio)
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer
