import { useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Beneficiario, Matricula, Modalidade, Polo, Turma } from "@/types";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { PageHeader } from "@/components/ui/PageHeader";
import { Spinner } from "@/components/ui/Spinner";
import { staggerStyle } from "@/lib/animation";
import { maskCPF, maskTelefone } from "@/lib/masks";
import { formatarData } from "@/lib/format";
import { exportarPdf } from "@/lib/exportarPdf";
import { useToast } from "@/components/ui/toast/ToastContext";

/** Modalidades impressas no modelo oficial, na ordem do modelo. */
const MODALIDADES_MODELO = ["FUTSAL", "VOLEI", "HANDEBOL", "JIU-JITSU", "KARATÊ"];

const MESES = [
  "janeiro", "fevereiro", "março", "abril", "maio", "junho",
  "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
];

function normalizar(texto: string) {
  return texto.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-zA-Z]/g, "").toUpperCase();
}

function idade(dataNascimento: string): number | null {
  const [ano, mes, dia] = dataNascimento.split("-").map(Number);
  if (!ano || !mes || !dia) return null;
  const hoje = new Date();
  let anos = hoje.getFullYear() - ano;
  if (hoje.getMonth() + 1 < mes || (hoje.getMonth() + 1 === mes && hoje.getDate() < dia)) anos -= 1;
  return anos;
}

function Marca({ marcado }: { marcado: boolean }) {
  return <span className="whitespace-pre">( {marcado ? "X" : " "} )</span>;
}

/** Valor sublinhado no lugar das linhas "______" do termo do modelo. */
function Campo({ valor, largura = "8rem" }: { valor?: string | null; largura?: string }) {
  return (
    <span
      className="inline-block border-b border-black text-center font-semibold align-bottom px-1"
      style={{ minWidth: largura }}
    >
      {valor || " "}
    </span>
  );
}

/**
 * Ficha de Inscrição de crianças/jovens no layout do modelo oficial
 * ("FICHA DE INSCRIÇÃO CRIANÇAS_JOVENS.v2"): logos do Conexão Esporte e do
 * Instituto Nata, quadro com dados do responsável/menor e o Termo de
 * Autorização de Uso de Imagem. Pré-preenchida com o cadastro; o que o
 * sistema não guarda (RG, complemento, deficiência, kimono…) é informado
 * no formulário acima e vai só para o documento — nada é gravado.
 */
