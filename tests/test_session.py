from unittest import mock

from pandora.models.station import Station

from mopidy_pandora.client import MopidyAPIClient
from mopidy_pandora.session import StationCacheItem
from mopidy_pandora.uri import PandoraUri
from tests import conftest


def test_get_next_track_fetches_track(config, playlist_item_mock):
    backend = conftest.get_backend(config)

    station_mock = mock.Mock(spec=Station)
    station_mock.id = "id_token_mock"
    backend.session.station_cache[station_mock.id] = StationCacheItem(
        station_mock, iter([playlist_item_mock])
    )

    ref = backend.session.get_next_track("id_token_mock")
    assert ref.uri == PandoraUri.factory(playlist_item_mock).uri
    assert backend.session.track_cache[ref.uri].ref == ref
    assert backend.session.track_cache[ref.uri].track == playlist_item_mock


def test_get_next_track_handles_no_more_tracks_available(config, caplog):
    backend = conftest.get_backend(config)

    station_mock = mock.Mock(spec=Station)
    station_mock.id = "id_token_mock"
    backend.session.station_cache[station_mock.id] = StationCacheItem(
        station_mock, iter([])
    )

    track = backend.session.get_next_track("id_token_mock")
    assert track is None
    assert "Error retrieving next Pandora track." in caplog.text


def test_get_next_track_renames_advertisements(
    config, get_station_mock_return_value, playlist_mock
):
    with (
        mock.patch.object(
            MopidyAPIClient,
            "get_station",
            return_value=get_station_mock_return_value,
        ),
        mock.patch.object(Station, "get_playlist", mock.Mock()) as get_playlist_mock,
    ):
        backend = conftest.get_backend(config)

        playlist = playlist_mock
        playlist.pop(0)
        get_playlist_mock.return_value = iter(playlist)

        track = backend.session.get_next_track(get_station_mock_return_value.id)
        assert track.name == "Advertisement"


def test_reset_skip_limits(config):
    backend = conftest.get_backend(config)
    backend.session.consecutive_track_skips = 3

    backend.session.reset_skip_limits()

    assert backend.session.consecutive_track_skips == 0
