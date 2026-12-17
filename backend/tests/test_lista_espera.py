"""
Testes da Lista de Espera: inscrição pública (sem autenticação), listagem
de pendentes com RBAC por polo, e o aceite (cria/reaproveita Beneficiário +
Matrícula). O envio real de email é substituído por um dublê em todos os
testes (ver conftest.py, `_sem_envio_real_de_email`).
"""
import json

from app.application.lista_espera.service import _chave_ordem_nucleo
from tests.conftest import login


def _criar_turma(client, token, polo_id, modalidade_id, limite_vagas=10):
    return client.post(
        "/api/v1/turmas",
        json={
            "polo_id": polo_id, "modalidade_id": modalidade_id,
            "horario_inicio": "08:00", "horario_fim": "09:00",
            "dias_semana": ["SEG"], "limite_vagas": limite_vagas,
        },
        headers={"Authorization": f"Bearer {token}"},
    ).json()


def _inscrever(client, polo_id, modalidade_id, documento="000.111.222-33", data_nascimento="2015-01-01",
                nome_responsavel="Responsável Teste", documento_responsavel="11122233344",
                documento_identidade=None, **extras):
    """POST multipart: `dados` = JSON da inscrição; `documento_identidade` =
    tupla (nome, conteúdo, content type) opcional."""
    dados = {
        "nome_completo": "Beneficiário Teste", "data_nascimento": data_nascimento, "documento": documento,
        "nome_responsavel": nome_responsavel, "documento_responsavel": documento_responsavel,
        "telefone_whatsapp": "(11) 91234-5678",
        "email": "familia@test.com", "bairro": "Centro", "cidade": "São Paulo",
        "modalidade_id": modalidade_id, "polo_id": polo_id, "como_conheceu": "Instagram",
        **extras,
    }
    files = {"documento_identidade": documento_identidade} if documento_identidade else None
    return client.post("/api/v1/lista-espera", data={"dados": json.dumps(dados)}, files=files)


def test_opcoes_publicas_sem_autenticacao(client, seed_basico):
    resp = client.get("/api/v1/lista-espera/opcoes")
    assert resp.status_code == 200
    body = resp.json()
    nomes_polos = [p["nome"] for p in body["polos"]]
    assert "Polo A" in nomes_polos and "Polo B" in nomes_polos
    assert any(m["nome"] == "Judô" for m in body["modalidades"])


def test_opcoes_publicas_ordena_polos_por_nucleo():
    nomes = ["Polo B", "Núcleo 10 - Centro", "Polo A", "Nucleo 02 - Guarus", "Núcleo 1 - Zona Sul", "Vila - Núcleo 3"]
    assert sorted(nomes, key=_chave_ordem_nucleo) == [
        "Núcleo 1 - Zona Sul", "Nucleo 02 - Guarus", "Vila - Núcleo 3", "Núcleo 10 - Centro", "Polo A", "Polo B",
    ]


