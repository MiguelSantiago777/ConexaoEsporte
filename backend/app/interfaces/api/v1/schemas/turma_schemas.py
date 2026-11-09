"""DTOs de Turma."""
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

DIAS_VALIDOS = {"SEG", "TER", "QUA", "QUI", "SEX", "SAB", "DOM"}


class TurmaCreateRequest(BaseModel):
    polo_id: UUID
    modalidade_id: UUID
    professor_id: UUID | None = None
    horario_inicio: str = Field(..., examples=["08:00"])
    horario_fim: str = Field(..., examples=["09:30"])
    dias_semana: list[str] = Field(..., examples=[["SEG", "QUA", "SEX"]])
    limite_vagas: int = Field(..., gt=0, examples=[20])
    coordenador_nome: str | None = Field(default=None, max_length=150)
    monitor_nome: str | None = Field(default=None, max_length=150)
    periodicidade: str | None = Field(default=None, max_length=50, examples=["Semanal"])
    # Matricula na hora os beneficiários do polo com interesse nesta modalidade
    # (ver GET /turmas/interessados), até o limite de vagas.
    matricular_interessados: bool = False

    @field_validator("dias_semana")
    @classmethod
    def validar_dias(cls, v: list[str]) -> list[str]:
        invalidos = set(v) - DIAS_VALIDOS
        if invalidos:
            raise ValueError(f"Dias inválidos: {invalidos}. Use: {DIAS_VALIDOS}")
        return v


class TurmaUpdateRequest(BaseModel):
    professor_id: UUID | None = None
    horario_inicio: str | None = None
    horario_fim: str | None = None
    dias_semana: list[str] | None = None
    limite_vagas: int | None = Field(default=None, gt=0)
    coordenador_nome: str | None = Field(default=None, max_length=150)
    monitor_nome: str | None = Field(default=None, max_length=150)
    periodicidade: str | None = Field(default=None, max_length=50)
    ativo: bool | None = None

    @field_validator("dias_semana")
    @classmethod
    def validar_dias(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        if not v:
            raise ValueError("Informe ao menos um dia da semana.")
        invalidos = set(v) - DIAS_VALIDOS
        if invalidos:
            raise ValueError(f"Dias inválidos: {invalidos}. Use: {DIAS_VALIDOS}")
        return v


class InteressadosResponse(BaseModel):
    total: int


class TurmaResponse(BaseModel):
    id: UUID
    polo_id: UUID
    modalidade_id: UUID
    professor_id: UUID | None
    horario_inicio: str
    horario_fim: str
    dias_semana: list[str]
    limite_vagas: int
    vagas_ocupadas: int = 0
    coordenador_nome: str | None = None
    monitor_nome: str | None = None
    periodicidade: str | None = None
    ativo: bool = True

    model_config = {"from_attributes": True}
