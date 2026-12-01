from __future__ import annotations

import pytest

from vdirsyncer.storage.singlefile import SingleFileStorage

from . import StorageTests


class TestSingleFileStorage(StorageTests):
    storage_class = SingleFileStorage
    supports_metadata = False

    @pytest.fixture
    def get_storage_args(self, tmpdir):
        async def inner(collection="test"):
            rv = {"path": str(tmpdir.join("%s.txt")), "collection": collection}
            if collection is not None:
                rv = await self.storage_class.create_collection(**rv)
            return rv

        return inner


@pytest.mark.asyncio
async def test_x_wr_calname_displayname(tmpdir):
    path = tmpdir.join("cal.ics")
    path.write(
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "X-WR-CALNAME:Work Calendar\r\n"
        "END:VCALENDAR\r\n"
    )
    storage = SingleFileStorage(path=str(path))
    assert await storage.get_meta("displayname") == "Work Calendar"
    with pytest.raises(NotImplementedError):
        await storage.get_meta("color")

    empty_path = tmpdir.join("empty.ics")
    empty_path.write("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n")
    empty_storage = SingleFileStorage(path=str(empty_path))
    assert await empty_storage.get_meta("displayname") is None


@pytest.mark.asyncio
async def test_rfc7986_name_displayname(tmpdir):
    name_path = tmpdir.join("rfc.ics")
    name_path.write(
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "NAME:Personal Calendar\r\n"
        "END:VCALENDAR\r\n"
    )
    assert await SingleFileStorage(path=str(name_path)).get_meta("displayname") == "Personal Calendar"

    lang_path = tmpdir.join("lang.ics")
    lang_path.write(
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "X-WR-CALNAME:Legacy Name\r\n"
        "NAME;LANGUAGE=en:Standard Name\r\n"
        "END:VCALENDAR\r\n"
    )
    assert await SingleFileStorage(path=str(lang_path)).get_meta("displayname") == "Standard Name"

    nested_path = tmpdir.join("nested.ics")
    nested_path.write(
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "BEGIN:VEVENT\r\n"
        "NAME:Event Name\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    assert await SingleFileStorage(path=str(nested_path)).get_meta("displayname") is None
