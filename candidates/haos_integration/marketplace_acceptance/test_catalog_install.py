"""Run inside the pinned Home Assistant Core Marketplace test suite."""

import json
import os
import runpy
import sys
from http import HTTPStatus
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components.marketplace.const import RESTART_ISSUE_PREFIX
from homeassistant.components.update import DOMAIN as UPDATE_DOMAIN
from homeassistant.components.update import UpdateService
from homeassistant.const import Platform
from homeassistant.core import Context
from homeassistant.helpers import entity_registry, issue_registry
from homeassistant.setup import async_setup_component
from tests.components.marketplace import github_api_calls, mocked_response
from tests.components.marketplace.const import REPOSITORY_INTEGRATION


@pytest.fixture(scope="module")
def projected_source(tmp_path_factory):
    """Use one isolated Git tag for the ZIP and both raw metadata responses."""
    root = Path(os.environ["ASH_SOURCE_ROOT"])
    rehearsal = runpy.run_path(str(root / "scripts/rehearse-haos-source.py"))
    git = rehearsal["git"]
    commit = git("rev-parse", "HEAD", repo=root).decode().strip()
    files = rehearsal["collect"](commit, repo=root)
    component = rehearsal["COMPONENT"]
    version = json.loads(files[component + "manifest.json"])["version"]
    project = tmp_path_factory.mktemp("catalog-projection")
    git("init", "-q", repo=project)

    def release(tag, payload):
        for name, data in payload.items():
            output = project / name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
        git("add", ".", repo=project)
        git(
            "-c",
            "user.name=Catalog fixture",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            f"Catalog fixture {tag}",
            repo=project,
        )
        git("tag", tag, repo=project)
        ref = f"refs/tags/{tag}"
        bundle = project.parent / f"catalog-source-{tag}.zip"
        bundle.write_bytes(
            git(
                "archive",
                "--format=zip",
                "--prefix=catalog-fixture/",
                ref,
                repo=project,
            )
        )
        rehearsal["verify_source_zip"](bundle, payload)
        raw = {
            name: git("show", f"{ref}:{name}", repo=project)
            for name in ("hacs.json", component + "manifest.json")
        }
        return tag, payload, bundle.read_bytes(), raw

    major, minor, patch_level = map(int, version.split("."))
    next_version = f"{major}.{minor}.{patch_level + 1}"
    update = dict(files)
    manifest = json.loads(files[component + "manifest.json"])
    manifest["version"] = next_version
    update[component + "manifest.json"] = json.dumps(manifest).encode()
    # A visible difference between on-disk B and the already imported A module.
    update[component + "__init__.py"] += b"\nCATALOG_TEST_VERSION_B = True\n"
    return component, release(version, files), release(next_version, update)


