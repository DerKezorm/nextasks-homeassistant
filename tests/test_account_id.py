"""The entry is named by the account's id, not its username.

nextasks sends ``id`` in ``/api/v1/me``. A renamed account keeps its entry:
"renew token" still finds it, adding it again does not make a second one, and
an entry of 0.1.0 (named by the username) takes the id at its next start
without being set up again.
"""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nextasks.const import CONF_TOKEN, CONF_URL, DOMAIN

from .conftest import FAMILY, TOKEN, URL, FakeNextasks, setup_entry

NEW_ID = f"{URL}::id:7::{FAMILY}"
OLD_ID = f"{URL}::robin::{FAMILY}"


async def start(hass: HomeAssistant) -> dict:  # type: ignore[type-arg]
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    return await hass.config_entries.flow.async_configure(  # type: ignore[return-value]
        result["flow_id"], {CONF_URL: URL, CONF_TOKEN: TOKEN}
    )


async def renew(hass: HomeAssistant, entry: MockConfigEntry, token: str) -> dict:  # type: ignore[type-arg]
    result = await entry.start_reauth_flow(hass)
    return await hass.config_entries.flow.async_configure(  # type: ignore[return-value]
        result["flow_id"], {CONF_TOKEN: token}
    )


def entities(hass: HomeAssistant, entry: MockConfigEntry) -> list[str]:
    return sorted(
        item.entity_id
        for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    )


async def test_a_new_entry_is_named_by_the_account_id(
    hass: HomeAssistant, server: FakeNextasks
) -> None:
    server.me["id"] = 7
    result = await start(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == NEW_ID


async def test_an_entry_of_0_1_0_takes_the_id_at_its_start_and_keeps_its_entities(
    hass: HomeAssistant, server: FakeNextasks, entry: MockConfigEntry
) -> None:
    await setup_entry(hass, entry)
    before = entities(hass, entry)
    assert entry.unique_id == OLD_ID and before

    server.me["id"] = 7
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.unique_id == NEW_ID
    assert entities(hass, entry) == before
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_an_entry_of_0_1_0_renamed_before_its_start_still_takes_its_id(
    hass: HomeAssistant, server: FakeNextasks, entry: MockConfigEntry
) -> None:
    """The stored token speaks for the account, whatever its name is by now."""
    server.me["id"] = 7
    server.me["name"] = "robin-new"
    await setup_entry(hass, entry)
    assert entry.unique_id == NEW_ID

    result = await renew(hass, entry, "ntk_" + "n" * 40)
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_TOKEN] == "ntk_" + "n" * 40


async def test_after_a_rename_the_token_is_renewed(
    hass: HomeAssistant, server: FakeNextasks, entry: MockConfigEntry
) -> None:
    server.me["id"] = 7
    await setup_entry(hass, entry)
    server.me["name"] = "robin-new"
    server.me["display_name"] = "Robin New"

    result = await renew(hass, entry, "ntk_" + "n" * 40)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.unique_id == NEW_ID
    assert entry.data[CONF_TOKEN] == "ntk_" + "n" * 40


async def test_a_token_of_another_account_with_the_same_name_is_refused(
    hass: HomeAssistant, server: FakeNextasks, entry: MockConfigEntry
) -> None:
    """A name can pass to another account; the id cannot."""
    server.me["id"] = 7
    await setup_entry(hass, entry)
    server.me["id"] = 8

    result = await renew(hass, entry, "ntk_" + "o" * 40)
    assert result["reason"] == "wrong_account"
    assert entry.data[CONF_TOKEN] == TOKEN


async def test_after_a_rename_adding_the_connection_again_makes_no_second_entry(
    hass: HomeAssistant, server: FakeNextasks, entry: MockConfigEntry
) -> None:
    server.me["id"] = 7
    await setup_entry(hass, entry)
    server.me["name"] = "robin-new"

    result = await start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_an_entry_of_0_1_0_not_started_yet_is_not_added_twice(
    hass: HomeAssistant, server: FakeNextasks, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    server.me["id"] = 7

    result = await start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_the_same_connection_twice_from_0_1_0_keeps_one_id_each(
    hass: HomeAssistant, server: FakeNextasks
) -> None:
    """Two entries could name the same connection before.

    The second keeps its old id instead of one that is taken.
    """
    server.me["id"] = 7
    first = MockConfigEntry(
        domain=DOMAIN, unique_id=NEW_ID, data={CONF_URL: URL, CONF_TOKEN: TOKEN}
    )
    second = MockConfigEntry(
        domain=DOMAIN, unique_id=OLD_ID, data={CONF_URL: URL, CONF_TOKEN: TOKEN}
    )
    await setup_entry(hass, first)
    await setup_entry(hass, second)
    assert first.unique_id == NEW_ID
    assert second.unique_id == OLD_ID


async def test_a_server_without_the_id_keeps_the_name(
    hass: HomeAssistant, server: FakeNextasks, entry: MockConfigEntry
) -> None:
    """nextasks before its account module sends no id: everything stays as in 0.1.0."""
    await setup_entry(hass, entry)
    assert entry.unique_id == OLD_ID
    result = await renew(hass, entry, "ntk_" + "n" * 40)
    assert result["reason"] == "reauth_successful"