export function FichaInscricaoPage() {
  const toast = useToast();
  const { id } = useParams<{ id: string }>();
  const { data: beneficiarios = [], isLoading: carregando } = useQuery({
    queryKey: ["beneficiarios"],
    queryFn: () => api.get<Beneficiario[]>("/beneficiarios").then((r) => r.data),
  });
  const { data: polos = [] } = useQuery({
    queryKey: ["polos"],
    queryFn: () => api.get<Polo[]>("/polos").then((r) => r.data),
  });
  const { data: modalidades = [] } = useQuery({
    queryKey: ["modalidades"],
    queryFn: () => api.get<Modalidade[]>("/modalidades").then((r) => r.data),
  });
  const { data: turmas = [] } = useQuery({
    queryKey: ["turmas"],
    queryFn: () => api.get<Turma[]>("/turmas").then((r) => r.data),
  });
  const { data: matriculas = [] } = useQuery({
    queryKey: ["beneficiarios", id, "matriculas"],
    queryFn: () => api.get<Matricula[]>(`/beneficiarios/${id}/matriculas`).then((r) => r.data),
    enabled: !!id,
  });
  const beneficiario = beneficiarios.find((b) => b.id === id) ?? null;

  const [rgResponsavel, setRgResponsavel] = useState("");
  const [cpfResponsavel, setCpfResponsavel] = useState("");
  const [rgMenor, setRgMenor] = useState("");
  const [complemento, setComplemento] = useState("");
  const [numero, setNumero] = useState("");
  const [cidade, setCidade] = useState("Rio de Janeiro");
  const [deficiencia, setDeficiencia] = useState<"" | "sim" | "nao">("");
  const [deficienciaQual, setDeficienciaQual] = useState("");
  const [bermuda, setBermuda] = useState("");
  const [chinelo, setChinelo] = useState("");
  const [kimono, setKimono] = useState("");
  const [datarHoje, setDatarHoje] = useState(true);
  const [exportando, setExportando] = useState(false);
  const documentoRef = useRef<HTMLDivElement>(null);

  // Modalidades e horário saem das matrículas ativas (turma -> modalidade /
  // horário de início). Sem matrícula ativa, cai nas modalidades da listagem.
  const { nomesModalidades, manha, tarde } = useMemo(() => {
    const turmasAtivas = matriculas
      .filter((m) => m.ativo)
      .map((m) => turmas.find((t) => t.id === m.turma_id))
      .filter((t): t is Turma => !!t);
    const idsModalidade = turmasAtivas.length
      ? turmasAtivas.map((t) => t.modalidade_id)
      : beneficiario?.modalidades_matriculado ?? [];
    const nomes = Array.from(
      new Set(idsModalidade.map((mid) => modalidades.find((m) => m.id === mid)?.nome).filter((n): n is string => !!n))
    );
    const horas = turmasAtivas.map((t) => Number(t.horario_inicio.split(":")[0]));
    return {
      nomesModalidades: nomes,
      manha: horas.some((h) => h < 12),
      tarde: horas.some((h) => h >= 12),
    };
  }, [matriculas, turmas, modalidades, beneficiario]);

  const modalidadesNormalizadas = nomesModalidades.map(normalizar);
  const modalidadesExtras = nomesModalidades.filter(
    (n) => !MODALIDADES_MODELO.some((m) => normalizar(m) === normalizar(n))
  );

  async function baixarPdf() {
    if (!documentoRef.current || !beneficiario) return;
    setExportando(true);
    try {
      const nomeArquivo = beneficiario.nome_completo
        .normalize("NFD").replace(/[̀-ͯ]/g, "")
        .replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase();
      await exportarPdf(documentoRef.current, `ficha-inscricao-${nomeArquivo}.pdf`);
    } catch {
      toast.error("Não foi possível gerar o PDF. Tente novamente.");
    } finally {
      setExportando(false);
    }
  }

  if (carregando) {
    return <Spinner label="Carregando…" />;
  }

  if (!beneficiario) {
    return (
      <div className="space-y-4">
        <PageHeader title="Ficha de inscrição" />
        <Card>
          <p className="text-gray-500">Beneficiário não encontrado.</p>
          <Link to="/beneficiarios" className="text-brand text-sm font-medium hover:underline">
            ← Voltar para beneficiários
          </Link>
        </Card>
      </div>
    );
  }

  const poloNome = polos.find((p) => p.id === beneficiario.polo_id)?.nome ?? "";
  const telefones = [beneficiario.responsavel_legal_telefone_1, beneficiario.responsavel_legal_telefone_2]
    .filter((t): t is string => !!t)
    .map(maskTelefone)
    .join(" / ");
  const idadeMenor = idade(beneficiario.data_nascimento);
  const documentoResponsavel = [rgResponsavel, cpfResponsavel].filter(Boolean).join(" / ");
  const agora = new Date();

  const celula = "border border-black px-2 py-1 align-top";
  const rotulo = "font-bold";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Ficha de inscrição"
        subtitle={`Ficha pré-preenchida para ${beneficiario.nome_completo}.`}
      />

      <Card className="animate-fade-in-up" style={staggerStyle(0)}>
        <p className="text-sm text-gray-500 mb-4">
          Os campos abaixo não ficam no cadastro — preencha se quiser que já saiam na ficha. Eles vão só para o
          documento, nada é gravado.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Input label="RG do responsável" value={rgResponsavel} onChange={(e) => setRgResponsavel(e.target.value)} />
          <Input
            label="CPF do responsável"
            value={cpfResponsavel}
            onChange={(e) => setCpfResponsavel(maskCPF(e.target.value))}
            inputMode="numeric"
          />
          <Input label="RG do menor" value={rgMenor} onChange={(e) => setRgMenor(e.target.value)} />
          <Input label="Nº (endereço)" value={numero} onChange={(e) => setNumero(e.target.value)} />
          <Input label="Complemento" value={complemento} onChange={(e) => setComplemento(e.target.value)} />
          <Input label="Cidade" value={cidade} onChange={(e) => setCidade(e.target.value)} />
          <Select
            label="Possui alguma deficiência?"
            value={deficiencia}
            onChange={(e) => setDeficiencia(e.target.value as "" | "sim" | "nao")}
          >
            <option value="">Deixar em branco</option>
            <option value="nao">Não</option>
            <option value="sim">Sim</option>
          </Select>
          <Input
            label="Se sim, qual?"
            value={deficienciaQual}
            onChange={(e) => setDeficienciaQual(e.target.value)}
            disabled={deficiencia !== "sim"}
          />
          <div />
          <Input label="Tamanho da bermuda" value={bermuda} onChange={(e) => setBermuda(e.target.value)} />
          <Input label="Tamanho do chinelo" value={chinelo} onChange={(e) => setChinelo(e.target.value)} />
          <Input label="Tamanho do kimono" value={kimono} onChange={(e) => setKimono(e.target.value)} />
        </div>
        <label className="flex items-center gap-2 mt-4 text-sm text-gray-700">
          <input type="checkbox" checked={datarHoje} onChange={(e) => setDatarHoje(e.target.checked)} />
          Já preencher a data de hoje no termo
        </label>
        <div className="mt-4 flex gap-3">
          <Button onClick={baixarPdf} disabled={exportando}>{exportando ? "Gerando…" : "Baixar PDF"}</Button>
          <Link to="/beneficiarios">
            <Button variant="secondary" type="button">Voltar</Button>
          </Link>
        </div>
      </Card>

      <div className="overflow-x-auto">
        {/* Largura fixa de folha A4 (794px a 96dpi) para o PDF sair igual ao modelo. */}
        <div
          ref={documentoRef}
          className="bg-white shadow-sm mx-auto text-black text-[13px] leading-snug"
          style={{ width: 794, padding: "36px 56px 48px", fontFamily: "Calibri, Carlito, Arial, sans-serif" }}
        >
          <div className="flex items-start justify-between">
            <img src="/logo.png" alt="Conexão Esporte" style={{ width: 118, height: 118 }} className="object-contain" />
            <img
              src="/logo-instituto-nata.png"
              alt="Instituto Nata"
              style={{ width: 120 }}
              className="object-contain mt-1"
            />
          </div>
          <h1 className="text-center font-bold text-lg -mt-8 mb-12">FICHA DE INSCRIÇÃO</h1>

          <table className="w-full border-collapse">
            <tbody>
              <tr style={{ height: 46 }}>
                <td className={celula} colSpan={3} style={{ width: "70%" }}>
                  <span className={rotulo}>Nome Resp.:</span> {beneficiario.responsavel_legal_nome ?? ""}
                </td>
                <td className={celula}>
                  <span className={rotulo}>RG/CPF</span> {documentoResponsavel}
                </td>
              </tr>
              <tr style={{ height: 46 }}>
                <td className={celula} colSpan={4}>
                  <span className={rotulo}>Endereço:</span> {beneficiario.endereco ?? ""}
                  {numero ? `, nº ${numero}` : ""}
                </td>
              </tr>
              <tr style={{ height: 46 }}>
                <td className={celula} colSpan={4}>
                  <span className={rotulo}>Complemento:</span> {complemento}
                </td>
              </tr>
              <tr style={{ height: 46 }}>
                <td className={celula} colSpan={4}>
                  <span className={rotulo}>Tel. Responsável:</span> {telefones}
                </td>
              </tr>
              <tr style={{ height: 46 }}>
                <td className={`${celula} border-r-0`} colSpan={2}>
                  <span className={rotulo}>Nome do menor:</span> {beneficiario.nome_completo}
                </td>
                <td className={`${celula} border-l-0`} colSpan={2}>
                  <span className={rotulo}>Data de Nascimento:</span> {formatarData(beneficiario.data_nascimento)}
                </td>
              </tr>
              <tr style={{ height: 46 }}>
                <td className={celula} colSpan={4}>
                  <div className="grid grid-cols-3 gap-2">
                    <span><span className={rotulo}>RG:</span> {rgMenor}</span>
                    <span><span className={rotulo}>CPF:</span> {maskCPF(beneficiario.documento)}</span>
                    <span><span className={rotulo}>Idade:</span> {idadeMenor ?? ""}</span>
                  </div>
                </td>
              </tr>
              <tr>
                <td className={`${celula} font-bold`} style={{ width: "30%" }}>
                  Horário da atividade:
                  <div>
                    Manhã <Marca marcado={manha} />&nbsp;&nbsp;&nbsp;&nbsp;Tarde <Marca marcado={tarde} />
                  </div>
                </td>
                <td className={`${celula} font-bold`} colSpan={3}>
                  Modalidades:
                  <div className="flex flex-wrap gap-x-4">
                    {MODALIDADES_MODELO.map((m) => (
                      <span key={m}>
                        {m} <Marca marcado={modalidadesNormalizadas.includes(normalizar(m))} />
                      </span>
                    ))}
                    {modalidadesExtras.map((m) => (
                      <span key={m}>
                        {m.toUpperCase()} <Marca marcado />
                      </span>
                    ))}
                  </div>
                </td>
              </tr>
              <tr>
                <td className={`${celula} font-bold`} colSpan={4}>
                  Possui alguma deficiência:
                  <div>
                    Sim <Marca marcado={deficiencia === "sim"} />&nbsp;&nbsp;Se for sim qual?{" "}
                    <span className="font-normal">{deficiencia === "sim" ? deficienciaQual : ""}</span>
                  </div>
                  <div>
                    Não <Marca marcado={deficiencia === "nao"} />
                  </div>
                </td>
              </tr>
              <tr>
                <td className={celula} colSpan={4}>
                  <span className={rotulo}>POLO</span> {poloNome}
                </td>
              </tr>
              <tr>
                <td className={`${celula} font-bold`} colSpan={4}>
                  <div className="flex flex-wrap gap-x-5">
                    <span>TAMANHO: CAMISA ( {beneficiario.tamanho_camisa || "  "} )</span>
                    <span>BERMUDA ( {bermuda || "  "} )</span>
                    <span>CHINELO ( {chinelo || "  "} )</span>
                    <span>TÊNIS ( {beneficiario.tamanho_calcado || "  "} )</span>
                    <span>KIMONO ( {kimono || "  "} )</span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>

          <h2 className="text-center font-bold mt-12 mb-6">TERMO DE AUTORIZAÇÃO DE USO DE IMAGEM</h2>

          <p className="text-justify" style={{ lineHeight: 1.7 }}>
            Eu, <Campo valor={beneficiario.responsavel_legal_nome} largura="22rem" />, portador da Cédula de
            Identidade nº <Campo valor={rgResponsavel} largura="9rem" />, inscrito no CPF sob nº{" "}
            <Campo valor={cpfResponsavel} largura="9rem" />, residente à Rua{" "}
            <Campo valor={beneficiario.endereco} largura="18rem" />, nº <Campo valor={numero} largura="4rem" />, na
            cidade de <Campo valor={cidade} largura="12rem" />, <strong>AUTORIZO o uso de minha imagem</strong> (ou
            e/do menor) <Campo valor={beneficiario.nome_completo} largura="18rem" /> sob minha responsabilidade em
            fotos ou filme, sem finalidade comercial, para ser utilizada no trabalho(s) junto ao{" "}
            <strong>INSTITUTO NOVAS ATITUDES TRANSFORMAM O AMANHÃ.</strong>
          </p>
          <p className="text-justify mt-1">
            A presente autorização é concedida a título gratuito, abrangendo o uso da imagem acima mencionada em todo
            território nacional e no exterior, em todas as suas modalidades e, em destaque, das seguintes formas: (I)
            home page; (II) cartazes; (III) Redes Sociais (IV); divulgação em geral. Por esta ser a expressão da minha
            vontade declaro que autorizo o uso acima descrito sem que nada haja a ser reclamado a título de direitos
            conexos à minha imagem ou a qualquer outro. Em conformidade com os artigos 7º e 11º da Lei 13.709 de 2018,
            Lei Geral de Proteção de Dados.
          </p>

          <p className="text-right mt-8">
            {cidade || "Rio de Janeiro"}, <Campo valor={datarHoje ? String(agora.getDate()) : ""} largura="2.5rem" /> de{" "}
            <Campo valor={datarHoje ? MESES[agora.getMonth()] : ""} largura="9rem" /> de{" "}
            <Campo valor={datarHoje ? String(agora.getFullYear()) : ""} largura="4rem" />.
          </p>

          <div className="flex justify-end mt-16">
            <div className="text-center" style={{ width: 380 }}>
              <div className="border-t border-black" />
              <div className="mt-1">{beneficiario.responsavel_legal_nome ?? ""}</div>
              <div className="text-xs">Assinatura do responsável</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