@pytest.mark.parametrize("github_token", [None])
@pytest.mark.parametrize(
    "manifest_present,operation",
    [(True, "update"), (True, "remove"), (False, None)],
    ids=["catalog", "native-removal", "missing-raw-manifest"],
)
async def test_agentic_catalog_install(
    hass,
    hass_ws_client,
    hass_client,
    hass_storage,
    hass_admin_user,
    marketplace,
    aioclient_mock,
    response_mocker,
    config_dir,
    projected_source,
    manifest_present,
    operation,
    monkeypatch,
):
    """An admin uses the native install command without a GitHub connection."""
    component, initial, updated = projected_source
    version, files, bundle, raw = initial
    repository = marketplace.repositories.get_by_full_name(REPOSITORY_INTEGRATION)
    assert not marketplace.configuration.token
    assert not repository.data.installed
    assert marketplace.repositories.is_default(repository.data.id)
    # Keep the seeded catalog entry ID but use a synthetic source without recordings.
    source = "offline-catalog-fixture/agentic-temperature"
    repository.data.full_name = source
    repository.data.last_version = version
    archive_url = f"https://github.com/{source}/archive/refs/tags/{version}.zip"
    response_mocker.add(
        archive_url, mocked_response(archive_url, content=bundle), keep=True
    )
    raw_urls = []
    for path, data in raw.items():
        url = f"https://raw.githubusercontent.com/{source}/{version}/{path}"
        raw_urls.append(url)
        response = (
            mocked_response(url, content=data)
            if manifest_present or path == "hacs.json"
            else mocked_response(url, status=HTTPStatus.NOT_FOUND)
        )
        response_mocker.add(url, response, keep=True)

    # Do not reuse the upstream test suite's shared custom_components namespace.
    monkeypatch.delitem(sys.modules, "custom_components", raising=False)
    client = await hass_ws_client(hass)
    aioclient_mock.mock_calls.clear()
    await client.send_json_auto_id(
        {
            "type": "marketplace/repository/install",
            "repository": repository.data.id,
        }
    )
    result = await client.receive_json()
    requested = {str(call[1]) for call in aioclient_mock.mock_calls}
    assert {archive_url, *raw_urls} <= requested
    installed = config_dir / component

    if manifest_present:
        assert result["success"], result
        assert repository.data.installed_version == version
        assert not github_api_calls(aioclient_mock)
        assert_installed_bytes(installed, component, files)
        # Fresh discovery is separate from saving the config entry.
        assert not repository.pending_restart
        entry, sources = await exercise_setup_handoff(hass, hass_client, installed.name)
        archive_requests = [
            str(url)
            for _, url, _, _ in aioclient_mock.mock_calls
            if str(url) == archive_url
        ]
        assert archive_requests == [archive_url]
        assert not github_api_calls(aioclient_mock)
        if operation == "update":
            await exercise_native_update(
                hass,
                repository,
                response_mocker,
                aioclient_mock,
                source,
                installed,
                component,
                updated,
                entry,
                sources,
                hass_storage,
                hass_admin_user.id,
            )
        else:
            await exercise_native_removal(
                hass,
                hass_client,
                client,
                repository,
                aioclient_mock,
                installed,
                component,
                files,
                version,
                entry,
                sources,
            )
    else:
        assert not result["success"], result
        assert not repository.data.installed
        assert not installed.exists()
        assert github_api_calls(aioclient_mock), requested


async def exercise_setup_handoff(hass, hass_client, domain):
    """Dismiss native setup, reopen it without reinstalling, then read explicitly."""
    assert await async_setup_component(hass, "config", {})
    registry = entity_registry.async_get(hass)
    sources = [
        registry.async_get_or_create(
            "sensor",
            "catalog_handoff_fixture",
            name,
            original_name=label,
            original_device_class="temperature",
        ).entity_id
        for name, label in (("chosen", "Catalog Hallway"), ("canary", "Catalog Office"))
    ]
    for entity, value in zip(sources, ("23.5", "19.5"), strict=True):
        hass.states.async_set(
            entity, value, {"device_class": "temperature", "unit_of_measurement": "°C"}
        )

    client = await hass_client()
    flow_url = "/api/config/config_entries/flow"
    options_url = "/api/config/config_entries/options/flow"
    reads = []
    original_get = type(hass.states).get

    def tracked_get(states, entity_id):
        if entity_id in sources:
            reads.append(entity_id)
        return original_get(states, entity_id)

    async def post(url, payload):
        response = await client.post(url, json=payload)
        assert response.status == HTTPStatus.OK, await response.text()
        return await response.json()

    with patch.object(type(hass.states), "get", tracked_get):
        assert not hass.config_entries.async_entries(domain)
        shown = await post(flow_url, {"handler": domain})
        assert shown["type"] == "form"
        dismissed = await client.delete(f"{flow_url}/{shown['flow_id']}")
        assert dismissed.status == HTTPStatus.OK
        assert not hass.config_entries.async_entries(domain)
        assert reads == []

        handlers = await client.get("/api/config/config_entries/flow_handlers")
        assert handlers.status == HTTPStatus.OK
        assert domain in await handlers.json()
        reopened = await post(flow_url, {"handler": domain})
        assert reopened["type"] == "form" and reopened["flow_id"] != shown["flow_id"]
        saved = await post(f"{flow_url}/{reopened['flow_id']}", {"entity": sources[0]})
        assert saved["type"] == "create_entry"
        (entry,) = hass.config_entries.async_entries(domain)
        assert entry.state.value == "loaded"
        assert reads == []

        prompt = await post(options_url, {"handler": entry.entry_id})
        assert prompt["type"] == "form"
        assert reads == []
        result = await post(f"{options_url}/{prompt['flow_id']}", {})
        assert result["reason"] == "read_complete"
        assert result["description_placeholders"]["sample"] == "23&#46;5 &#176;C"
        assert reads == [sources[0]]

    return entry, sources


