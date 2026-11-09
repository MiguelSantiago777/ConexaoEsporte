import { FormEvent, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { mensagemErroApi } from "@/lib/erros";
import type { Turma } from "@/types";
import { Modal } from "@/components/ui/Modal";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useToast } from "@/components/ui/toast/ToastContext";

const DIAS = ["SEG", "TER", "QUA", "QUI", "SEX", "SAB", "DOM"];

interface Props {
  turma: Turma | null;
  titulo: string;
  onClose: () => void;
  onSalvo: () => void;
}

// Polo e modalidade não são editáveis aqui de propósito: trocar a modalidade de
// uma turma já com matriculados foi revertido (93398bd). Para isso, cria-se
// uma turma nova.
function formDaTurma(turma: Turma) {
  return {
    horario_inicio: turma.horario_inicio,
    horario_fim: turma.horario_fim,
    dias_semana: turma.dias_semana,
    limite_vagas: turma.limite_vagas,
    coordenador_nome: turma.coordenador_nome ?? "",
    monitor_nome: turma.monitor_nome ?? "",
    periodicidade: turma.periodicidade ?? "",
  };
}

type FormTurma = ReturnType<typeof formDaTurma>;

/** Só manda o que mudou — o PATCH ignora campos ausentes. */
function camposAlterados(turma: Turma, form: FormTurma): Partial<FormTurma> {
  const original = formDaTurma(turma);
  const alterados: Partial<FormTurma> = {};
  (Object.keys(form) as (keyof FormTurma)[]).forEach((k) => {
    const mudou =
      k === "dias_semana"
        ? [...form.dias_semana].sort().join(",") !== [...original.dias_semana].sort().join(",")
        : form[k] !== original[k];
    if (mudou) (alterados as Record<string, unknown>)[k] = form[k];
  });
  return alterados;
}

export function EditarTurmaModal({ turma, titulo, onClose, onSalvo }: Props) {
  const toast = useToast();
  const [form, setForm] = useState(() => (turma ? formDaTurma(turma) : null));
  const [turmaAnterior, setTurmaAnterior] = useState(turma);

  if (turma !== turmaAnterior) {
    setTurmaAnterior(turma);
    if (turma) setForm(formDaTurma(turma));
  }

  const salvarMutation = useMutation({
    mutationFn: (payload: { id: string; dados: Partial<FormTurma> }) => api.patch(`/turmas/${payload.id}`, payload.dados),
    onSuccess: () => onSalvo(),
    onError: (err: unknown) => toast.error(mensagemErroApi(err, "Erro ao salvar alterações.")),
  });

  if (!turma || !form) return null;

  const minimoVagas = Math.max(1, turma.vagas_ocupadas);

  function toggleDia(dia: string) {
    setForm((f) =>
      f && {
        ...f,
        dias_semana: f.dias_semana.includes(dia) ? f.dias_semana.filter((d) => d !== dia) : [...f.dias_semana, dia],
      }
    );
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!turma || !form) return;
    if (form.dias_semana.length === 0) {
      toast.error("Selecione ao menos um dia da semana.");
      return;
    }
    if (form.limite_vagas < turma.vagas_ocupadas) {
      toast.error(`Esta turma já tem ${turma.vagas_ocupadas} matriculado(s). O limite não pode ser menor que isso.`);
      return;
    }
    const dados = camposAlterados(turma, form);
    if (Object.keys(dados).length === 0) {
      onClose();
      return;
    }
    salvarMutation.mutate({ id: turma.id, dados });
  }

  return (
    <Modal open={!!turma} onClose={onClose} title={`Editar turma — ${titulo}`}>
      <form onSubmit={handleSubmit} className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Input label="Horário início" type="time" value={form.horario_inicio}
          onChange={(e) => setForm({ ...form, horario_inicio: e.target.value })} required />
        <Input label="Horário fim" type="time" value={form.horario_fim}
          onChange={(e) => setForm({ ...form, horario_fim: e.target.value })} required />
        <div className="sm:col-span-2">
          <span className="block text-sm font-medium text-gray-700 mb-1">Dias da semana</span>
          <div className="flex flex-wrap gap-2">
            {DIAS.map((d) => (
              <button type="button" key={d} onClick={() => toggleDia(d)}
                className={`px-3 py-1 rounded-full text-sm font-medium border transition-colors ${form.dias_semana.includes(d) ? "bg-accent text-brand-dark border-accent" : "bg-white border-gray-300 text-gray-600 hover:bg-gray-50"}`}>
                {d}
              </button>
            ))}
          </div>
        </div>
        <div>
          <Input label="Limite de vagas" type="number" min={minimoVagas} value={form.limite_vagas}
            onChange={(e) => setForm({ ...form, limite_vagas: Number(e.target.value) })} required />
          <p className="mt-1 text-xs text-gray-500 tabular-nums">
            {turma.vagas_ocupadas} matriculado(s) hoje
          </p>
        </div>
        <Input label="Periodicidade" placeholder="ex.: Semanal" value={form.periodicidade}
          onChange={(e) => setForm({ ...form, periodicidade: e.target.value })} />
        <Input label="Coordenador" value={form.coordenador_nome}
          onChange={(e) => setForm({ ...form, coordenador_nome: e.target.value })} />
        <Input label="Monitor" value={form.monitor_nome}
          onChange={(e) => setForm({ ...form, monitor_nome: e.target.value })} />
        <div className="sm:col-span-2 flex flex-wrap gap-3">
          <Button type="submit" disabled={salvarMutation.isPending}>
            {salvarMutation.isPending ? "Salvando…" : "Salvar alterações"}
          </Button>
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
        </div>
      </form>
    </Modal>
  );
}