def test_inscrever_publico_cria_pendente_e_envia_confirmacao(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(client, polo_a_id, modalidade_id)
    assert resp.status_code == 201, resp.text
    assert resp.json()["nome_completo"] == "Beneficiário Teste"
    assert len(_sem_envio_real_de_email) == 1
    assert _sem_envio_real_de_email[0]["destinatario"] == "familia@test.com"
    assert "Inscrição recebida" in _sem_envio_real_de_email[0]["assunto"]


def test_inscrever_menor_sem_responsavel_falha(client, seed_basico):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(
        client, polo_a_id, modalidade_id, data_nascimento="2015-01-01",
        nome_responsavel=None, documento_responsavel=None,
    )
    assert resp.status_code == 400


def test_inscrever_menor_com_nome_responsavel_mas_sem_documento_falha(client, seed_basico):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(
        client, polo_a_id, modalidade_id, data_nascimento="2015-01-01",
        nome_responsavel="Mãe Teste", documento_responsavel=None,
    )
    assert resp.status_code == 400


def test_inscrever_menor_com_responsavel_funciona(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(
        client, polo_a_id, modalidade_id, data_nascimento="2015-01-01",
        nome_responsavel="Mãe Teste", documento_responsavel="99988877766",
    )
    assert resp.status_code == 201, resp.text


def test_inscrever_participante_mais_novo_que_a_faixa_do_projeto_falha(client, seed_basico):
    """Projeto atende de 6 a 17 anos — mais novo que isso é recusado."""
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(client, polo_a_id, modalidade_id, data_nascimento="2021-01-01")
    assert resp.status_code == 400


def test_inscrever_participante_mais_velho_que_a_faixa_do_projeto_falha(client, seed_basico):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(client, polo_a_id, modalidade_id, data_nascimento="2008-01-01")
    assert resp.status_code == 400


def test_inscrever_nos_limites_da_faixa_etaria_funciona(client, seed_basico, _sem_envio_real_de_email):
    """6 e 17 anos são os limites inclusivos da faixa atendida."""
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    seis_anos = _inscrever(client, polo_a_id, modalidade_id, documento="66666", data_nascimento="2020-01-01")
    assert seis_anos.status_code == 201, seis_anos.text

    dezessete_anos = _inscrever(client, polo_a_id, modalidade_id, documento="17171", data_nascimento="2009-01-01")
    assert dezessete_anos.status_code == 201, dezessete_anos.text


def test_gestor_so_ve_pendentes_do_proprio_polo(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    polo_b_id = str(seed_basico["polo_b"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    _inscrever(client, polo_a_id, modalidade_id, documento="11111")
    _inscrever(client, polo_b_id, modalidade_id, documento="22222")

    token_a = login(client, "gestor.a@test.com")
    resp = client.get("/api/v1/lista-espera", headers={"Authorization": f"Bearer {token_a}"})
    assert resp.status_code == 200
    documentos = [i["documento"] for i in resp.json()]
    assert documentos == ["11111"]


def test_master_ve_pendentes_de_todos_os_polos(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    polo_b_id = str(seed_basico["polo_b"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    _inscrever(client, polo_a_id, modalidade_id, documento="11111")
    _inscrever(client, polo_b_id, modalidade_id, documento="22222")

    token_master = login(client, "master@test.com")
    resp = client.get("/api/v1/lista-espera", headers={"Authorization": f"Bearer {token_master}"})
    assert resp.status_code == 200
    assert {i["documento"] for i in resp.json()} == {"11111", "22222"}


def test_aceitar_cria_beneficiario_e_matricula_e_envia_email(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="33333").json()

    resp = client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar",
        json={"turma_id": turma["id"]},
        headers={"Authorization": f"Bearer {token_master}"},
    )
    assert resp.status_code == 204, resp.text

    beneficiarios = client.get(
        "/api/v1/beneficiarios", headers={"Authorization": f"Bearer {token_master}"}
    ).json()
    criado = next(b for b in beneficiarios if b["documento"] == "33333")

    matriculas = client.get(
        f"/api/v1/beneficiarios/{criado['id']}/matriculas", headers={"Authorization": f"Bearer {token_master}"}
    ).json()
    assert any(m["turma_id"] == turma["id"] for m in matriculas)

    # 2 emails: confirmação da inscrição + aceite.
    assert len(_sem_envio_real_de_email) == 2
    assert "Inscrição aceita" in _sem_envio_real_de_email[1]["assunto"]


def test_aceitar_com_documento_existente_reaproveita_beneficiario(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    beneficiario_existente = client.post(
        "/api/v1/beneficiarios",
        json={
            "nome_completo": "Já Cadastrado", "data_nascimento": "2000-01-01",
            "documento": "44444", "polo_id": polo_a_id,
        },
        headers={"Authorization": f"Bearer {token_master}"},
    ).json()

    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="44444").json()
    resp = client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar",
        json={"turma_id": turma["id"]},
        headers={"Authorization": f"Bearer {token_master}"},
    )
    assert resp.status_code == 204, resp.text

    beneficiarios = client.get(
        "/api/v1/beneficiarios", headers={"Authorization": f"Bearer {token_master}"}
    ).json()
    documentos_444 = [b for b in beneficiarios if b["documento"] == "44444"]
    assert len(documentos_444) == 1
    assert documentos_444[0]["id"] == beneficiario_existente["id"]


def test_aceitar_turma_de_outro_polo_falha(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    polo_b_id = str(seed_basico["polo_b"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")

    turma_polo_b = _criar_turma(client, token_master, polo_b_id, modalidade_id)
    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="55555").json()

    resp = client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar",
        json={"turma_id": turma_polo_b["id"]},
        headers={"Authorization": f"Bearer {token_master}"},
    )
    assert resp.status_code == 400


def test_aceitar_duas_vezes_falha(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="66666").json()

    client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar",
        json={"turma_id": turma["id"]},
        headers={"Authorization": f"Bearer {token_master}"},
    )
    resp = client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar",
        json={"turma_id": turma["id"]},
        headers={"Authorization": f"Bearer {token_master}"},
    )
    assert resp.status_code == 400


def test_gestor_b_nao_aceita_inscricao_do_polo_a(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="77777").json()

    token_b = login(client, "gestor.b@test.com")
    resp = client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar",
        json={"turma_id": turma["id"]},
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert resp.status_code == 403


def test_inscrever_com_tamanho_invalido_falha(client, seed_basico):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    camisa = _inscrever(client, polo_a_id, modalidade_id, documento="44444", tamanho_camisa="XXXL")
    assert camisa.status_code == 400
    calcado = _inscrever(client, polo_a_id, modalidade_id, documento="55555", tamanho_calcado="99")
    assert calcado.status_code == 400


def test_aceitar_copia_tamanhos_da_inscricao_pro_beneficiario(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")
    headers = {"Authorization": f"Bearer {token_master}"}

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    inscricao = _inscrever(
        client, polo_a_id, modalidade_id, documento="77777", tamanho_camisa="12", tamanho_calcado="34",
    ).json()
    assert (inscricao["tamanho_camisa"], inscricao["tamanho_calcado"]) == ("12", "34")

    resp = client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar", json={"turma_id": turma["id"]}, headers=headers,
    )
    assert resp.status_code == 204, resp.text

    criado = next(b for b in client.get("/api/v1/beneficiarios", headers=headers).json() if b["documento"] == "77777")
    assert (criado["tamanho_camisa"], criado["tamanho_calcado"]) == ("12", "34")

    # Edição valida os tamanhos também (o PATCH não passa pela entidade).
    invalido = client.patch(f"/api/v1/beneficiarios/{criado['id']}", json={"tamanho_camisa": "ZZ"}, headers=headers)
    assert invalido.status_code == 400
    editado = client.patch(
        f"/api/v1/beneficiarios/{criado['id']}", json={"tamanho_camisa": "P", "tamanho_calcado": "36"}, headers=headers,
    )
    assert editado.status_code == 200, editado.text
    assert (editado.json()["tamanho_camisa"], editado.json()["tamanho_calcado"]) == ("P", "36")


def test_master_exclui_inscricao_pendente(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    headers = {"Authorization": f"Bearer {login(client, 'master@test.com')}"}

    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="88888").json()
    resp = client.delete(f"/api/v1/lista-espera/{inscricao['id']}", headers=headers)
    assert resp.status_code == 204, resp.text

    pendentes = client.get("/api/v1/lista-espera", headers=headers).json()
    assert all(i["id"] != inscricao["id"] for i in pendentes)
    assert client.delete(f"/api/v1/lista-espera/{inscricao['id']}", headers=headers).status_code == 404


def test_gestor_exclui_so_inscricao_do_proprio_polo(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="99999").json()

    token_b = login(client, "gestor.b@test.com")
    resp = client.delete(f"/api/v1/lista-espera/{inscricao['id']}", headers={"Authorization": f"Bearer {token_b}"})
    assert resp.status_code == 403

    token_a = login(client, "gestor.a@test.com")
    resp = client.delete(f"/api/v1/lista-espera/{inscricao['id']}", headers={"Authorization": f"Bearer {token_a}"})
    assert resp.status_code == 204, resp.text


def test_excluir_inscricao_ja_aceita_falha(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")
    headers = {"Authorization": f"Bearer {token_master}"}

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="12121").json()
    client.post(f"/api/v1/lista-espera/{inscricao['id']}/aceitar", json={"turma_id": turma["id"]}, headers=headers)

    resp = client.delete(f"/api/v1/lista-espera/{inscricao['id']}", headers=headers)
    assert resp.status_code == 400


def test_inscrever_com_turno_e_documento_identidade(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(
        client, polo_a_id, modalidade_id, turno="TARDE",
        documento_identidade=("rg.jpg", b"foto-fake", "image/jpeg"),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["turno"] == "TARDE"
    assert body["documento_identidade_nome_arquivo"] == "rg.jpg"

    token_master = login(client, "master@test.com")
    arquivo = client.get(
        f"/api/v1/lista-espera/{body['id']}/documento-identidade",
        headers={"Authorization": f"Bearer {token_master}"},
    )
    assert arquivo.status_code == 200
    assert arquivo.content == b"foto-fake"


def test_inscrever_com_turno_invalido_falha(client, seed_basico):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(client, polo_a_id, modalidade_id, turno="NOITE")
    assert resp.status_code == 422


def test_inscrever_com_documento_identidade_de_tipo_invalido_falha(client, seed_basico):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    resp = _inscrever(
        client, polo_a_id, modalidade_id,
        documento_identidade=("virus.exe", b"conteudo", "application/x-msdownload"),
    )
    assert resp.status_code == 415, resp.text


def test_documento_identidade_exige_autenticacao(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)

    inscricao = _inscrever(
        client, polo_a_id, modalidade_id, documento_identidade=("rg.pdf", b"pdf-fake", "application/pdf"),
    ).json()
    resp = client.get(f"/api/v1/lista-espera/{inscricao['id']}/documento-identidade")
    assert resp.status_code in (401, 403)


def test_aceitar_copia_documento_identidade_pro_beneficiario(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")
    headers = {"Authorization": f"Bearer {token_master}"}

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    inscricao = _inscrever(
        client, polo_a_id, modalidade_id, documento="77777",
        documento_identidade=("rg.png", b"png-fake", "image/png"),
    ).json()
    resp = client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar", json={"turma_id": turma["id"]}, headers=headers,
    )
    assert resp.status_code == 204, resp.text

    beneficiarios = client.get("/api/v1/beneficiarios", headers=headers).json()
    criado = next(b for b in beneficiarios if b["documento"] == "77777")
    documentos = client.get(f"/api/v1/beneficiarios/{criado['id']}/documentos", headers=headers).json()
    assert [d["tipo"] for d in documentos] == ["certidao_nascimento_ou_identidade"]
    arquivo = client.get(f"/api/v1/beneficiarios/documentos/{documentos[0]['id']}/arquivo", headers=headers)
    assert arquivo.content == b"png-fake"


def _gmail_fora_do_ar(monkeypatch):
    from app.infrastructure.email import enviador as enviador_module

    class _EnviadorQueFalha:
        def enviar(self, destinatario, assunto, html, texto_alternativo=None):
            raise OSError("SMTP indisponível")

    monkeypatch.setattr(enviador_module, "enviador_email", _EnviadorQueFalha())


def test_falha_no_email_nao_derruba_inscricao_nem_aceite(client, seed_basico, monkeypatch):
    """Inscrição e matrícula já estão salvas quando o email sai — falha no
    Gmail só vai pro log, a tela recebe sucesso (senão a família reenvia e
    duplica a inscrição)."""
    _gmail_fora_do_ar(monkeypatch)
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")
    headers = {"Authorization": f"Bearer {token_master}"}

    resp = _inscrever(client, polo_a_id, modalidade_id, documento="88888")
    assert resp.status_code == 201, resp.text

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    aceite = client.post(
        f"/api/v1/lista-espera/{resp.json()['id']}/aceitar", json={"turma_id": turma["id"]}, headers=headers,
    )
    assert aceite.status_code == 204, aceite.text
    pendentes = client.get("/api/v1/lista-espera", headers=headers).json()
    assert all(p["id"] != resp.json()["id"] for p in pendentes)


def test_aceitar_em_turma_de_outra_modalidade_do_mesmo_polo(client, seed_basico, _sem_envio_real_de_email):
    """Inscreveu numa modalidade, mas a vaga abriu em outra do mesmo polo: a
    matrícula segue a turma escolhida e o email de aceite cita a modalidade da turma."""
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_inscrita = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")
    headers = {"Authorization": f"Bearer {token_master}"}
    natacao = client.post("/api/v1/modalidades", json={"nome": "Natação"}, headers=headers).json()

    turma_natacao = _criar_turma(client, token_master, polo_a_id, natacao["id"])
    inscricao = _inscrever(client, polo_a_id, modalidade_inscrita, documento="77777").json()

    resp = client.post(
        f"/api/v1/lista-espera/{inscricao['id']}/aceitar", json={"turma_id": turma_natacao["id"]}, headers=headers,
    )
    assert resp.status_code == 204, resp.text

    criado = next(b for b in client.get("/api/v1/beneficiarios", headers=headers).json() if b["documento"] == "77777")
    matriculas = client.get(f"/api/v1/beneficiarios/{criado['id']}/matriculas", headers=headers).json()
    assert [m["turma_id"] for m in matriculas] == [turma_natacao["id"]]

    assert "Natação" in _sem_envio_real_de_email[-1]["html"]
    assert "Judô" not in _sem_envio_real_de_email[-1]["html"]
    assert client.get("/api/v1/lista-espera", headers=headers).json() == []


def test_aceitar_em_turma_excluida_falha(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")
    headers = {"Authorization": f"Bearer {token_master}"}

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id)
    client.patch(f"/api/v1/turmas/{turma['id']}", json={"ativo": False}, headers=headers)
    inscricao = _inscrever(client, polo_a_id, modalidade_id, documento="88888").json()

    resp = client.post(f"/api/v1/lista-espera/{inscricao['id']}/aceitar", json={"turma_id": turma["id"]}, headers=headers)
    assert resp.status_code == 400
    assert len(client.get("/api/v1/lista-espera", headers=headers).json()) == 1


def test_aceitar_em_turma_lotada_falha_e_inscricao_continua_pendente(client, seed_basico, _sem_envio_real_de_email):
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    token_master = login(client, "master@test.com")
    headers = {"Authorization": f"Bearer {token_master}"}

    turma = _criar_turma(client, token_master, polo_a_id, modalidade_id, limite_vagas=1)
    primeira = _inscrever(client, polo_a_id, modalidade_id, documento="91919").json()
    segunda = _inscrever(client, polo_a_id, modalidade_id, documento="92929").json()
    assert client.post(
        f"/api/v1/lista-espera/{primeira['id']}/aceitar", json={"turma_id": turma["id"]}, headers=headers,
    ).status_code == 204

    resp = client.post(f"/api/v1/lista-espera/{segunda['id']}/aceitar", json={"turma_id": turma["id"]}, headers=headers)
    assert resp.status_code == 400
    assert [i["id"] for i in client.get("/api/v1/lista-espera", headers=headers).json()] == [segunda["id"]]
    nao_criado = [b for b in client.get("/api/v1/beneficiarios", headers=headers).json() if b["documento"] == "92929"]
    assert nao_criado == []