async def exercise_native_update(
    hass,
    repository,
    response_mocker,
    aioclient_mock,
    source,
    installed,
    component,
    release,
    entry,
    sources,
    hass_storage,
    admin_id,
):
    """Settings → Updates installs B; it must ask to restart the still-running A."""
    version, files, bundle, raw = release
    archive_url = f"https://github.com/{source}/archive/refs/tags/{version}.zip"
    response_mocker.add(
        archive_url, mocked_response(archive_url, content=bundle), keep=True
    )
    urls = [archive_url]
    for path, data in raw.items():
        url = f"https://raw.githubusercontent.com/{source}/{version}/{path}"
        urls.append(url)
        response_mocker.add(url, mocked_response(url, content=data), keep=True)

    registry = issue_registry.async_get(hass)
    issue_id = f"{RESTART_ISSUE_PREFIX}{repository.data.id}_tags/{version}"
    assert registry.async_get_issue("marketplace", issue_id) is None
    entity_id = entity_registry.async_get(hass).async_get_entity_id(
        Platform.UPDATE, "marketplace", repository.data.id
    )
    assert entity_id is not None
    module_path = f"custom_components.{installed.name}"
    loaded_a = sys.modules[module_path]
    assert not hasattr(loaded_a, "CATALOG_TEST_VERSION_B")
    selection = dict(entry.data)
    reads = []
    original_get = type(hass.states).get

    def tracked_get(states, entity_id):
        if entity_id in sources:
            reads.append(entity_id)
        return original_get(states, entity_id)

    # Inject the result of a catalog refresh; do not bypass the update service.
    repository.data.last_version = version
    aioclient_mock.mock_calls.clear()
    with patch.object(type(hass.states), "get", tracked_get):
        await hass.services.async_call(
            UPDATE_DOMAIN,
            UpdateService.INSTALL,
            {"entity_id": entity_id},
            blocking=True,
            context=Context(user_id=admin_id),
        )
        await hass.async_block_till_done()
    assert reads == []
    requested = [str(url) for _, url, _, _ in aioclient_mock.mock_calls]
    assert all(requested.count(url) == 1 for url in urls), requested
    assert not github_api_calls(aioclient_mock)
    assert repository.data.installed_version == version
    state = hass.states.get(entity_id)
    assert state.attributes["installed_version"] == version
    stored = hass_storage["marketplace.repositories"]["data"][repository.data.id]
    assert stored["version_installed"] == version
    assert_installed_bytes(installed, component, files)
    assert repository.pending_restart
    assert repository.display_status == "pending-restart"
    repair = registry.async_get_issue("marketplace", issue_id)
    assert repair is not None
    assert repair.is_fixable and repair.translation_key == "restart_required"
    assert repair.issue_domain == installed.name

    assert sys.modules[module_path] is loaded_a
    assert not hasattr(loaded_a, "CATALOG_TEST_VERSION_B")
    assert hass.config_entries.async_entries(installed.name) == [entry]
    assert entry.state.value == "loaded" and dict(entry.data) == selection


