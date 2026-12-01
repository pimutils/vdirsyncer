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
