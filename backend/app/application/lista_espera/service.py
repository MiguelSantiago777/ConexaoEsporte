"""
Use cases da LISTA DE ESPERA: inscrição pública (formulário embutido na
landing page do projeto) e o aceite por um GESTOR_POLO/MASTER, que vira
Beneficiário + Matrícula na turma escolhida.
"""
import logging
import re
import unicodedata
from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.application.beneficiario.documento_service import CONTENT_TYPES_ACEITOS
from app.application.beneficiario.service import BeneficiarioService
from app.application.email.service import EmailService
from app.application.matricula.service import MatriculaService
from app.core.config import settings
from app.domain.beneficiario.entities import BeneficiarioDocumento
from app.domain.lista_espera.entities import InscricaoListaEspera
from app.domain.matricula.entities import Matricula
from app.domain.shared.exceptions import (
    ArquivoMuitoGrande,
    RecursoNaoEncontrado,
    RegraDeNegocioViolada,
    TipoArquivoNaoSuportado,
)
from app.infrastructure.repositories.beneficiario_documento_repository import BeneficiarioDocumentoRepository
from app.infrastructure.repositories.beneficiario_repository import BeneficiarioRepository
from app.infrastructure.repositories.inscricao_lista_espera_repository import InscricaoListaEsperaRepository
from app.infrastructure.repositories.modalidade_repository import ModalidadeRepository
from app.infrastructure.repositories.polo_repository import PoloRepository
from app.infrastructure.repositories.turma_repository import TurmaRepository
from app.infrastructure.storage.armazenamento_documentos import armazenamento_documentos

logger = logging.getLogger(__name__)

DIAS_SEMANA_LEGIVEL = {
    "SEG": "seg", "TER": "ter", "QUA": "qua", "QUI": "qui", "SEX": "sex", "SAB": "sáb", "DOM": "dom",
}

# Pasta (dentro de UPLOAD_DIR) dos documentos anexados no pré-cadastro, antes
# de existir um beneficiário pra agrupá-los.
PASTA_DOCUMENTOS_LISTA_ESPERA = "lista-espera"
TIPO_DOCUMENTO_IDENTIDADE = "certidao_nascimento_ou_identidade"


def _chave_ordem_nucleo(nome: str) -> tuple:
    """Ordena polos pelo número do núcleo no nome ("Núcleo 2" antes de
    "Núcleo 10"); os sem número de núcleo vêm depois, em ordem alfabética."""
    texto = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower().strip()
    nucleo = re.search(r"nucleo\D{0,5}(\d+)", texto)
    # re.split com grupo alterna texto/número, então as posições sempre
    # comparam tipos iguais.
    natural = [int(p) if i % 2 else p for i, p in enumerate(re.split(r"(\d+)", texto))]
    return (0, int(nucleo.group(1)), natural) if nucleo else (1, 0, natural)