async def exercise_native_removal(
    hass,
    hass_client,
    websocket,
    repository,
    aioclient_mock,
    installed,
    component,
    files,
    version,
    entry,
    sources,
):
    """Separate withdrawal of the saved selection from native file uninstall."""
    domain = installed.name
    issue_id = f"{RESTART_ISSUE_PREFIX}{repository.data.id}_uninstall"
    registry = issue_registry.async_get(hass)
    assert registry.async_get_issue("marketplace", issue_id) is None
    client = await hass_client()
    options = "/api/config/config_entries/options/flow"
    entries = "/api/config/config_entries/entry"
    reads = []
    original_get = type(hass.states).get

    def tracked_get(states, entity_id):
        if entity_id in sources:
            reads.append(entity_id)
        return original_get(states, entity_id)

    async def uninstall():
        await websocket.send_json_auto_id(
            {"type": "marketplace/repository/uninstall", "repository": repository.data.id}
        )
        return await websocket.receive_json()

    aioclient_mock.mock_calls.clear()
    with patch.object(type(hass.states), "get", tracked_get):
        blocked = await uninstall()
        assert not blocked["success"]
        assert blocked["error"]["code"] == "repository_in_use"
        assert repository.data.installed and repository.data.installed_version == version
        assert hass.config_entries.async_entries(domain) == [entry]
        assert entry.state.value == "loaded"
        assert_installed_bytes(installed, component, files)
        assert registry.async_get_issue("marketplace", issue_id) is None

        prompt = await client.post(options, json={"handler": entry.entry_id})
        assert prompt.status == HTTPStatus.OK
        flow = await prompt.json()
        assert flow["type"] == "form"
        deleted = await client.delete(f"{entries}/{entry.entry_id}")
        assert deleted.status == HTTPStatus.OK
        await hass.async_block_till_done()
        assert not hass.config_entries.async_entries(domain)
        assert_installed_bytes(installed, component, files)
        assert repository.data.installed
        # Pinned upstream tests wrap flow steps with a translation checker
        # that dereferences the just-deleted entry. Skip that test-only check
        # for this one known abort; the real HTTP and flow handlers still run.
        from tests.components import conftest as component_test_harness

        original_check = component_test_harness._check_config_flow_result_translations
        checked_stale_receipt = False

        async def check_other_translations(manager, active_flow, result, *args):
            nonlocal checked_stale_receipt
            if (
                active_flow.flow_id == flow["flow_id"]
                and active_flow.handler == entry.entry_id
                and hass.config_entries.async_get_entry(entry.entry_id) is None
                and result["type"] == "abort"
                and result["reason"] == "selection_removed"
            ):
                assert not checked_stale_receipt
                checked_stale_receipt = True
                return
            await original_check(manager, active_flow, result, *args)

        with patch.object(
            component_test_harness,
            "_check_config_flow_result_translations",
            check_other_translations,
        ):
            stale = await client.post(f"{options}/{flow['flow_id']}", json={})
        assert stale.status == HTTPStatus.OK
        assert (await stale.json())["reason"] == "selection_removed"
        assert checked_stale_receipt and reads == []

        removed = await uninstall()
        assert removed["success"], removed
        await hass.async_block_till_done()

    assert reads == []
    assert not github_api_calls(aioclient_mock)
    assert not installed.exists()
    assert not repository.data.installed
    assert not hass.config_entries.async_entries(domain)
    repair = registry.async_get_issue("marketplace", issue_id)
    assert repair is not None and repair.is_fixable
    assert repair.translation_key == "restart_required_uninstall"
    assert repair.issue_domain == domain


def assert_installed_bytes(installed, component, files):
    expected = {
        path.removeprefix(component): data
        for path, data in files.items()
        if path.startswith(component)
    }
    actual = {
        path.relative_to(installed).as_posix(): path.read_bytes()
        for path in installed.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert actual == expected
