import { FormEvent, useState } from "react";
import { mensagemErroApi } from "@/lib/erros";
import { maskCPF } from "@/lib/masks";
import type { EntregaMaterial } from "@/types";
import { Modal } from "@/components/ui/Modal";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useToast } from "@/components/ui/toast/ToastContext";
import { baixarExportacao } from "@/features/fichas-execucao/FichasExecucaoPage";

interface Props {
  entrega: EntregaMaterial | null;
  nomePolo: string;
  onClose: () => void;
}

/** Pede nome e CPF de quem entregou e de quem recebeu antes de gerar o
 * Recibo de Entrega em PDF (mesmo padrão da Autorização de Imagem). Os
 * dados só vão pro documento, não ficam gravados na entrega. Campos em
 * branco saem como linha pra preencher à mão. */
export function ExportarTermoModal({ entrega, nomePolo, onClose }: Props) {
  const toast = useToast();
  const [entreguePorNome, setEntreguePorNome] = useState("");
  const [entreguePorCpf, setEntreguePorCpf] = useState("");
  const [recebidoPorNome, setRecebidoPorNome] = useState("");
  const [recebidoPorCpf, setRecebidoPorCpf] = useState("");
  const [exportando, setExportando] = useState(false);
  const [entregaAnterior, setEntregaAnterior] = useState(entrega);

  if (entrega !== entregaAnterior) {
    setEntregaAnterior(entrega);
    if (entrega) {
      setEntreguePorNome(entrega.entregue_por ?? "");
      setRecebidoPorNome(entrega.coordenador_nome ?? "");
      setEntreguePorCpf("");
      setRecebidoPorCpf("");
    }
  }

  if (!entrega) return null;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!entrega) return;
    const params = new URLSearchParams({ formato: "pdf" });
    const campos: Record<string, string> = {
      entregue_por_nome: entreguePorNome,
      entregue_por_cpf: entreguePorCpf,
      recebido_por_nome: recebidoPorNome,
      recebido_por_cpf: recebidoPorCpf,
    };
    for (const [chave, valor] of Object.entries(campos)) {
      if (valor.trim()) params.set(chave, valor.trim());
    }
    setExportando(true);
    try {
      await baixarExportacao(
        `/entregas-materiais/${entrega.id}/exportar?${params.toString()}`,
        `Recibo de Entrega de Materiais - ${nomePolo}.pdf`
      );
      onClose();
    } catch (err) {
      toast.error(mensagemErroApi(err, "Não foi possível exportar o termo."));
    } finally {
      setExportando(false);
    }
  }

  return (
    <Modal open={!!entrega} onClose={onClose} title="Exportar recibo de entrega">
      <form onSubmit={handleSubmit} className="space-y-4">
        <p className="text-sm text-gray-500">
          Confira quem entregou e quem recebeu os materiais. O que ficar em branco sai no PDF como linha pra preencher à mão.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-[1fr_11rem] gap-4">
          <Input label="Entregue por (nome)" value={entreguePorNome} onChange={(e) => setEntreguePorNome(e.target.value)} />
          <Input label="CPF" placeholder="000.000.000-00" value={entreguePorCpf} onChange={(e) => setEntreguePorCpf(maskCPF(e.target.value))} />
          <Input label="Recebido por (nome)" value={recebidoPorNome} onChange={(e) => setRecebidoPorNome(e.target.value)} />
          <Input label="CPF" placeholder="000.000.000-00" value={recebidoPorCpf} onChange={(e) => setRecebidoPorCpf(maskCPF(e.target.value))} />
        </div>
        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={exportando}>
            {exportando ? "Gerando…" : "Baixar PDF"}
          </Button>
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
        </div>
      </form>
    </Modal>
  );
}
