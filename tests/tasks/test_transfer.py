"""Scenario files: export without installation ids, import bound to the importing account."""

import yaml

from aidovox.tasks.transfer import FORMAT, OWNER


def test_export_strips_ids_and_import_binds_to_this_account(instance):
    app, client, account, task, _ = instance
    owner = app.state.identity_vault.owner(account).id
    document = task["document"]
    assert document["participants"]["caller"]["person_profile_id"] == owner

    response = client.get(f"/api/tasks/{task['id']}/export")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/yaml")
    assert "filename*=UTF-8''" in response.headers["content-disposition"]
    text = response.text
    assert text.startswith("# AidoVox scenario")
    assert owner not in text and account not in text
    exported = yaml.safe_load(text)
    assert exported["format"] == FORMAT
    assert exported["document"]["participants"]["caller"]["person_profile_id"] == OWNER
    assert exported["document"]["runtime"]["telephony_profile"] == "default"

    created = client.post("/api/tasks/import", json={"yaml": text})
    assert created.status_code == 201
    imported = created.json()
    assert imported["id"] != task["id"]
    assert imported["document"]["participants"]["caller"]["person_profile_id"] == owner
    assert imported["document"]["participants"]["represented_party"]["person_profile_id"] is None
    assert imported["document"]["objective"] == document["objective"]


def test_import_accepts_a_bare_document_and_reports_problems(instance):
    _, client, _, task, _ = instance
    bare = yaml.safe_dump(task["document"], allow_unicode=True)
    assert client.post("/api/tasks/import", json={"yaml": bare}).status_code == 201

    for text in ["key: [unclosed", "- just a list", "format: something-else\ndocument: {}"]:
        response = client.post("/api/tasks/import", json={"yaml": text})
        assert response.status_code == 422
        assert response.json()["detail"]["message"]

    broken = dict(task["document"], objective=None)
    response = client.post("/api/tasks/import", json={"yaml": yaml.safe_dump(broken)})
    assert response.status_code == 422
    assert any(
        issue["path"].startswith("objective") for issue in response.json()["detail"]["issues"]
    )
