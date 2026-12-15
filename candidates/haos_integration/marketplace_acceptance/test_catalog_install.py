"""Run inside the pinned Home Assistant Core Marketplace test suite."""

from http import HTTPStatus
import json
import os
from pathlib import Path
import runpy

import pytest

from . import github_api_calls, mocked_response
from .const import REPOSITORY_INTEGRATION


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
    for name, data in files.items():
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
        "Catalog fixture",
        repo=project,
    )
    git("tag", version, repo=project)
    ref = f"refs/tags/{version}"
    bundle = project.parent / "catalog-source.zip"
    bundle.write_bytes(
        git("archive", "--format=zip", "--prefix=catalog-fixture/", ref, repo=project)
    )
    rehearsal["verify_source_zip"](bundle, files)
    raw = {
        name: git("show", f"{ref}:{name}", repo=project)
        for name in ("hacs.json", component + "manifest.json")
    }
    return version, component, files, bundle.read_bytes(), raw


@pytest.mark.parametrize("github_token", [None])
@pytest.mark.parametrize(
    "manifest_present", [True, False], ids=["catalog", "missing-raw-manifest"]
)
async def test_agentic_catalog_install(
    hass,
    hass_ws_client,
    marketplace,
    aioclient_mock,
    response_mocker,
    config_dir,
    projected_source,
    manifest_present,
):
    """An admin uses the native install command without a GitHub connection."""
    version, component, files, bundle, raw = projected_source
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
        expected = {
            name.removeprefix(component): data
            for name, data in files.items()
            if name.startswith(component)
        }
        actual = {
            path.relative_to(installed).as_posix(): path.read_bytes()
            for path in installed.rglob("*")
            if path.is_file() and "__pycache__" not in path.parts
        }
        assert actual == expected
    else:
        assert not result["success"], result
        assert not repository.data.installed
        assert not installed.exists()
        assert github_api_calls(aioclient_mock), requested
