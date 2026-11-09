"""
Testes de exclusão de turma. "Excluir" é uma desativação (ativo=false),
nunca um DELETE físico — turma_id tem ON DELETE CASCADE em frequências,
matrículas, impeditivos e evidências, então apagar de verdade destruiria
o histórico de chamada.
"""
from tests.conftest import login


def _criar_turma(client, token, polo_id, modalidade_id):
    return client.post(
        "/api/v1/turmas",
        json={
            "polo_id": polo_id, "modalidade_id": modalidade_id,
            "horario_inicio": "08:00", "horario_fim": "09:00",
            "dias_semana": ["SEG"], "limite_vagas": 10,
        },
        headers={"Authorization": f"Bearer {token}"},
    ).json()


def test_excluir_turma_e_desativacao_e_some_da_listagem(client, seed_basico):
    token = login(client, "gestor.a@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    turma = _criar_turma(client, token, polo_a_id, modalidade_id)

    resp = client.patch(f"/api/v1/turmas/{turma['id']}", json={"ativo": False}, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["ativo"] is False

    resp_lista = client.get("/api/v1/turmas", headers=headers)
    assert resp_lista.status_code == 200
    assert turma["id"] not in [t["id"] for t in resp_lista.json()]


def test_gestor_de_outro_polo_nao_exclui_turma(client, seed_basico):
    token_a = login(client, "gestor.a@test.com")
    token_b = login(client, "gestor.b@test.com")
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    turma = _criar_turma(client, token_a, polo_a_id, modalidade_id)

    resp = client.patch(
        f"/api/v1/turmas/{turma['id']}", json={"ativo": False},
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert resp.status_code == 403


def _matricular_novo_beneficiario(client, headers, polo_id, turma_id, documento):
    beneficiario = client.post(
        "/api/v1/beneficiarios",
        json={
            "nome_completo": "Beneficiário Teste", "data_nascimento": "2000-01-01",
            "documento": documento, "polo_id": polo_id,
        },
        headers=headers,
    ).json()
    resp = client.post(
        f"/api/v1/beneficiarios/{beneficiario['id']}/matriculas",
        json={"turma_id": turma_id}, headers=headers,
    )
    assert resp.status_code == 201, resp.text


def test_editar_turma_altera_vagas_horario_e_dias_sem_mexer_no_resto(client, seed_basico):
    token = login(client, "gestor.a@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    turma = _criar_turma(client, token, polo_a_id, modalidade_id)

    resp = client.patch(
        f"/api/v1/turmas/{turma['id']}",
        json={"limite_vagas": 35, "horario_inicio": "14:00", "horario_fim": "15:30",
              "dias_semana": ["TER", "QUI"], "coordenador_nome": "Fulano"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    editada = resp.json()
    assert editada["limite_vagas"] == 35
    assert editada["horario_inicio"] == "14:00"
    assert editada["horario_fim"] == "15:30"
    assert editada["dias_semana"] == ["TER", "QUI"]
    assert editada["coordenador_nome"] == "Fulano"
    assert editada["modalidade_id"] == modalidade_id
    assert editada["polo_id"] == polo_a_id
    assert editada["ativo"] is True


def test_limite_de_vagas_nao_pode_ficar_abaixo_dos_matriculados(client, seed_basico):
    token = login(client, "gestor.a@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    polo_a_id = str(seed_basico["polo_a"].id)
    modalidade_id = str(seed_basico["modalidade"].id)
    turma = _criar_turma(client, token, polo_a_id, modalidade_id)
    _matricular_novo_beneficiario(client, headers, polo_a_id, turma["id"], "000.111.222-33")
    _matricular_novo_beneficiario(client, headers, polo_a_id, turma["id"], "000.111.222-44")

    resp = client.patch(f"/api/v1/turmas/{turma['id']}", json={"limite_vagas": 1}, headers=headers)
    assert resp.status_code in (400, 409, 422), resp.text
    assert "2 beneficiário" in resp.text

    resp_ok = client.patch(f"/api/v1/turmas/{turma['id']}", json={"limite_vagas": 2}, headers=headers)
    assert resp_ok.status_code == 200, resp_ok.text
    assert resp_ok.json()["limite_vagas"] == 2


def test_editar_turma_rejeita_dias_vazios_ou_invalidos(client, seed_basico):
    token = login(client, "gestor.a@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    turma = _criar_turma(client, token, str(seed_basico["polo_a"].id), str(seed_basico["modalidade"].id))

    assert client.patch(f"/api/v1/turmas/{turma['id']}", json={"dias_semana": []}, headers=headers).status_code == 422
    assert client.patch(f"/api/v1/turmas/{turma['id']}", json={"dias_semana": ["XYZ"]}, headers=headers).status_code == 422


def test_editar_turma_nao_troca_modalidade(client, seed_basico):
    """A troca de modalidade foi revertida — o campo deve ser ignorado no PATCH."""
    token = login(client, "gestor.a@test.com")
    headers = {"Authorization": f"Bearer {token}"}
    modalidade_id = str(seed_basico["modalidade"].id)
    outra = client.post("/api/v1/modalidades", json={"nome": "Natação"}, headers=headers).json()
    turma = _criar_turma(client, token, str(seed_basico["polo_a"].id), modalidade_id)

    resp = client.patch(f"/api/v1/turmas/{turma['id']}", json={"modalidade_id": outra["id"]}, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["modalidade_id"] == modalidade_id


def test_gestor_de_outro_polo_nao_edita_vagas(client, seed_basico):
    token_a = login(client, "gestor.a@test.com")
    token_b = login(client, "gestor.b@test.com")
    turma = _criar_turma(client, token_a, str(seed_basico["polo_a"].id), str(seed_basico["modalidade"].id))

    resp = client.patch(
        f"/api/v1/turmas/{turma['id']}", json={"limite_vagas": 50},
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert resp.status_code == 403