class ListaEsperaService:
    def __init__(self, db: Session):
        self.repo = InscricaoListaEsperaRepository(db)
        self.beneficiario_repo = BeneficiarioRepository(db)
        self.documento_repo = BeneficiarioDocumentoRepository(db)
        self.beneficiario_service = BeneficiarioService(db)
        self.matricula_service = MatriculaService(db)
        self.modalidade_repo = ModalidadeRepository(db)
        self.polo_repo = PoloRepository(db)
        self.turma_repo = TurmaRepository(db)
        self.email_service = EmailService()

    def opcoes_publicas(self) -> tuple[list, list]:
        """Polos ativos e modalidades, pro <select> do formulário público —
        sem nenhum outro dado sensível do polo."""
        polos = [p for p in self.polo_repo.listar() if p.status == "ATIVO"]
        polos.sort(key=lambda p: _chave_ordem_nucleo(p.nome))
        modalidades = self.modalidade_repo.listar()
        return polos, modalidades

    def inscrever(
        self, nome_completo: str, data_nascimento: date, documento: str, nome_responsavel: str | None,
        documento_responsavel: str | None, telefone_whatsapp: str, email: str, bairro: str | None,
        cidade: str | None, modalidade_id: UUID, polo_id: UUID, como_conheceu: str | None,
        tamanho_camisa: str | None = None, tamanho_calcado: str | None = None, turno: str | None = None,
        documento_identidade: tuple[str, str | None, bytes] | None = None,
    ) -> InscricaoListaEspera:
        """`documento_identidade` = (nome do arquivo, content type, conteúdo) da
        foto/PDF da identidade do participante, opcional."""
        modalidade = self.modalidade_repo.buscar_por_id(modalidade_id)
        if not modalidade:
            raise RecursoNaoEncontrado("Modalidade não encontrada.")
        polo = self.polo_repo.buscar_por_id(polo_id)
        if not polo or polo.status != "ATIVO":
            raise RecursoNaoEncontrado("Polo não encontrado.")

        inscricao = InscricaoListaEspera(
            id=None, nome_completo=nome_completo, data_nascimento=data_nascimento, documento=documento,
            nome_responsavel=nome_responsavel, documento_responsavel=documento_responsavel,
            telefone_whatsapp=telefone_whatsapp, email=email,
            bairro=bairro, cidade=cidade, modalidade_id=modalidade_id, polo_id=polo_id,
            como_conheceu=como_conheceu, tamanho_camisa=tamanho_camisa, tamanho_calcado=tamanho_calcado,
            turno=turno,
        )
        inscricao.validar_faixa_etaria()
        inscricao.validar_responsavel_se_menor()

        # Arquivo só é gravado depois de todas as validações dos dados —
        # inscrição recusada não deixa arquivo órfão no disco.
        if documento_identidade is not None:
            nome_arquivo, content_type, conteudo = documento_identidade
            if content_type not in CONTENT_TYPES_ACEITOS:
                raise TipoArquivoNaoSuportado(
                    "Tipo de arquivo não permitido para o documento de identidade. Envie PDF, JPG, PNG ou WEBP."
                )
            if len(conteudo) > settings.UPLOAD_MAX_SIZE_MB * 1024 * 1024:
                raise ArquivoMuitoGrande(
                    f"O documento de identidade excede o limite de {settings.UPLOAD_MAX_SIZE_MB}MB."
                )
            inscricao.documento_identidade_nome_arquivo = nome_arquivo
            inscricao.documento_identidade_content_type = content_type
            inscricao.documento_identidade_caminho = armazenamento_documentos.salvar(
                PASTA_DOCUMENTOS_LISTA_ESPERA, nome_arquivo, conteudo,
            )

        criada = self.repo.criar(inscricao)

        # Email é só aviso: a inscrição já está salva. Falha no Gmail (token
        # expirado, fora do ar) não pode virar erro na tela — a família
        # reenviaria o formulário e duplicaria a inscrição.
        try:
            self.email_service.enviar_confirmacao_inscricao_lista_espera(
                destinatario=email,
                nome_responsavel_ou_participante=nome_responsavel or nome_completo,
                nome_participante=nome_completo, modalidade_nome=modalidade.nome, polo_nome=polo.nome,
            )
        except Exception:
            logger.exception("Falha ao enviar email de confirmação da inscrição %s para %s", criada.id, email)
        return criada

    def listar_pendentes(self, polo_id: UUID | None = None) -> list[InscricaoListaEspera]:
        return self.repo.listar_pendentes(polo_id=polo_id)

    def remover(self, inscricao_id: UUID) -> None:
        """Só inscrições ainda pendentes — uma aceita já virou Beneficiário +
        Matrícula e fica como histórico de onde aquele cadastro veio."""
        inscricao = self.repo.buscar_por_id(inscricao_id)
        if not inscricao:
            raise RecursoNaoEncontrado("Inscrição não encontrada.")
        if not inscricao.pendente:
            raise RegraDeNegocioViolada("Esta inscrição já foi aceita e não pode ser excluída.")
        if inscricao.documento_identidade_caminho:
            armazenamento_documentos.remover(inscricao.documento_identidade_caminho)
        self.repo.remover(inscricao_id)

    def aceitar(self, inscricao_id: UUID, turma_id: UUID, usuario_id: UUID) -> Matricula:
        inscricao = self.repo.buscar_por_id(inscricao_id)
        if not inscricao:
            raise RecursoNaoEncontrado("Inscrição não encontrada.")
        if not inscricao.pendente:
            raise RegraDeNegocioViolada("Esta inscrição já foi aceita.")

        turma = self.turma_repo.buscar_por_id(turma_id)
        if not turma:
            raise RecursoNaoEncontrado("Turma não encontrada.")
        # A turma pode ser de outra modalidade do mesmo polo (ex.: inscreveu em
        # Futsal mas a vaga que abriu foi no Vôlei). A inscrição guarda a
        # modalidade pedida como histórico; a matrícula segue a turma.
        if turma.polo_id != inscricao.polo_id:
            raise RegraDeNegocioViolada("A turma escolhida deve ser do mesmo polo da inscrição.")
        if not turma.ativo:
            raise RegraDeNegocioViolada("A turma escolhida foi excluída.")
        # Checa antes de criar o Beneficiário — senão uma turma lotada deixaria
        # um cadastro criado sem matrícula.
        assert turma.id is not None
        if not turma.tem_vaga_disponivel(self.turma_repo.contar_beneficiarios_ativos(turma.id)):
            raise RegraDeNegocioViolada("Turma sem vagas disponíveis.")

        # CPF já cadastrado (ex.: irmão já matriculado) reaproveita o Beneficiário
        # existente em vez de duplicar o cadastro — só cria um novo quando não existe.
        # Se o existente foi removido (inativo), `criar` reativa com os dados da inscrição.
        beneficiario = self.beneficiario_repo.buscar_por_documento(inscricao.documento)
        if not beneficiario or not beneficiario.ativo:
            beneficiario = self.beneficiario_service.criar(
                nome_completo=inscricao.nome_completo, data_nascimento=inscricao.data_nascimento,
                documento=inscricao.documento, polo_id=inscricao.polo_id,
                responsavel_legal_nome=inscricao.nome_responsavel,
                responsavel_legal_data_nascimento=None, responsavel_legal_tipo_relacao=None,
                responsavel_legal_telefone_1=inscricao.telefone_whatsapp,
                responsavel_legal_telefone_2=None, responsavel_legal_email=inscricao.email,
                responsavel_legal_rede_social=None,
                endereco=", ".join(p for p in [inscricao.bairro, inscricao.cidade] if p),
                autoriza_whatsapp=True, observacoes_medicas=None,
                tamanho_camisa=inscricao.tamanho_camisa, tamanho_calcado=inscricao.tamanho_calcado,
            )

        matricula = self.matricula_service.matricular(beneficiario.id, turma_id)

        assert beneficiario.id is not None
        self._anexar_identidade_ao_beneficiario(inscricao, beneficiario.id, usuario_id)
        self.repo.marcar_aceita(
            inscricao_id, beneficiario_id=beneficiario.id, turma_id=turma_id, aceito_por_id=usuario_id,
        )

        modalidade = self.modalidade_repo.buscar_por_id(turma.modalidade_id)
        polo = self.polo_repo.buscar_por_id(inscricao.polo_id)
        dias = ", ".join(DIAS_SEMANA_LEGIVEL.get(d, d) for d in turma.dias_semana)
        # Mesmo motivo da inscrição: a matrícula já foi feita, falha no email
        # só fica registrada no log.
        try:
            self.email_service.enviar_aceite_lista_espera(
                destinatario=inscricao.email,
                nome_responsavel_ou_participante=inscricao.nome_responsavel or inscricao.nome_completo,
                nome_participante=inscricao.nome_completo,
                modalidade_nome=modalidade.nome if modalidade else "—", polo_nome=polo.nome if polo else "—",
                dias_semana=dias, horario_inicio=turma.horario_inicio, horario_fim=turma.horario_fim,
            )
        except Exception:
            logger.exception("Falha ao enviar email de aceite da inscrição %s para %s", inscricao_id, inscricao.email)
        return matricula

    def _anexar_identidade_ao_beneficiario(
        self, inscricao: InscricaoListaEspera, beneficiario_id: UUID, usuario_id: UUID,
    ) -> None:
        """Copia (não move) o documento de identidade da inscrição pra pasta
        do beneficiário — assim a remoção do anexo no cadastro do beneficiário
        não apaga o arquivo que a inscrição aceita ainda referencia. Beneficiário
        reaproveitado que já tem identidade anexada fica como está."""
        if not inscricao.documento_identidade_caminho:
            return
        ja_tem = any(
            d.tipo == TIPO_DOCUMENTO_IDENTIDADE for d in self.documento_repo.listar_por_beneficiario(beneficiario_id)
        )
        if ja_tem:
            return
        try:
            with armazenamento_documentos.abrir(inscricao.documento_identidade_caminho) as f:
                conteudo = f.read()
        except HTTPException:
            # Arquivo sumiu do disco — o aceite segue, só sem o anexo.
            return
        nome_arquivo = inscricao.documento_identidade_nome_arquivo or "documento_identidade"
        caminho = armazenamento_documentos.salvar(str(beneficiario_id), nome_arquivo, conteudo)
        self.documento_repo.criar(BeneficiarioDocumento(
            id=None, beneficiario_id=beneficiario_id, tipo=TIPO_DOCUMENTO_IDENTIDADE,
            nome_arquivo=nome_arquivo, caminho_arquivo=caminho,
            content_type=inscricao.documento_identidade_content_type, tamanho_bytes=len(conteudo),
            enviado_por_id=usuario_id,
        ))
